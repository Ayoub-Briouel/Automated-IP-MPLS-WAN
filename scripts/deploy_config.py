import argparse
import json
import re
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from netmiko import ConnectHandler

BASE_DIR = Path(__file__).resolve().parent.parent
(BASE_DIR / "reports").mkdir(mode=0o700, parents=True, exist_ok=True)

parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true")
args = parser.parse_args()

with open(BASE_DIR / "inventory/devices.json") as file:
    devices = json.load(file)

with open(BASE_DIR / "config/interface_descriptions.json") as file:
    desired = json.load(file)

env = Environment(
    loader=FileSystemLoader(BASE_DIR / "templates"),
    trim_blocks=True,
    lstrip_blocks=True,
    undefined=StrictUndefined
)

template = env.get_template("interface_descriptions.j2")

password = getpass("Router password: ")

timestamp = datetime.now(timezone.utc).strftime(
    "%Y-%m-%d_%H-%M-%S_%f"
)

backup_dir = BASE_DIR / "backups" / f"pre_deploy_{timestamp}"

results = []
plans = {}


def connect(device):
    return ConnectHandler(
        device_type=device["device_type"],
        host=device["host"],
        username="netadmin",
        password=password,
        conn_timeout=20,
        auth_timeout=30,
        banner_timeout=30,
        ssh_strict=True,
        system_host_keys=True
    )


def get_descriptions(connection, startup=False):
    output = connection.send_command(
        "show startup-config | section ^interface" if startup else
        "show running-config | section ^interface",
        read_timeout=60 if startup else 30
    )

    if not re.search(r"^interface\s+", output, re.M):
        raise ValueError("Unable to read interface configurations")

    descriptions = {}
    current = None

    for line in output.splitlines():

        if line.startswith("interface "):
            current = line.split(maxsplit=1)[1]
            descriptions[current] = ""

        elif current and line.strip().startswith("description "):
            descriptions[current] = line.strip()[12:]

    return descriptions


def verify_startup(connection, name):
    saved = get_descriptions(connection, startup=True)
    if not all(saved.get(interface) == description
               for interface, description in desired[name].items()):
        raise ValueError(
            "Startup descriptions differ from desired state. "
            "Review running/startup drift manually before saving."
        )


def save_private(path, content):
    path.touch(mode=0o600, exist_ok=False)
    path.write_text(content + "\n")


# Phase 1: Read current state and plan changes

print("\n===== DEPLOYMENT PLAN =====")

for device in devices:

    name = device["name"]

    try:
        with connect(device) as connection:

            current = get_descriptions(connection)

            missing = set(desired[name]) - set(current)

            if missing:
                raise ValueError(f"Missing interfaces: {missing}")

            changes = {
                interface: description
                for interface, description in desired[name].items()
                if current[interface] != description
            }

            if not changes:
                verify_startup(connection, name)

            plans[name] = changes

            print(f"\n{name}: {len(changes)} changes required")

            if changes:
                print(template.render(interfaces=changes))
            else:
                print("Already compliant")

    except Exception as error:
        print(f"[FAILED] {name}: {error}")
        raise SystemExit(1)


total_changes = sum(len(plan) for plan in plans.values())

print(f"\nTotal changes required: {total_changes}")

if not args.apply:
    print("DRY RUN: No configurations modified.")
    raise SystemExit(0)

if total_changes == 0:
    print("All routers are already compliant.")
    raise SystemExit(0)

if input("Type APPLY to confirm deployment: ") != "APPLY":
    print("Deployment cancelled.")
    raise SystemExit(0)


# Phase 2: Deploy and verify

backup_dir.mkdir(mode=0o700, parents=True)

for device in devices:

    name = device["name"]
    changes = plans[name]

    result = {
        "device": name,
        "planned_changes": len(changes),
        "status": "PENDING"
    }

    try:
        with connect(device) as connection:

            current = get_descriptions(connection)

            actual_changes = {
                interface: description
                for interface, description in desired[name].items()
                if current.get(interface) != description
            }

            if actual_changes != changes:
                raise ValueError(
                    "Device state changed since preview. Rerun deployment."
                )

            if not changes:
                verify_startup(connection, name)
                result["status"] = "SKIPPED"

            else:
                backup = connection.send_command(
                    "show running-config",
                    read_timeout=60
                )

                if not backup.strip().endswith("end"):
                    raise ValueError("Incomplete pre-change backup")

                save_private(
                    backup_dir / f"{name}_running.cfg",
                    backup
                )

                commands = [
                    line.strip()
                    for line in template.render(
                        interfaces=changes
                    ).splitlines()
                    if line.strip()
                ]

                output = connection.send_config_set(
                    commands,
                    read_timeout=60,
                    error_pattern=r"%\s*(Invalid input|Incomplete command|Ambiguous command|Error)"
                )

                verified = get_descriptions(connection)

                if not all(
                    verified.get(interface) == description
                    for interface, description in desired[name].items()
                ):
                    raise ValueError("Post-change verification failed")

                save_output = connection.send_command_timing(
                    "write memory",
                    read_timeout=120,
                    last_read=5
                )

                startup = connection.send_command(
                    "show startup-config | section ^interface",
                    read_timeout=60
                )

                saved = {}
                current_interface = None

                for line in startup.splitlines():
                    if line.startswith("interface "):
                        current_interface = line.split(maxsplit=1)[1]
                        saved[current_interface] = ""

                    elif current_interface and line.strip().startswith("description "):
                        saved[current_interface] = line.strip()[12:]

                if not all(
                    saved.get(interface) == description
                    for interface, description in desired[name].items()
                ):
                    raise ValueError("Startup configuration verification failed")


                result["status"] = "SUCCESS"
                result["save_output"] = save_output

    except Exception as error:
        result["status"] = "FAILED"
        result["error"] = str(error)
        print(f"[ERROR] {error}")

    results.append(result)
    print(f"[{result['status']}] {name}")

    if result["status"] == "FAILED":
        print("Deployment halted. Inspect device before retrying.")
        break


report_path = BASE_DIR / "reports" / f"deployment_{timestamp}.json"

save_private(
    report_path,
    json.dumps({
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "devices": results
    }, indent=4)
)

print(f"\nDeployment report: {report_path}")

raise SystemExit(
    1 if any(r["status"] == "FAILED" for r in results) else 0
)
