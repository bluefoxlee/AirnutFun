"""
Support for Airnut Fun plant sensor.
Developer by billhu
modify by zllikey
10.0.0.10 apn.airnut.com apn2.airnut.com
"""
import logging
import datetime
import voluptuous as vol
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.components.sensor import PLATFORM_SCHEMA
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
import homeassistant.helpers.config_validation as cv

from .const import (
    DOMAIN,
    ATTR_TEMPERATURE,
    ATTR_HUMIDITY,
    ATTR_PM25,
    ATTR_BATTERY,
    ATTR_WEATHE,
    ATTR_VOLUME,
    ATTR_TIME,
    CONF_IP,
    CONF_NAME,
    DEFAULT_SENSOR_NAME,
    MEASUREMENT_UNITE_DICT,
)

CONF_TYPE = "type"
DEFAULT_NAME = DEFAULT_SENSOR_NAME

SENSOR_NAMES = {
    ATTR_TEMPERATURE: "溫度",
    ATTR_HUMIDITY: "濕度",
    ATTR_PM25: "空氣品質",
    ATTR_BATTERY: "電量",
    ATTR_WEATHE: "天氣",
}

SENSOR_ICONS = {
    ATTR_TEMPERATURE: "mdi:thermometer",
    ATTR_HUMIDITY: "mdi:water-percent",
    ATTR_PM25: "mdi:blur",
    ATTR_BATTERY: "mdi:battery",
    ATTR_WEATHE: "mdi:weather-windy",
}

_LOGGER = logging.getLogger(__name__)

# AirNut Fun is a push-style socket integration.  The sensor platform still
# needs to poll the shared cache, but the default 30-second interval can cause
# overlapping socket reads while the device reconnects.  Keep the Home
# Assistant entity polling deliberately slow; the AirNut display protocol and
# its own command interval remain unchanged.
SCAN_INTERVAL = datetime.timedelta(seconds=600)
PARALLEL_UPDATES = 1

PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend({
    vol.Optional(CONF_NAME, default=DEFAULT_NAME): cv.string,
    vol.Required(CONF_IP): cv.string,
    vol.Required(CONF_TYPE): vol.Any(ATTR_TEMPERATURE, ATTR_HUMIDITY, ATTR_PM25, ATTR_BATTERY,ATTR_WEATHE),
})

async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    """Setup the sensor platform."""
    if DOMAIN in hass.data:
        server = hass.data[DOMAIN]['server']
        async_add_entities([AirnutSensor(config, server)],True)
     
async def async_setup_entry(hass, entry, async_add_entities):
    """Setup sensor platform."""
    if DOMAIN in hass.data:
        server = hass.data[DOMAIN]['server']
        sensor_types = (
            (entry.data[CONF_TYPE],)
            if entry.data.get(CONF_TYPE)
            else (
                ATTR_TEMPERATURE,
                ATTR_HUMIDITY,
                ATTR_PM25,
                ATTR_BATTERY,
                ATTR_WEATHE,
            )
        )
        entities = []
        for sensor_type in sensor_types:
            config = dict(entry.data)
            config[CONF_TYPE] = sensor_type
            config["unique_id_prefix"] = (
                f"{DOMAIN}_{entry.data[CONF_IP].replace(':', '_').replace('.', '_')}"
            )
            entities.append(AirnutSensor(config, server))
        async_add_entities(entities, False)
    return True

class AirnutSensor(Entity):
    """Implementing the Airnut 1S sensor."""

    def __init__(self, config, server):
        """Initialize the sensor."""
        _LOGGER.info("AirnutSensor __init__")
        self.config = config
        self._server = server
        self._type = config.get(CONF_TYPE)
        self._ip = config.get(CONF_IP)
        self._device_name = config.get(CONF_NAME) or DEFAULT_NAME
        # Translate the old English default without changing user-supplied
        # custom device names.
        if self._device_name == "Airnut Fun":
            self._device_name = DEFAULT_NAME
        self._name = SENSOR_NAMES.get(self._type, self._type)
        self._icon = SENSOR_ICONS.get(self._type)
        self._attr_name = self._name
        self._attr_icon = self._icon
        self._attr_has_entity_name = True
        self._state = None
        self._state_attrs = {
            self._type: None,
            ATTR_TIME: None,
        }
#        await self.hass.async_add_executor_job(self.async_update)

    @property
    def unique_id(self):
        """Return a unique ID to use for this sensor."""
        if self.config.get("unique_id"):
            return self.config["unique_id"]
        prefix = self.config.get("unique_id_prefix")
        return f"{prefix}_{self._type}" if prefix else None

    @property
    def name(self):
        """Return the name of the sensor."""
        return self._name

    @property
    def icon(self):
        """Return the icon for this sensor."""
        return self._icon

    @property
    def device_info(self):
        """Group the Airnut sensors under one named device."""
        return DeviceInfo(
            identifiers={(DOMAIN, self._ip)},
            name=self._device_name,
            manufacturer="AirNut",
            model="Fun",
        )

    @property
    def state(self):
        """Return the state of the sensor."""
        return self._state

    @property
    def extra_state_attributes(self):
        """Return the state of the sensor."""
        return self._state_attrs
    
    @property
    def unit_of_measurement(self):
        """Return the unit this state is expressed in."""
        return MEASUREMENT_UNITE_DICT[self._type]

    async def async_added_to_hass(self):
        """Add the entity without blocking Home Assistant startup.

        AirNut Fun is a push socket integration.  The device may be offline
        or may need a moment to reconnect after Home Assistant starts, so an
        immediate forced refresh here can leave bootstrap waiting on the
        entity.  The normal sensor platform polling will perform the first
        refresh after startup; until then the entity remains unknown.
        """
        self.async_on_remove(
            self.hass.bus.async_listen_once(
                EVENT_HOMEASSISTANT_STARTED,
                self._async_home_assistant_started,
            )
        )

    async def _async_home_assistant_started(self, _event):
        """Refresh once after bootstrap has completed."""
        self.async_schedule_update_ha_state(True)

    async def async_update(self):
        if self._type == ATTR_WEATHE:
            # Weather is sent to the AirNut display by the socket protocol and
            # is also exposed as the optional Chinese text entity in HA.
            self._state = await self.hass.async_add_executor_job(
                self._server.get_weather_status
            )
            self._state_attrs[self._type] = self._state
            return
        await self.hass.async_add_executor_job(self._server.update)
        try:
            data = self._server.get_data(self._ip)
            self._state = data[self._type]
            self._state_attrs[self._type] = self._state
            self._state_attrs[ATTR_TIME] = data[ATTR_TIME]
        except:
            _LOGGER.info("AirnutSensor get data error with ip %s", self._ip)
            return
