import json
from datetime import datetime, timezone
import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

BASE_DIR = Path(__file__).resolve().parent.parent
REPORT_DIR = BASE_DIR / "reports"


def load_json(path):
    return json.loads(path.read_text())


# Load latest network health report
health = load_json(REPORT_DIR / "health_latest.json")
devices = health["devices"]

total_devices = len(devices)

healthy = sum(
    device["status"] == "HEALTHY"
    for device in devices
)

# Calculate actual health-check statistics
all_checks = [
    check
    for device in devices
    for check in device["checks"]
]

total_checks = len(all_checks)

passed = sum(
    check["status"] == "PASS"
    for check in all_checks
)

failed = sum(
    check["status"] == "FAIL"
    for check in all_checks
)

unknown = sum(
    check["status"] == "UNKNOWN"
    for check in all_checks
)

pass_rate = round(
    100 * passed / total_checks, 2
) if total_checks else 0


# Define health matrix columns
check_names = [
    "SSH",
    "Interfaces",
    "OSPF",
    "LDP",
    "BGP",
    "VRF",
    "Customer route",
    "NTP",
    "Syslog configuration",
    "CPU",
    "Memory"
]


def extract_percentage(check):
    if not check:
        return None

    match = re.search(
        r"(\d+(?:\.\d+)?)%",
        check["details"]
    )

    return float(match.group(1)) if match else None


# Prepare device information
node_colors = {}

colors = {
    "HEALTHY": "#34d399",
    "UNHEALTHY": "#f87171",
    "UNKNOWN": "#fbbf24"
}

for device in devices:

    device["check_map"] = {
        check["check"]: check
        for check in device["checks"]
    }

    device["cpu"] = extract_percentage(
        device["check_map"].get("CPU")
    )

    device["memory"] = extract_percentage(
        device["check_map"].get("Memory")
    )

    node_colors[device["name"]] = colors.get(
        device["status"], "#fbbf24"
    )


# Load incident history
incidents = []

incident_files = [
    ("Before remediation", "health_before_remediation.json"),
    ("After remediation", "health_after_remediation.json")
]

for name, filename in incident_files:

    path = REPORT_DIR / filename

    if not path.exists():
        continue

    snapshot = load_json(path)

    total = len(snapshot["devices"])

    healthy_count = sum(
        device["status"] == "HEALTHY"
        for device in snapshot["devices"]
    )

    incidents.append({
        "name": name,
        "total": total,
        "healthy": healthy_count,
        "rate": round(100 * healthy_count / total, 2)
                if total else 0,
        "generated_at": snapshot["generated_at"]
    })


# Load configuration deployment history
deployments = [
    load_json(path)
    for path in sorted(
        REPORT_DIR.glob("deployment_*.json"),
        reverse=True
    )
]


# Count available configuration backups
backup_count = sum(
    1 for path in (BASE_DIR / "backups").rglob("*.cfg")
    if path.is_file()
)


# Initialize Jinja2
env = Environment(
    loader=FileSystemLoader(BASE_DIR / "templates"),
    autoescape=True,
    undefined=StrictUndefined
)

def format_timestamp(value):
    return datetime.fromisoformat(value).astimezone(
        timezone.utc
    ).strftime("%d %b %Y - %H:%M:%S UTC")


env.filters["format_timestamp"] = format_timestamp

template = env.get_template("dashboard.html.j2")


# Render dashboard
html = template.render(
    generated_at=health["generated_at"],
    total_devices=total_devices,
    healthy=healthy,
    passed=passed,
    failed=failed,
    unknown=unknown,
    total_checks=total_checks,
    pass_rate=pass_rate,
    devices=devices,
    check_names=check_names,
    node_colors=node_colors,
    incidents=incidents,
    deployments=deployments,
    backup_count=backup_count
)


# Save dashboard
output = REPORT_DIR / "dashboard.html"

output.write_text(html, encoding="utf-8")
output.chmod(0o600)


print("\n===== DASHBOARD GENERATION =====")
print(f"Managed devices : {total_devices}")
print(f"Healthy devices : {healthy}")
print(f"Total checks    : {total_checks}")
print(f"Passed checks   : {passed}")
print(f"Failed checks   : {failed}")
print(f"Unknown checks  : {unknown}")
print(f"Pass rate       : {pass_rate}%")
print(f"Backup files    : {backup_count}")
print(f"Deployment runs : {len(deployments)}")
print(f"Dashboard size  : {output.stat().st_size} bytes")
print(f"\nDashboard saved: {output}")
