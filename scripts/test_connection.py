import json
from getpass import getpass
from pathlib import Path
from netmiko import ConnectHandler

BASE_DIR = Path(__file__).resolve().parent.parent

with open(BASE_DIR / "inventory/devices.json") as file:
    devices = json.load(file)

password = getpass("Router password: ")

successful = 0
failed = 0

for device in devices:

    print(f"\n{'=' * 50}")
    print(f"Connecting to {device['name']} ({device['host']})")
    print("=" * 50)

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

            print("[SUCCESS] SSH connection established")
            print(connection.send_command("show privilege"))
            print(connection.send_command("show ip interface brief"))

            successful += 1

    except Exception as error:
        print(f"[FAILED] {error}")
        failed += 1

print("\n===== EXECUTION SUMMARY =====")
print(f"Total devices : {len(devices)}")
print(f"Successful    : {successful}")
print(f"Failed        : {failed}")

raise SystemExit(1 if failed else 0)
