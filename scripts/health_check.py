import json
import re
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path
from netmiko import ConnectHandler

BASE_DIR = Path(__file__).resolve().parent.parent
(BASE_DIR / "reports").mkdir(mode=0o700, parents=True, exist_ok=True)

with open(BASE_DIR / "inventory/devices.json") as file:
    devices = json.load(file)

password = getpass("Router password: ")

EXPECTED_OSPF = {
    "PE1": {"2.2.2.2", "4.4.4.4"},
    "PE2": {"2.2.2.2", "4.4.4.4"},
    "P1": {"1.1.1.1", "3.3.3.3"},
    "P2": {"1.1.1.1", "3.3.3.3"}
}

EXPECTED_BGP = {
    "PE1": {"3.3.3.3", "172.16.1.1"},
    "PE2": {"1.1.1.1", "172.16.2.1"}
}

EXPECTED_REMOTE_ROUTE = {
    "PE1": "192.168.20.0/24",
    "PE2": "192.168.10.0/24"
}

results = []


def add_check(checks, name, passed, details):
    if passed is None:
        status = "UNKNOWN"
    else:
        status = "PASS" if passed else "FAIL"

    checks.append({
        "check": name,
        "status": status,
        "details": details
    })

    print(f"  [{status}] {name}: {details}")


for device in devices:

    name = device["name"]
    role = device["role"]
    checks = []

    print(f"\n{'=' * 55}")
    print(f"Health check: {name} ({device['host']})")
    print("=" * 55)

    result = {
        "name": name,
        "host": device["host"],
        "role": role,
        "checks": checks
    }

    try:
        with ConnectHandler(
            device_type=device["device_type"],
            host=device["host"],
            username="netadmin",
            password=password,
            conn_timeout=20,
            auth_timeout=30,
            banner_timeout=30,
            ssh_strict=True,
            system_host_keys=True
        ) as connection:

            def run(command, structured=False):
                return connection.send_command(
                    command,
                    use_textfsm=structured,
                    read_timeout=30
                )

            add_check(checks, "SSH", True, "Connected")

            # Interface health
            interfaces = run("show ip interface brief", True)

            if isinstance(interfaces, list):
                required = {
                    "FastEthernet0/0",
                    "FastEthernet1/0",
                    "FastEthernet1/1",
                    "Loopback0"
                }

                active = {
                    i["interface"] for i in interfaces
                    if i["status"] == "up"
                    and i["proto"] == "up"
                }

                add_check(
                    checks, "Interfaces",
                    required.issubset(active),
                    f"{len(required & active)}/4 required interfaces up"
                )
            else:
                add_check(
                    checks, "Interfaces", None,
                    "Parsing failed"
                )

            # OSPF and MPLS/LDP checks
            if name in EXPECTED_OSPF:

                ospf = run("show ip ospf neighbor", True)

                if isinstance(ospf, list):
                    full = {
                        n["neighbor_id"] for n in ospf
                        if n["state"].startswith("FULL")
                    }

                    add_check(
                        checks, "OSPF",
                        full == EXPECTED_OSPF[name],
                        f"{len(full)} FULL neighbors: {sorted(full)}"
                    )
                else:
                    add_check(
                        checks, "OSPF", None,
                        "Parsing failed"
                    )

                ldp = run("show mpls ldp neighbor")

                blocks = re.split(r"Peer LDP Ident:\s*", ldp)[1:]

                operational = set()

                for block in blocks:
                    peer = re.match(r"([\d.]+):", block)

                    if peer and re.search(r"State:\s*Oper\b", block):
                        operational.add(peer.group(1))

                if blocks or not ldp.strip():
                    add_check(
                        checks, "LDP",
                        operational == EXPECTED_OSPF[name],
                        f"{len(operational)} operational peers: "
                        f"{sorted(operational)}"
                    )
                else:
                    add_check(checks, "LDP", None,
                              "Unrecognized output")

            # Provider Edge checks
            if role == "provider_edge":

                bgp = run("show ip bgp vpnv4 all summary")

                established = set()

                for line in bgp.splitlines():
                    fields = line.split()

                    if len(fields) >= 10:
                        if re.fullmatch(
                            r"\d+\.\d+\.\d+\.\d+", fields[0]
                        ) and fields[-1].isdigit():
                            established.add(fields[0])

                if "State/PfxRcd" in bgp:
                    add_check(
                        checks, "BGP",
                        established == EXPECTED_BGP[name],
                        f"{len(established)} established sessions: "
                        f"{sorted(established)}"
                    )
                else:
                    add_check(checks, "BGP", None,
                              "Unrecognized output")

                vrf = run("show ip vrf")

                add_check(
                    checks, "VRF",
                    bool(re.search(r"^\s*CUSTOMER-A\s+", vrf, re.M)),
                    "Expected VRF: CUSTOMER-A"
                )

                routes = run("show ip route vrf CUSTOMER-A")
                expected = EXPECTED_REMOTE_ROUTE[name]

                found = bool(re.search(
                    r"^B\s+" + re.escape(expected) + r"\s",
                    routes, re.M
                ))

                add_check(
                    checks, "Customer route",
                    found,
                    f"Expected BGP prefix: {expected}"
                )

            # NTP synchronization
            ntp = run("show ntp status")

            if "Clock is synchronized" in ntp:
                add_check(checks, "NTP", True,
                          ntp.splitlines()[0])
            elif "Clock is unsynchronized" in ntp:
                add_check(checks, "NTP", False,
                          ntp.splitlines()[0])
            else:
                add_check(checks, "NTP", None,
                          "Unrecognized NTP status")

            # Syslog configuration
            logging_config = run(
                "show running-config | include ^logging"
            )

            destination = bool(re.search(
                r"^logging host 10\.100\.0\.1(?:\s|$)",
                logging_config, re.M
            ))

            source = bool(re.search(
                r"^logging source-interface Loopback0(?:\s|$)",
                logging_config, re.M
            ))

            add_check(
                checks, "Syslog configuration",
                destination and source,
                f"Correct server: {destination}, "
                f"correct source: {source}"
            )

            # CPU utilization
            cpu_output = run(
                "show processes cpu | include CPU utilization"
            )

            cpu = re.search(
                r"five minutes:\s*(\d+)%",
                cpu_output
            )

            if cpu:
                usage = int(cpu.group(1))
                add_check(checks, "CPU", usage < 80,
                          f"{usage}% (5-minute average)")
            else:
                add_check(checks, "CPU", None,
                          "Parsing failed")

            # Memory utilization
            memory_output = run(
                "show processes memory | include Processor Pool"
            )

            memory = re.search(
                r"Total:\s*(\d+)\s+Used:\s*(\d+)",
                memory_output
            )

            if memory and int(memory.group(1)) > 0:
                total, used = map(int, memory.groups())
                usage = 100 * used / total

                add_check(
                    checks, "Memory",
                    usage < 80,
                    f"{usage:.2f}% processor pool used"
                )
            else:
                add_check(checks, "Memory", None,
                          "Parsing failed")

    except Exception as error:
        result["execution_error"] = str(error)
        if not any(check["check"] == "SSH" for check in checks):
            add_check(checks, "SSH", False, str(error))
        else:
            print(f"  [ERROR] Execution: {error}")

    # Keep the expected denominator stable even when a device is unreachable
    # or a command interrupts the remaining checks.
    expected = ["SSH", "Interfaces"]
    if name in EXPECTED_OSPF:
        expected += ["OSPF", "LDP"]
    if role == "provider_edge":
        expected += ["BGP", "VRF", "Customer route"]
    expected += ["NTP", "Syslog configuration", "CPU", "Memory"]

    completed = {check["check"] for check in checks}
    for check_name in expected:
        if check_name not in completed:
            add_check(checks, check_name, None,
                      "Not evaluated due to execution failure")

    order = {check_name: index for index, check_name in enumerate(expected)}
    checks.sort(key=lambda check: order[check["check"]])

    statuses = {check["status"] for check in checks}

    if "FAIL" in statuses or "execution_error" in result:
        result["status"] = "UNHEALTHY"
    elif "UNKNOWN" in statuses:
        result["status"] = "UNKNOWN"
    else:
        result["status"] = "HEALTHY"

    results.append(result)


timestamp = datetime.now(timezone.utc)

report = {
    "generated_at": timestamp.isoformat(),
    "total_devices": len(results),
    "devices": results
}

report_path = BASE_DIR / "reports" / "health_latest.json"

report_path.touch(mode=0o600, exist_ok=True)
report_path.write_text(json.dumps(report, indent=4))
report_path.chmod(0o600)

print("\n===== NETWORK HEALTH SUMMARY =====")

for result in results:
    print(f"{result['name']:10} {result['status']}")

print(f"\nReport saved: {report_path}")

raise SystemExit(
    1 if any(r["status"] != "HEALTHY" for r in results) else 0
)
