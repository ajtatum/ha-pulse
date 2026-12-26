from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfTemperature, UnitOfTime

from .entity import PulseEntity

KEYS = [
    "backup_coverage",
    "no_backup_record",
    "stale_backups",
    "oldest_backup_age",
    "backups_in_progress",
    "failed_backups_24h",
    "failed_sync_jobs",
    "active_alerts",
    "critical_alerts",
    "warning_alerts",
    "failed_connections",
    "offline_agents",
    "resources_with_findings",
    "zfs_read_errors",
    "zfs_write_errors",
    "zfs_checksum_errors",
    "hottest_cpu",
    "hottest_drive",
    "running_guests",
    "highest_guest_memory",
    "highest_guest_disk",
    "high_guest_memory",
    "high_guest_disk",
]


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(PulseSensor(entry, k) for k in KEYS)


class PulseSensor(PulseEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry, key):
        super().__init__(entry, key)
        self._attr_entity_registry_enabled_default = not key.startswith(
            ("running_", "highest_", "high_")
        )
        if key.startswith("hottest"):
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
            self._attr_device_class = SensorDeviceClass.TEMPERATURE
        elif key == "oldest_backup_age":
            self._attr_native_unit_of_measurement = UnitOfTime.HOURS
            self._attr_device_class = SensorDeviceClass.DURATION
        elif key.startswith("highest") or key == "backup_coverage":
            self._attr_native_unit_of_measurement = "%"

    @property
    def native_value(self):
        return self.reading[0]
