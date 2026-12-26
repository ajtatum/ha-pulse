import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.update_coordinator import UpdateFailed
from yarl import URL

from . import DOMAIN, fetch


class Flow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return Options()

    async def async_step_user(self, user_input=None):
        return await self.form("user", user_input)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self.form("reauth_confirm", user_input)

    async def form(self, step, values):
        errors = {}
        old = self._get_reauth_entry() if step != "user" else None
        if values:
            try:
                url = URL(old.data["url"] if old else values["url"].strip())
                if (
                    url.scheme not in ("https", "http")
                    or not url.host
                    or url.user is not None
                    or url.password is not None
                    or url.query_string
                    or url.fragment
                    or not url.port
                ):
                    raise ValueError
                data = {"url": str(url).rstrip("/"), "token": values["token"].strip()}
                if not data["token"] or any(ch.isspace() for ch in data["token"]):
                    raise ValueError
                if old is None:
                    await self.async_set_unique_id(data["url"])
                    self._abort_if_unique_id_configured()
                await fetch(self.hass, data, "state")
            except ValueError:
                errors["base"] = "invalid_input"
            except ConfigEntryAuthFailed:
                errors["base"] = "invalid_auth"
            except UpdateFailed:
                errors["base"] = "cannot_connect"
            else:
                if old:
                    return self.async_update_reload_and_abort(old, data_updates=data)
                return self.async_create_entry(title=f"Pulse {url.host}", data=data)
        schema = {} if old else {vol.Required("url"): str}
        schema[vol.Required("token")] = TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        )
        return self.async_show_form(
            step_id=step, data_schema=vol.Schema(schema), errors=errors
        )


class Options(config_entries.OptionsFlowWithReload):
    async def async_step_init(self, user_input=None):
        if user_input:
            return self.async_create_entry(title="", data=user_input)
        opts = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        "interval", default=opts.get("interval", 120)
                    ): vol.All(vol.Coerce(int), vol.Range(min=30, max=3600)),
                    vol.Required("hours", default=opts.get("hours", 36)): vol.All(
                        vol.Coerce(int), vol.Range(min=1, max=8760)
                    ),
                }
            ),
        )
