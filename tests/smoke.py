"""Run with PYTHONPATH=. python tests/smoke.py from repository root."""

import asyncio, tempfile, os, pathlib

os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
from aiohttp import web
from homeassistant.core import HomeAssistant
from homeassistant import loader, config_entries
from homeassistant.helpers import entity_registry
from homeassistant.setup import async_setup_component


async def main():
    with tempfile.TemporaryDirectory() as tmp:
        pathlib.Path(tmp, "custom_components").symlink_to(
            pathlib.Path("custom_components").resolve()
        )
        hass = HomeAssistant(tmp)
        loader.async_setup(hass)
        hass.config_entries = config_entries.ConfigEntries(hass, {})
        await hass.config_entries.async_initialize()
        from homeassistant.helpers import device_registry, area_registry

        for mod in (area_registry, device_registry, entity_registry):
            await mod.async_get(hass).async_load()
        import aiohttp, custom_components.pulse_monitor as integration

        session = aiohttp.ClientSession()
        integration.async_get_clientsession = lambda hass: session
        await async_setup_component(hass, "persistent_notification", {})
        state = {
            "nodes": [],
            "activeAlerts": [],
            "containers": [
                {"vmid": 101, "name": "sample", "lastBackup": "0001-01-01T00:00:00Z"}
            ],
        }

        async def serve(req):
            if req.headers.get("X-API-Token") != "test":
                raise web.HTTPUnauthorized
            return web.json_response(state)

        app = web.Application()
        app.router.add_get("/api/state", serve)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        url = f"http://127.0.0.1:{runner.addresses[0][1]}"
        try:
            flow = hass.config_entries.flow
            form = await flow.async_init("pulse_monitor", context={"source": "user"})
            for token in ("bad", "test"):
                form = await flow.async_configure(
                    form["flow_id"], {"url": url, "token": token}
                )
                if token == "bad":
                    assert form["errors"]["base"] == "invalid_auth", form
            entry = form["result"]
            await hass.async_block_till_done()
            print(entry.state, hass.states.async_entity_ids())
            assert (
                len(
                    entity_registry.async_entries_for_config_entry(
                        entity_registry.async_get(hass), entry.entry_id
                    )
                )
                == 27
            )
            assert len(hass.states.async_entity_ids()) == 22
            assert any(
                s.entity_id.endswith("no_backup_record") and s.state == "1"
                for s in hass.states.async_all()
            )
            events = []
            hass.bus.async_listen(
                "pulse_monitor_alert", lambda event: events.append(event.data["change"])
            )
            alert = {
                "id": "a",
                "startTime": "2026-01-02T00:00:00Z",
                "level": "critical",
            }
            for items in ([alert], [alert], []):
                state["activeAlerts"] = items
                await entry.runtime_data.async_refresh()
                await hass.async_block_till_done()
            assert events == ["opened", "cleared"], events
            assert await hass.config_entries.async_unload(entry.entry_id)
            print("Smoke passed")
        finally:
            await runner.cleanup()
            await session.close()
            await hass.async_stop(force=True)


asyncio.run(main())
