# Automated IP/MPLS Enterprise WAN Infrastructure

A resilient MPLS Layer 3 VPN infrastructure integrating service provider
routing, centralized network management, Python automation and
experimental network validation.

## Technologies

![Cisco](https://img.shields.io/badge/Cisco-IOS-049FD9)
![Python](https://img.shields.io/badge/Python-3.12-3776AB)
![GNS3](https://img.shields.io/badge/GNS3-Network_Emulation-blue)
![AWS](https://img.shields.io/badge/AWS-EC2-FF9900)
![MPLS](https://img.shields.io/badge/MPLS-L3VPN-green)
![BGP](https://img.shields.io/badge/BGP-MP--BGP-blue)
![Status](https://img.shields.io/badge/Status-Implemented-success)

## Project Overview

This project implements an enterprise WAN connecting two customer sites
through a redundant IP/MPLS service provider backbone.

The infrastructure is deployed using GNS3 on AWS EC2 and integrates
Python-based network automation for configuration management,
operational monitoring and failure detection.

## Network Architecture

![Network Architecture](screenshots/topology.png)

### Core Technologies

- OSPF backbone routing
- MPLS transport and LDP label distribution
- MP-BGP VPNv4 route exchange
- MPLS Layer 3 VPN
- VRF, Route Distinguishers and Route Targets
- Redundant primary and backup backbone paths
- SSH, AAA and access control
- Centralized NTP and Syslog
- Python, Netmiko, TextFSM and Jinja2

## Network Automation

| Script | Function |
|---|---|
| test_connection.py | SSH connectivity and privilege verification |
| backup_configs.py | Running and startup configuration backups |
| health_check.py | Automated infrastructure health assessment |
| deploy_config.py | Desired-state configuration deployment |
| generate_report.py | HTML dashboard generation |
| collect_evidence.py | Operational diagnostic evidence collection |

Configuration deployment includes dry-run planning, pre-change backups,
explicit confirmation, post-deployment verification and idempotency checks.

## Network Operations Dashboard

![NOC Dashboard](screenshots/healthy.png)

![Health Matrix](screenshots/healthy_matrix.png)

The dashboard provides snapshot-based visualization of device health,
routing protocol status, resource utilization and deployment history.

## MPLS Packet Analysis

### Double-label MPLS forwarding

![Double Label Stack](screenshots/double.png)

### Penultimate Hop Popping

![Penultimate Hop Popping](screenshots/php.png)

Wireshark captures and Cisco forwarding tables were used to validate
transport labels, VPN labels and penultimate hop popping.

## Failover and Recovery

A controlled primary backbone link failure was introduced to verify
automatic routing reconvergence through the backup path.

| Metric | Baseline | Degraded | Recovered |
|---|---:|---:|---:|
| Active path | P1 | P2 | P1 |
| Successful health checks | 41/44 | 37/44 | 42/44 |
| Successful non-NTP checks | 39/39 | 34/39 | 39/39 |
| Post-convergence ICMP tests | 10/10 | 10/10 | 10/10 |
| PE1 OSPF neighbors | 2 | 1 | 2 |
| PE1 LDP neighbors | 2 | 1 | 2 |
| PE1 established BGP sessions | 2 | 2 | 2 |

### Degraded infrastructure

![Degraded State](screenshots/06_Degraded_Dashboard_Topology.png)

### Recovered infrastructure

![Recovered State](screenshots/11_Recovered_Dashboard_Topology.png)

## Engineering Results

| Metric | Result |
|---|---:|
| Cisco routers | 7 |
| Automatically managed routers | 5 |
| Python automation scripts | 6 |
| Automated health checks | 44 |
| Configuration backups collected | 25 |
| Diagnostic commands collected | 99 |
| Interface descriptions deployed | 20 |
| Backbone-related failures detected | 5/5 |
| Backbone-related failures resolved | 5/5 |
| Final non-NTP checks passed | 39/39 |

## Repository Structure

    scripts/          Python automation scripts
    templates/        Jinja2 configuration and dashboard templates
    inventory/        Network device inventory
    config/           Desired-state configuration
    configurations/   Sanitized Cisco router configurations
    screenshots/      Experimental and architectural evidence
    validation/       Machine-readable validation results
    dashboard/        HTML dashboard demonstrations
    docs/             Complete technical engineering report

## Getting Started

### Requirements

- Python 3.12
- GNS3
- Compatible Cisco IOS images obtained legally
- SSH connectivity to the managed routers

### Python Environment

    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

### Isolated laboratory and SSH prerequisites

The loopback addresses 1.1.1.1 through 5.5.5.5 are publicly assigned
IPv4 addresses reused only inside this isolated emulation. Do not
advertise them externally or run the scripts against these addresses
without verifying that they resolve to your own lab routers. Prefer
RFC 1918 addresses for a new lab; update the inventory, routing
configuration and hardcoded health-check expectations together.

The files in configurations/ are sanitized configuration references,
not complete startup configurations. On each managed router, use
the console to configure a unique local secret and SSH keys before
enabling remote access. Example IOS prerequisites (replace the
secret placeholder locally; never commit the actual value):

    ip domain-name lab.example
    username netadmin privilege 15 secret <YOUR_UNIQUE_LAB_SECRET>
    aaa new-model
    aaa authentication login NOC-LOGIN local
    aaa authorization exec NOC-EXEC local
    crypto key generate rsa modulus 2048
    ip ssh version 2

Apply the corresponding NOC-ACCESS ACL and VTY configuration from
the reference files. Verify that the automation host is reachable
through the lab management network and that its source address is
allowed. Configure active interfaces, host routes, TAP connectivity,
NTP and Syslog as required by the architecture. Establish trusted
SSH host keys on the automation host using independently verified
fingerprints. Legacy IOS SSH algorithms may require lab-specific
compatibility configuration; do not weaken global SSH settings.
The scripts currently use one interactively supplied password for
all managed devices, so adapt authentication to your lab policy.

Run commands from the repository root. Generated reports and
backups are private local artifacts, not tracked source files.
The HTML files under dashboard/ are historical demonstration
snapshots. To regenerate a dashboard offline from a published
sample on Linux:

    mkdir -p reports
    cp validation/failover_recovered.json reports/health_latest.json
    python scripts/generate_report.py

The regenerated dashboard will not include private deployment
reports or backup counts from the original lab.

### Operational Workflow

    python scripts/test_connection.py
    python scripts/backup_configs.py
    python scripts/health_check.py
    python scripts/deploy_config.py
    python scripts/generate_report.py

Configuration deployment should be reviewed in dry-run mode before
applying changes to any device. The deployment script checks running
and startup interface descriptions; if running descriptions are
already correct but startup descriptions differ, it halts without
saving unrelated running configuration changes. Review the drift
manually from the console before retrying. A failed health check
returns a nonzero exit code but still writes the health report.

## Technical Documentation

The complete 51-page engineering report covers the architecture,
implementation, automation, troubleshooting and experimental validation.

[Read the Technical Engineering Report](docs/Automated_IP_MPLS_Engineering_Report.pdf)

## Known Limitations

- Recurring NTP synchronization instability in the emulated environment.
- Legacy Cisco IOS SSH algorithm compatibility.
- Snapshot-based monitoring rather than continuous telemetry.
- Exact routing convergence time was not measured.
- Complete backup restoration has not been experimentally validated.
- Failure injection and restoration were performed manually.
- The infrastructure is a laboratory implementation, not a production network.

## Future Improvements

- Multi-vendor interoperability using Cisco and Juniper.
- Continuous monitoring and automated alerting.
- NETCONF, RESTCONF and model-driven network automation.
- Automated rollback and configuration compliance.
- Quantitative convergence and availability measurements.

## Author

**Ayoub Briouel**

Master's Student in Microelectronics and Radio Frequency

Technical interests: IP/MPLS, service provider networks, BGP,
network automation and telecommunications infrastructure.