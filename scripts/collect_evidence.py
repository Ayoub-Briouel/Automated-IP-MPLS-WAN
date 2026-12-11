import json
from pathlib import Path
from datetime import datetime, timezone
from getpass import getpass
from netmiko import ConnectHandler

BASE_DIR = Path(__file__).resolve().parent.parent

devices = json.loads(
    (BASE_DIR / "inventory/devices.json").read_text()
)

evidence = Path.home() / "project-exports/router-evidence"
evidence.mkdir(mode=0o700, parents=True, exist_ok=True)

password = getpass("Router password: ")

common_commands = [
    "show version",
    "show clock detail",
    "show ip interface brief",
    "show interfaces description",
    "show ip route",
    "show ip ssh",
    "show privilege",
    "show access-lists NOC-ACCESS",
    "show ntp status",
    "show ntp associations",
    "show logging",
    "show processes cpu | include CPU utilization",
    "show processes memory | include Processor Pool"
]

mpls_commands = [
    "show ip ospf neighbor",
    "show ip ospf interface brief",
    "show mpls interfaces",
    "show mpls ldp neighbor",
    "show mpls ldp bindings",
    "show mpls forwarding-table"
]

pe_commands = [
    "show ip vrf",
    "show ip vrf detail",
    "show ip bgp vpnv4 all summary",
    "show ip bgp vpnv4 all",
    "show ip route vrf CUSTOMER-A"
]

total_errors = 0

for device in devices:
    name = device["name"]
    role = device["role"]

    commands = common_commands.copy()

    if role in ["provider_edge", "provider_core"]:
        commands += mpls_commands

    if role == "provider_edge":
        commands += pe_commands

    print(f"[INFO] Collecting evidence from {name}")

    sections = [
        f"DEVICE: {name}",
        f"ROLE: {role}",
        f"COLLECTED: {datetime.now(timezone.utc).isoformat()}"
    ]

    errors = 0

    try:
        with ConnectHandler(
            device_type=device["device_type"],
            host=device["host"],
            username="netadmin",
            password=password,
            ssh_strict=True,
            system_host_keys=True,
            conn_timeout=20,
            auth_timeout=30,
            banner_timeout=30
        ) as connection:

            for command in commands:
                try:
                    output = connection.send_command(
                        command,
                        read_timeout=60
                    )

                    if any(error in output for error in [
                        "% Invalid input",
                        "% Incomplete command",
                        "% Ambiguous command"
                    ]):
                        errors += 1

                except Exception as error:
                    output = f"ERROR: {error}"
                    errors += 1

                sections.append(
                    f"\n{'=' * 65}\n"
                    f"{name}# {command}\n"
                    f"{'=' * 65}\n{output}\n"
                )

        print(f"[DONE] {name}: {len(commands)} commands, {errors} errors")

    except Exception as error:
        errors += 1
        sections.append(f"CONNECTION ERROR: {error}")
        print(f"[FAILED] {name}: {error}")

    total_errors += errors

    path = evidence / f"{name}_operational_evidence.txt"
    path.write_text("\n".join(sections))
    path.chmod(0o600)

print(f"\nEvidence directory: {evidence}")
print(f"Total errors: {total_errors}")
raise SystemExit(1 if total_errors else 0)
