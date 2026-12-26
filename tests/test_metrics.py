import unittest
from datetime import datetime, UTC
from custom_components.pulse_monitor.metrics import snapshot


class Checks(unittest.TestCase):
    def test_coverage(self):
        out = snapshot(
            {
                "containers": [
                    {
                        "name": "one",
                        "instance": "a",
                        "vmid": 10,
                        "lastBackup": "2026-01-01T12:00:00Z",
                    },
                    {
                        "name": "two",
                        "instance": "b",
                        "vmid": 10,
                        "lastBackup": "2026-01-01T11:59:59Z",
                    },
                    {"template": True},
                ],
                "vms": [{"name": "three", "backupInProgress": True}],
            },
            now=datetime(2026, 1, 3, tzinfo=UTC),
        )
        self.assertEqual(out["backup_coverage"][0], 33.33)
        self.assertEqual(out["backups_in_progress"][0], 1)
        self.assertEqual(out["no_backup_record"][0], 1)
        self.assertEqual(out["stale_backups"][1]["items"], ["b / 10 two"])

    def test_hardware(self):
        z = {"name": "pool", "state": "DEGRADED", "readErrors": 3}
        out = snapshot(
            {
                "storage": [{"zfsPool": z}] * 2,
                "physicalDisks": [{"health": "FAILED", "temperature": 54}],
                "nodes": [{"temperature": {"cpuPackage": 66}}],
            }
        )
        self.assertTrue(out["zfs_problem"][0])
        self.assertEqual(out["zfs_read_errors"][0], 3)
        self.assertTrue(out["smart_problem"][0])
        self.assertEqual(out["hottest_drive"][0], 54)
        self.assertEqual(out["hottest_cpu"][0], 66)

    def test_unknown(self):
        out = snapshot(
            {
                "physicalDisks": [{"health": "UNKNOWN"}],
                "vms": [{"lastBackup": "invalid"}],
            },
            {"data": {"last24h": {"counts": {"failed": 0}, "historyState": "partial"}}},
        )
        for key in [
            "failed_backups_24h",
            "backup_coverage",
            "smart_problem",
            "zfs_problem",
            "active_alerts",
        ]:
            self.assertNotIn(key, out)

    def test_jobs(self):
        out = snapshot(
            {"pbs": [{"syncJobs": [{"status": "failed"}]}]},
            {
                "data": {
                    "last24h": {"counts": {"failed": 2}, "historyState": "complete"}
                }
            },
            {"resources": [{"resourceName": "test"}]},
        )
        self.assertEqual(out["failed_backups_24h"][0], 2)
        self.assertEqual(out["failed_sync_jobs"][0], 1)
        self.assertTrue(out["backup_problem"][0])
        self.assertEqual(out["resources_with_findings"][0], 1)

    def test_guest(self):
        out = snapshot(
            {
                "containers": [
                    {
                        "status": "running",
                        "memory": {"used": 9, "total": 10},
                        "disk": {"used": 5, "total": 10},
                    }
                ]
            }
        )
        self.assertEqual(out["high_guest_memory"][0], 1)
        self.assertEqual(out["highest_guest_disk"][0], 50)

    def test_alerts(self):
        out = snapshot(
            {
                "activeAlerts": [
                    {
                        "id": "c",
                        "startTime": "now",
                        "level": "critical",
                        "message": "sensitive",
                    }
                ]
            }
        )
        self.assertEqual(out["critical_alerts"][0], 1)
        self.assertNotIn("sensitive", str(out))
