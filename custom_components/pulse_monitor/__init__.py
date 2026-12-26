"""Read-only Pulse Monitor."""

import asyncio
import logging
from datetime import timedelta

import aiohttp
from homeassistant.const import Platform
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .metrics import alerts, rows, snapshot

DOMAIN = "pulse_monitor"
LOG = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]


async def fetch(hass, config, path, optional=False):
    try:
        async with asyncio.timeout(15):
            async with async_get_clientsession(hass).get(
                config["url"] + "/api/" + path,
                headers={"X-API-Token": config["token"], "Accept": "application/json"},
                allow_redirects=False,
            ) as response:
                if response.status in (401, 403) and not optional:
                    raise ConfigEntryAuthFailed("Check monitoring:read token")
                if response.status != 200:
                    raise UpdateFailed(f"Pulse {path} returned HTTP {response.status}")
                obj = await response.json()
                if not isinstance(obj, dict):
                    raise UpdateFailed("Invalid response")
                if path == "state" and not any(
                    isinstance(obj.get(k), list)
                    for k in ("nodes", "vms", "containers", "hosts", "activeAlerts")
                ):
                    raise UpdateFailed("Invalid response")
                return obj
    except (TimeoutError, aiohttp.ClientError, ValueError, UpdateFailed) as exc:
        if optional:
            LOG.debug("Optional Pulse endpoint unavailable: %s", path)
            return None
        raise UpdateFailed("Pulse state unavailable or invalid") from exc


class PulseCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        self.previous = None
        super().__init__(
            hass,
            LOG,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(seconds=entry.options.get("interval", 120)),
            always_update=False,
        )

    async def _async_update_data(self):
        entry = self.config_entry
        s = await fetch(self.hass, entry.data, "state")
        jobs, fleet = await asyncio.gather(
            *(
                fetch(self.hass, entry.data, path, True)
                for path in ("backups/jobs", "agent/fleet-context?hasFindings=true")
            )
        )
        try:
            data = await self.hass.async_add_executor_job(
                snapshot, s, jobs, fleet, entry.options.get("hours", 36)
            )
            if "active_alerts" in data:
                current = alerts(rows(s, "activeAlerts"))
                if self.previous is not None:
                    for change, items in (
                        ("opened", current.keys() - self.previous.keys()),
                        ("cleared", self.previous.keys() - current.keys()),
                    ):
                        for key in items:
                            alert = (current if change == "opened" else self.previous)[
                                key
                            ]
                            self.hass.bus.async_fire(
                                DOMAIN + "_alert",
                                dict(alert, change=change, entry_id=entry.entry_id),
                            )
                self.previous = current
            return data
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise UpdateFailed("Unexpected Pulse response shape") from exc


async def async_setup_entry(hass, entry):
    coordinator = PulseCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
