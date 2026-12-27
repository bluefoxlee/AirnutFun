""" Constants """
# Base component constants
DOMAIN = "airnut"
VERSION = "2.2.0"
ISSUE_URL = "https://github.com/billhu1996/Airnut/issues"
ISSUE_URL2 = "https://github.com/zllikey/AirnutFun/issues"
ATTRIBUTION = ""

# Configuration
ATTR_TEMPERATURE = "temperature"
ATTR_HUMIDITY = "humidity"
ATTR_PM25 = "pm25"
ATTR_BATTERY = "battery"
ATTR_VOLUME = "volume"
ATTR_TIME = "time"
ATTR_WEATHE = "weathe"

CONF_IP = "ip"
CONF_NAME = "name"
CONF_NIGHT_START_HOUR = "night_start_hour"
CONF_NIGHT_END_HOUR = "night_end_hour"
CONF_IS_NIGHT_UPDATE = "is_night_update"
CONF_WEATHE_CODE = "weathe_code"
CONF_WEATHER_LATITUDE = "weather_latitude"
CONF_WEATHER_LONGITUDE = "weather_longitude"
CONF_DISPLAY_TIME_OFFSET = "display_time_offset"

#Unit
MEASUREMENT_UNITE_DICT = {
    ATTR_TEMPERATURE: "°C",
    ATTR_HUMIDITY: "%",
    ATTR_PM25: "μg/m³",
    ATTR_BATTERY: "%",
    ATTR_WEATHE: None
}

# Defaults
DEFAULT_SCAN_INTERVAL = 600
DEFAULT_ENTRY_SCAN_INTERVAL = 120
DEFAULT_NIGHT_START_HOUR = "00:00:00"
DEFAULT_NIGHT_END_HOUR = "00:00:00"
DEFAULT_IS_NIGHT_UPDATE = True
DEFAULT_WEATHE_CODE = "101010100"
DEFAULT_WEATHER_LATITUDE = 24.44
DEFAULT_WEATHER_LONGITUDE = 118.32
DEFAULT_DISPLAY_TIME_OFFSET = 8
DEFAULT_SENSOR_NAME = "空氣果 Fun"

# Config-flow validation limits. The legacy YAML path remains unchanged.
MIN_SCAN_INTERVAL = 10
MAX_SCAN_INTERVAL = 86400
MIN_DISPLAY_TIME_OFFSET = 0
MAX_DISPLAY_TIME_OFFSET = 24
