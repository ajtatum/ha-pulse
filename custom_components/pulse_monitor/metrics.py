"""Reduce a Pulse snapshot to bounded, non-secret HA attributes."""

from datetime import UTC, datetime
from math import isfinite


def rows(obj, key):
    values = obj.get(key) or []
    if not isinstance(values, list) or any(not isinstance(v, dict) for v in values):
        raise ValueError(key)
    return values


def number(v):
    return type(v) in (int, float) and isfinite(v)


def alerts(items):
    return {
        (str(a["id"]), str(a["startTime"])): {
            "alert_id": str(a["id"]),
            "started": str(a["startTime"]),
            "resource": str(a.get("resourceName") or a.get("resourceId") or "")[:100],
            "level": str(a.get("level", "unknown")).lower(),
            "kind": str(a.get("type", ""))[:60],
        }
        for a in items
        if a.get("id") and a.get("startTime")
    }


def snapshot(s, jobs=None, fleet=None, hours=36, now=None):
    now = now or datetime.now(UTC)
    out = {}

    def put(k, v, **attrs):
        out[k] = (v, attrs)

    def count(k, items):
        put(k, len(items), items=items[:50], truncated=len(items) > 50)

    def peak(k, items):
        if items:
            val, who = max(items)
            put(k, round(val, 1), resource=who)

    if isinstance(s.get("activeAlerts"), list):
        active = list(alerts(rows(s, "activeAlerts")).values())
        if len(active) != len(s["activeAlerts"]):
            raise ValueError("Invalid alert identity")
        count("active_alerts", active)
        for level in ("critical", "warning"):
            count(level + "_alerts", [a for a in active if a["level"] == level])
        put("infrastructure_problem", bool(active))
    if isinstance(s.get("connectionHealth"), dict):
        count(
            "failed_connections",
            [k for k, v in s["connectionHealth"].items() if v is False],
        )
    guests = [
        g for k in ("vms", "containers") for g in rows(s, k) if not g.get("template")
    ]
    missing, stale, ages, invalid = [], [], [], []
    usage = {"memory": [], "disk": []}
    for g in guests:
        label = f"{g.get('instance', '')} / {g.get('vmid', '?')} {g.get('name', '')}"[
            :120
        ]
        stamp = g.get("lastBackup")
        if not stamp or str(stamp).startswith("0001-"):
            missing.append(label)
        else:
            try:
                age = (now - datetime.fromisoformat(stamp)).total_seconds() / 3600
                if age < 0:
                    raise ValueError
                ages.append((age, label))
                if age > hours:
                    stale.append(label)
            except (TypeError, ValueError):
                invalid.append(label)
        if g.get("status") == "running":
            for key, values in usage.items():
                item = g.get(key) or {}
                total, used = item.get("total"), item.get("used")
                if (
                    number(total)
                    and total > 0
                    and number(used)
                    and used >= 0
                    and not item.get("usageUnavailable")
                ):
                    values.append((100 * used / total, label))
    if guests:
        put("running_guests", sum(g.get("status") == "running" for g in guests))
        count(
            "backups_in_progress",
            [g.get("name") for g in guests if g.get("backupInProgress")],
        )
        count("no_backup_record", missing)
        count("stale_backups", stale)
        peak("oldest_backup_age", ages)
        if not invalid:
            put(
                "backup_coverage",
                round(100 * (len(ages) - len(stale)) / len(guests), 2),
                guests=len(guests),
                max_age_hours=hours,
            )
        for k, v in usage.items():
            peak("highest_guest_" + k, v)
            if v:
                count("high_guest_" + k, [n for p, n in v if p >= 90])
    window = ((jobs or {}).get("data") or {}).get("last24h") or {}
    failed = (window.get("counts") or {}).get("failed")
    if window.get("historyState") == "complete" and number(failed):
        put(
            "failed_backups_24h",
            failed,
            items=[
                str(f.get("workloadName") or f.get("workloadId"))
                for f in rows(window, "failures")
                if f.get("outcome") == "failed"
            ][:50],
        )
    sync = [(p.get("name"), j) for p in rows(s, "pbs") for j in rows(p, "syncJobs")]
    if sync:
        count(
            "failed_sync_jobs",
            [
                f"{p} / {j.get('id')}"
                for p, j in sync
                if j.get("error")
                or str(j.get("status")).lower() in ("failed", "error", "failure")
            ],
        )
    problems = bool(
        missing
        or stale
        or any(out.get(k, (0,))[0] for k in ("failed_sync_jobs", "failed_backups_24h"))
    )
    if problems or (guests and not invalid):
        put(
            "backup_problem",
            problems,
            job_history_available="failed_backups_24h" in out,
            invalid_timestamps=invalid[:50],
        )
    if fleet and isinstance(fleet.get("resources"), list):
        count(
            "resources_with_findings",
            [
                str(
                    r.get("resourceName")
                    or r.get("canonicalId")
                    or r.get("name")
                    or r.get("id")
                    or "Unknown"
                )[:100]
                for r in rows(fleet, "resources")
            ],
        )
    pools = {}
    for st in rows(s, "storage"):
        z = st.get("zfsPool")
        if z and z.get("state"):
            name = "/".join(
                str(x or "?")
                for x in (st.get("instance"), st.get("node"), z.get("name"))
            )
            pools[name] = z
    if pools:
        states = {k: v["state"].upper() for k, v in pools.items()}
        put("zfs_problem", any(x != "ONLINE" for x in states.values()), pools=states)
        for key in ("read", "write", "checksum"):
            errors = [z.get(key + "Errors") for z in pools.values()]
            if all(number(e) for e in errors):
                put(
                    "zfs_" + key + "_errors",
                    sum(errors),
                    pools=dict(zip(pools, errors)),
                )
    disks = [(str(d.get("node")), d) for d in rows(s, "physicalDisks")]
    hosts = rows(s, "hosts")
    if hosts:
        count(
            "offline_agents",
            [
                h.get("hostname")
                for h in hosts
                if str(h.get("status")).lower() in ("offline", "disconnected", "down")
            ],
        )
    for h in hosts:
        if h.get("status") in ("online", "running", "connected"):
            disks.extend(
                (str(h.get("hostname")), d)
                for d in rows(h.get("sensors") or {}, "smart")
            )
    health, temps = {}, []
    for host, d in disks:
        name = f"{host} / {d.get('devPath') or d.get('device')}"
        health[name] = str(d.get("health", "UNKNOWN")).upper()
        t = d.get("temperature")
        if number(t) and t > 0:
            temps.append((t, name))
    peak("hottest_drive", temps)
    bad = [k for k, v in health.items() if v in ("FAILED", "FAILING", "BAD", "FAIL")]
    unknown = [
        k for k, v in health.items() if v not in ("OK", "HEALTHY", "PASSED", "PASS")
    ]
    if bad or (health and not unknown):
        put("smart_problem", bool(bad), failed=bad[:50])
    cpu = []
    for n in rows(s, "nodes"):
        t = n.get("temperature") or {}
        c = t.get("cpuPackage") or t.get("cpuMax")
        if number(c) and c > 0 and t.get("available", True):
            cpu.append((c, str(n.get("name"))))
    peak("hottest_cpu", cpu)
    return out
