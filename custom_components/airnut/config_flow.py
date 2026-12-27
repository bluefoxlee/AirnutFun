"""Config and Options flows for the Airnut Fun socket integration."""

from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import callback
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers import selector

from .const import (
    CONF_DISPLAY_TIME_OFFSET,
    CONF_IP,
    CONF_IS_NIGHT_UPDATE,
    CONF_NAME,
    CONF_NIGHT_END_HOUR,
    CONF_NIGHT_START_HOUR,
    CONF_WEATHE_CODE,
    CONF_WEATHER_LATITUDE,
    CONF_WEATHER_LONGITUDE,
    DEFAULT_DISPLAY_TIME_OFFSET,
    DEFAULT_ENTRY_SCAN_INTERVAL,
    DEFAULT_IS_NIGHT_UPDATE,
    DEFAULT_NIGHT_END_HOUR,
    DEFAULT_NIGHT_START_HOUR,
    DEFAULT_SENSOR_NAME,
    DEFAULT_WEATHE_CODE,
    DEFAULT_WEATHER_LATITUDE,
    DEFAULT_WEATHER_LONGITUDE,
    DOMAIN,
    MAX_DISPLAY_TIME_OFFSET,
    MAX_SCAN_INTERVAL,
    MIN_DISPLAY_TIME_OFFSET,
    MIN_SCAN_INTERVAL,
)


def _weather_coordinate_defaults(defaults: dict) -> tuple[float, float]:
    """Preserve existing entries while moving weather lookup to coordinates."""

    if CONF_WEATHER_LATITUDE in defaults and CONF_WEATHER_LONGITUDE in defaults:
        return float(defaults[CONF_WEATHER_LATITUDE]), float(defaults[CONF_WEATHER_LONGITUDE])
    if str(defaults.get(CONF_WEATHE_CODE, "")) == "101010100":
        return 25.0330, 121.5654
    return DEFAULT_WEATHER_LATITUDE, DEFAULT_WEATHER_LONGITUDE


def _settings_schema(defaults: dict, include_identity: bool = False) -> dict:
    """Build the shared setup/options form schema."""

    weather_latitude, weather_longitude = _weather_coordinate_defaults(defaults)

    schema = {
        vol.Required(
            CONF_NIGHT_START_HOUR,
            default=defaults.get(CONF_NIGHT_START_HOUR, DEFAULT_NIGHT_START_HOUR),
        ): selector.TimeSelector(),
        vol.Required(
            CONF_NIGHT_END_HOUR,
            default=defaults.get(CONF_NIGHT_END_HOUR, DEFAULT_NIGHT_END_HOUR),
        ): selector.TimeSelector(),
        vol.Required(
            CONF_IS_NIGHT_UPDATE,
            default=defaults.get(CONF_IS_NIGHT_UPDATE, DEFAULT_IS_NIGHT_UPDATE),
        ): cv.boolean,
        vol.Required(
            CONF_SCAN_INTERVAL,
            default=defaults.get(CONF_SCAN_INTERVAL, DEFAULT_ENTRY_SCAN_INTERVAL),
        ): vol.All(
            vol.Coerce(int),
            vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL),
        ),
        vol.Required(CONF_WEATHER_LATITUDE, default=weather_latitude): vol.All(
            vol.Coerce(float), vol.Range(min=-90, max=90)
        ),
        vol.Required(CONF_WEATHER_LONGITUDE, default=weather_longitude): vol.All(
            vol.Coerce(float), vol.Range(min=-180, max=180)
        ),
        vol.Required(
            CONF_DISPLAY_TIME_OFFSET,
            default=defaults.get(
                CONF_DISPLAY_TIME_OFFSET, DEFAULT_DISPLAY_TIME_OFFSET
            ),
        ): vol.All(
            vol.Coerce(int),
            vol.Range(
                min=MIN_DISPLAY_TIME_OFFSET,
                max=MAX_DISPLAY_TIME_OFFSET,
            ),
        ),
    }
    if include_identity:
        schema = {
            vol.Required(CONF_IP): vol.All(cv.string, vol.Length(min=1)),
            vol.Optional(CONF_NAME, default=DEFAULT_SENSOR_NAME): vol.All(
                cv.string, vol.Length(min=1)
            ),
            **schema,
        }
    return vol.Schema(schema)


def _entry_options(user_input: dict) -> dict:
    """Keep only runtime settings in ConfigEntry.options."""

    options = {
        key: user_input[key]
        for key in (
            CONF_NIGHT_START_HOUR,
            CONF_NIGHT_END_HOUR,
            CONF_IS_NIGHT_UPDATE,
            CONF_SCAN_INTERVAL,
            CONF_WEATHER_LATITUDE,
            CONF_WEATHER_LONGITUDE,
            CONF_DISPLAY_TIME_OFFSET,
        )
    }
    for key in (CONF_NIGHT_START_HOUR, CONF_NIGHT_END_HOUR):
        value = options[key]
        if hasattr(value, "strftime"):
            options[key] = value.strftime("%H:%M:%S")
    return options


class AirnutConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle adding an Airnut Fun device through the Home Assistant UI."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Add one Airnut Fun device and its five sensor entities."""

        if user_input is not None:
            ip = user_input[CONF_IP].strip()
            name = user_input[CONF_NAME].strip() or DEFAULT_SENSOR_NAME
            await self.async_set_unique_id(ip)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=name,
                data={CONF_IP: ip, CONF_NAME: name},
                options=_entry_options(user_input),
            )

        return self.async_show_form(
            step_id="user",
            data_schema=_settings_schema({}, include_identity=True),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Return the options flow for an existing Airnut entry."""

        return AirnutOptionsFlowHandler()


class AirnutOptionsFlowHandler(config_entries.OptionsFlow):
    """Edit runtime settings without changing the legacy protocol."""

    async def async_step_init(self, user_input=None):
        """Handle the options form."""

        if user_input is not None:
            return self.async_create_entry(title="", data=_entry_options(user_input))

        return self.async_show_form(
            step_id="init",
            data_schema=_settings_schema(self.config_entry.options),
        )
