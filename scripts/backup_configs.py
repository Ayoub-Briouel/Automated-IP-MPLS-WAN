import json
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path
from netmiko import ConnectHandler

BASE_DIR = Path(__file__).resolve().parent.parent

# Load inventory
with open(BASE_DIR / "inventory/devices.json") as file:
    devices = json.load(file)

# Create timestamped backup directory
timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H-%M-%S_%f")
backup_dir = BASE_DIR / "backups" / timestamp
backup_dir.mkdir(mode=0o700, parents=True)

password = getpass("Router password: ")

successful = 0
failed = 0

for device in devices:

    name = device["name"]
    print(f"\n[INFO] Connecting to {name}...")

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

            for config_type in ["running", "startup"]:

                config = connection.send_command(
                    f"show {config_type}-config",
                    read_timeout=60
                )

                if "hostname " not in config or \
                        config.strip().splitlines()[-1].strip() != "end":
                    raise ValueError(
                        f"Invalid or incomplete {config_type} config"
                    )

                backup_file = backup_dir / f"{name}_{config_type}.cfg"

                backup_file.touch(mode=0o600, exist_ok=False)
                backup_file.write_text(config + "\n")

                print(f"[SUCCESS] Saved {backup_file.name}")

        successful += 1

    except Exception as error:
        print(f"[FAILED] {name}: {error}")
        failed += 1

print("\n===== BACKUP SUMMARY =====")
print(f"Total devices : {len(devices)}")
print(f"Successful    : {successful}")
print(f"Failed        : {failed}")
print(f"Backup path   : {backup_dir}")

raise SystemExit(1 if failed else 0)
