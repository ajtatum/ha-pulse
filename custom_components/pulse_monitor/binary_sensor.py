from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)

from .entity import PulseEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        Problem(entry, k + "_problem")
        for k in ("backup", "infrastructure", "zfs", "smart")
    )


class Problem(PulseEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self):
        return self.reading[0]
