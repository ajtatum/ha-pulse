from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DOMAIN


class PulseEntity(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, entry, key):
        super().__init__(entry.runtime_data)
        self.key = key
        self._attr_name = (
            key.replace("_", " ")
            .capitalize()
            .replace("Zfs", "ZFS")
            .replace("Smart", "SMART")
            .replace("cpu", "CPU")
        )
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Pulse",
            manufacturer="Pulse",
            model="Infrastructure monitor",
            configuration_url=entry.data["url"],
        )

    @property
    def reading(self):
        return self.coordinator.data.get(self.key, (None, {}))

    @property
    def extra_state_attributes(self):
        return self.reading[1]
