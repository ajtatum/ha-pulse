# Pulse Monitor 0.1.0 for Home Assistant

Community integration for rcourtman/Pulse. Read-only, local polling, no external Python dependencies beyond Home Assistant. Targets Home Assistant Core 2025.12 or newer and Pulse servers implementing the [Pulse API](https://github.com/rcourtman/Pulse/blob/main/docs/API.md).

## Install

1. Extract the archive. Copy only the pulse_monitor directory under custom_components into your Home Assistant configuration directory. Check that /config/custom_components/pulse_monitor/manifest.json exists without an extra nested folder.
2. Restart Home Assistant. In Pulse, open API Access and create a dedicated token with only monitoring:read.
3. In Home Assistant open Settings → Devices & services → Add integration → Pulse Monitor. Enter the Pulse base URL and token. Omit /api. Use HTTPS with a trusted certificate. HTTP exposes your token on the network. Redirects are rejected.
4. On the integration card, use Configure to set the poll interval (120 seconds initially) and maximum backup age (36 hours initially). Allow time for Pulse to finish its first backup scan.
5. Compare the device values with Pulse before enabling alerts. Open Developer Tools → States to inspect affected guests in the items attribute. Entity IDs depend on your registry. Optional guest metrics can be enabled from the device entity list.

For HACS, this archive uses the custom repository layout. Publish its contents at a GitHub repository root, keeping hacs.json and custom_components there, then add that repository URL under HACS custom repositories as Integration. No repository or release is required for manual installation.

## How to interpret the device

| Group | Readings |
| --- | --- |
| Backup | Coverage, guests without a record, stale guests, oldest known backup age, backups in progress, failed PVE jobs over 24 hours, failed PBS sync jobs, backup problem |
| Infrastructure | Active, critical and warning alert counts, infrastructure problem (any open alert), failed connections, offline host agents, resources with findings |
| Hardware | ZFS problem and pool states, read/write/checksum counts, SMART problem, hottest CPU and drive in °C |
| Disabled initially | Running guest count, highest guest memory and disk usage, counts using at least 90% memory or disk |

Coverage is the percentage of all visible non-template VMs and LXCs with a Pulse lastBackup at or within the configured age. Stopped guests count. A missing or zero timestamp means no observed record. Check backup collection settings and source connectivity before concluding a backup is absent. In-progress work does not advance the timestamp. No restore verification is attempted. Zerobyte, Backrest and other external archives are outside this calculation. The oldest age excludes missing records.

Backup problem combines missing and stale records with observed failed jobs. Its job_history_available attribute indicates whether complete 24-hour PVE job history was available. Off does not guarantee all backup sources were checked. PBS counts reflect sync jobs reporting errors or failed status. Unknown can mean no jobs configured. Lists show up to 50 affected items.

The integration reads /api/state once per poll, plus /api/backups/jobs and /api/agent/fleet-context?hasFindings=true. The latter two are optional. Older versions may report unknown. Resources with findings counts returned resources, not individual findings. No AI prompts, paid model calls or administrative actions are issued.

Hardware requires matching Pulse telemetry. ZFS status uses storage.zfsPool, SMART uses physicalDisks and online host sensors, CPU uses node temperature. ZFS counters reflect values supplied by Pulse. Zero counters alone cannot confirm a healthy pool. Unknown SMART health prevents an all-clear unless every reported drive has a known good reading. Absent measurements generally show unknown. A failed primary poll makes the device unavailable. Pulse may retain stale source readings during connection failures.

## Alert events

Listen for pulse_monitor_alert in Developer Tools → Events. Each change includes change (opened or cleared), entry_id, alert_id, started, level, kind and resource. Only changes between successful observations fire. The first poll after startup or reload sets a baseline. Cleared means absent from the latest active list. Short alerts between polls can be missed. Use Pulse native delivery for time-critical alerts. No notifications or automations are created automatically.

## Troubleshooting and testing

If setup fails, confirm the Home Assistant host can resolve and reach the Pulse URL, trusts its certificate and receives JSON from /api/state without a login redirect. Check token scope. Never post tokens or raw infrastructure responses in issue reports. A rejected primary token starts reauthentication. Remove the integration via Devices & services and revoke the dedicated token when retiring it.

Tests use simulated data. From the project root in a Home Assistant Core 2025.12.5 development environment, run these commands.

    python -m unittest discover -s tests
    PYTHONPATH=. python tests/smoke.py

The smoke test uses a temporary config directory, a loopback Pulse fixture and a test aiohttp session. It checks authentication, loading, registry defaults, alert transitions and unloading. No live Pulse deployment or HACS download was tested.
