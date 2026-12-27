"""Airnut Platform"""

import logging
import datetime
import json
import re
import select
import voluptuous as vol
import threading
import time
import requests
from socket import socket, AF_INET, SOCK_STREAM, SOL_SOCKET, SO_REUSEADDR

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

import homeassistant.helpers.config_validation as cv
from homeassistant.const import (
    CONF_SCAN_INTERVAL,
)

from .const import (
    DOMAIN,
    ATTR_TEMPERATURE,
    ATTR_HUMIDITY,
    ATTR_PM25,
    ATTR_BATTERY,
    ATTR_VOLUME,
    ATTR_WEATHE,
    ATTR_TIME,
    CONF_DISPLAY_TIME_OFFSET,
    CONF_IS_NIGHT_UPDATE,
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
    DEFAULT_WEATHE_CODE,
    DEFAULT_WEATHER_LATITUDE,
    DEFAULT_WEATHER_LONGITUDE,
)

HOST_IP = "0.0.0.0"
SCAN_INTERVAL = datetime.timedelta(seconds=120)
ZERO_TIME = datetime.datetime.fromtimestamp(0)
weathestate = 0
weathe_status = ""
weathe_code = DEFAULT_WEATHE_CODE
weather_latitude = DEFAULT_WEATHER_LATITUDE
weather_longitude = DEFAULT_WEATHER_LONGITUDE
display_time_offset = DEFAULT_DISPLAY_TIME_OFFSET


CONFIG_SCHEMA = vol.Schema(
    {
        DOMAIN: vol.Schema(
            {
                vol.Optional(CONF_NIGHT_START_HOUR, default=ZERO_TIME): cv.datetime,
                vol.Optional(CONF_NIGHT_END_HOUR, default=ZERO_TIME): cv.datetime,
                vol.Optional(CONF_IS_NIGHT_UPDATE, default=DEFAULT_IS_NIGHT_UPDATE): cv.boolean,
                vol.Optional(CONF_SCAN_INTERVAL, default=SCAN_INTERVAL): cv.time_period,
                vol.Optional(CONF_WEATHE_CODE, default=DEFAULT_WEATHE_CODE): cv.string,
                vol.Optional(
                    CONF_DISPLAY_TIME_OFFSET, default=DEFAULT_DISPLAY_TIME_OFFSET
                ): cv.positive_int,
            }
        )
    },
    extra=vol.ALLOW_EXTRA,
)

_LOGGER = logging.getLogger(__name__)

ip_data_dict = {}
socket_ip_dict = {}
sockfda = {}


def _format_time(value):
    """Return an AirNut-compatible HHMMSS value from YAML or UI input."""

    if isinstance(value, (datetime.datetime, datetime.time)):
        return value.strftime("%H%M%S")
    if isinstance(value, str):
        for time_format in ("%H:%M:%S", "%H:%M", "%H%M%S"):
            try:
                return datetime.datetime.strptime(value, time_format).strftime("%H%M%S")
            except ValueError:
                continue
    return "000000"


def _as_timedelta(value):
    """Normalize the legacy timedelta and the UI's seconds value."""

    if isinstance(value, datetime.timedelta):
        return value
    if isinstance(value, (int, float)):
        return datetime.timedelta(seconds=value)
    return SCAN_INTERVAL


def _legacy_weather_coordinates(city_code):
    """Map the user's previous weather codes to coordinate-based locations."""

    if str(city_code or "") == "101010100":
        return 25.0330, 121.5654
    if str(city_code or "") == "101230201":
        # The user selected Xiamen because the previous provider lacked Kinmen.
        return DEFAULT_WEATHER_LATITUDE, DEFAULT_WEATHER_LONGITUDE
    return DEFAULT_WEATHER_LATITUDE, DEFAULT_WEATHER_LONGITUDE


def _entry_settings(entry):
    """Return runtime settings stored by a config entry."""

    options = entry.options
    return {
        CONF_NIGHT_START_HOUR: options.get(
            CONF_NIGHT_START_HOUR, DEFAULT_NIGHT_START_HOUR
        ),
        CONF_NIGHT_END_HOUR: options.get(CONF_NIGHT_END_HOUR, DEFAULT_NIGHT_END_HOUR),
        CONF_IS_NIGHT_UPDATE: options.get(
            CONF_IS_NIGHT_UPDATE, DEFAULT_IS_NIGHT_UPDATE
        ),
        CONF_SCAN_INTERVAL: options.get(CONF_SCAN_INTERVAL, DEFAULT_ENTRY_SCAN_INTERVAL),
        CONF_WEATHE_CODE: options.get(CONF_WEATHE_CODE, DEFAULT_WEATHE_CODE),
        CONF_WEATHER_LATITUDE: options.get(
            CONF_WEATHER_LATITUDE,
            _legacy_weather_coordinates(options.get(CONF_WEATHE_CODE))[0],
        ),
        CONF_WEATHER_LONGITUDE: options.get(
            CONF_WEATHER_LONGITUDE,
            _legacy_weather_coordinates(options.get(CONF_WEATHE_CODE))[1],
        ),
        CONF_DISPLAY_TIME_OFFSET: options.get(
            CONF_DISPLAY_TIME_OFFSET, DEFAULT_DISPLAY_TIME_OFFSET
        ),
    }


def _set_global_settings(settings):
    """Keep the existing AirNut protocol globals in sync with UI/YAML settings."""

    global weathe_code
    global weather_latitude
    global weather_longitude
    global display_time_offset
    weathe_code = settings.get(CONF_WEATHE_CODE, DEFAULT_WEATHE_CODE)
    legacy_coordinates = _legacy_weather_coordinates(
        settings.get(CONF_WEATHE_CODE, DEFAULT_WEATHE_CODE)
    )
    weather_latitude = float(settings.get(CONF_WEATHER_LATITUDE, legacy_coordinates[0]))
    weather_longitude = float(settings.get(CONF_WEATHER_LONGITUDE, legacy_coordinates[1]))
    display_time_offset = settings.get(
        CONF_DISPLAY_TIME_OFFSET, DEFAULT_DISPLAY_TIME_OFFSET
    )


def _ensure_weather_thread(domain_data):
    """Start the legacy weather updater once for this Home Assistant instance."""

    weather_thread = domain_data.get("weather_thread")
    if weather_thread and weather_thread.is_alive():
        return

    weather_thread = threading.Thread(
        target=func_weather,
        name="airnut_weather",
        daemon=True,
    )
    weather_thread.start()
    domain_data["weather_thread"] = weather_thread


def _ensure_server(hass, settings, source):
    """Create the shared socket server for either YAML or config-entry setup."""

    domain_data = hass.data.setdefault(DOMAIN, {})
    settings = dict(settings)
    server = domain_data.get("server")

    if source == "yaml":
        domain_data["yaml_configured"] = True

    if server is None:
        _set_global_settings(settings)
        _ensure_weather_thread(domain_data)
        server = AirnutSocketServer(
            settings.get(CONF_NIGHT_START_HOUR, ZERO_TIME),
            settings.get(CONF_NIGHT_END_HOUR, ZERO_TIME),
            settings.get(CONF_IS_NIGHT_UPDATE, DEFAULT_IS_NIGHT_UPDATE),
            _as_timedelta(settings.get(CONF_SCAN_INTERVAL, SCAN_INTERVAL)),
            settings.get(CONF_WEATHE_CODE, DEFAULT_WEATHE_CODE),
            settings,
        )
        domain_data["server"] = server
    elif source == "yaml" or not domain_data.get("yaml_configured"):
        _set_global_settings(settings)
        server.apply_config(settings)

    return server


def setup(hass, config):
    """Set up platform using YAML."""

    hass.data.setdefault(DOMAIN, {})
    if DOMAIN in config:
        _ensure_server(hass, config[DOMAIN], "yaml")
    return True


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up the integration and retain support for legacy YAML."""

    hass.data.setdefault(DOMAIN, {})
    if DOMAIN in config:
        _ensure_server(hass, config[DOMAIN], "yaml")
    return True



_WEATHER_HEADERS = {
    "Referer": "https://www.weather.com.cn/",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/86.0.4240.198 Safari/537.36"
    ),
}


_WEATHER_TEXT_MAP = {
    "晴": "晴",
    "多云": "多雲",
    "阴": "陰",
    "阵雨": "陣雨",
    "雷阵雨": "雷雨",
    "雷阵雨伴有冰雹": "雷雨冰雹",
    "雨夹雪": "雨夾雪",
    "小雨": "小雨",
    "中雨": "中雨",
    "大雨": "大雨",
    "暴雨": "暴雨",
    "大暴雨": "暴雨",
    "特大暴雨": "暴雨",
    "阵雪": "陣雪",
    "小雪": "小雪",
    "中雪": "中雪",
    "大雪": "大雪",
    "暴雪": "暴雪",
    "雾": "霧",
    "冻雨": "凍雨",
    "沙尘暴": "沙塵暴",
    "强沙尘暴": "強沙塵",
    "扬沙": "揚沙",
    "浮尘": "浮塵",
    "霾": "霾",
}


def _normalize_weather_text(weather):
    """Convert the provider's simplified, verbose label to concise Traditional Chinese."""

    weather = str(weather or "").strip()
    if not weather:
        return ""
    if weather in _WEATHER_TEXT_MAP:
        return _WEATHER_TEXT_MAP[weather]

    # Keep unknown combinations readable, such as "多云转晴" -> "多雲轉晴".
    return weather.translate(
        str.maketrans(
            {
                "云": "雲",
                "阴": "陰",
                "阵": "陣",
                "夹": "夾",
                "雾": "霧",
                "冻": "凍",
                "尘": "塵",
                "扬": "揚",
                "转": "轉",
            }
        )
    )


def _weather_to_airnut_state(weather):
    """Convert Chinese weather text to the AirNut numeric weather state."""

    weather = str(weather or "").strip()
    exact_states = {
        "晴": 0,
        "陰": 1,
        "多雲": 1,
        "雨": 3,
        "陣雨": 3,
        "雷陣雨": 3,
        "雷陣雨伴有冰雹": 3,
        "雨夾雪": 6,
        "小雨": 3,
        "中雨": 3,
        "大雨": 3,
        "暴雨": 3,
        "大暴雨": 3,
        "特大暴雨": 3,
        "陣雪": 5,
        "小雪": 5,
        "中雪": 5,
        "大雪": 5,
        "暴雪": 5,
        "霧": 2,
        "凍雨": 6,
        "沙塵暴": 2,
        "霾": 2,
    }
    if weather in exact_states:
        return exact_states[weather]

    # Forecast text can contain transitions such as "多雲轉晴". Keep the
    # broad mapping used by the original integration for those values too.
    if any(token in weather for token in ("雷", "雨")):
        return 3
    if "雪" in weather:
        return 5
    if any(token in weather for token in ("霧", "霾", "沙塵", "浮塵")):
        return 2
    if any(token in weather for token in ("多雲", "陰", "雲")):
        return 1
    return 0 if "晴" in weather else 1


def _parse_weather_com_cn_response(response_text):
    """Parse weather.com's legacy JavaScript response into a weather label."""

    match = re.search(r"dataSK\s*=\s*(\{.*?\})\s*;?\s*$", response_text, re.S)
    if not match:
        raise ValueError("weather.com.cn response did not contain dataSK")

    data = json.loads(match.group(1))
    weather = _normalize_weather_text(data.get("weather", ""))
    if not weather:
        raise ValueError("weather.com.cn response did not contain weather")
    return weather


def _parse_weather_com_cn_forecast_response(response_text):
    """Parse the same provider's city forecast response as a fallback."""

    match = re.search(r'"weatherinfo"\s*:\s*(\{.*?\})', response_text, re.S)
    if not match:
        raise ValueError("weather.com.cn forecast response did not contain weatherinfo")

    data = json.loads(match.group(1))
    weather = _normalize_weather_text(data.get("weather", ""))
    if not weather:
        raise ValueError("weather.com.cn forecast response did not contain weather")
    return weather


def _fetch_weather_status():
    """Fetch current modeled conditions from Open-Meteo for the saved location."""

    response = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": weather_latitude,
            "longitude": weather_longitude,
            "current": "weather_code",
            "timezone": "Asia/Taipei",
        },
        timeout=15,
    )
    response.raise_for_status()
    code = response.json().get("current", {}).get("weather_code")
    if code is None:
        raise ValueError("Open-Meteo response did not contain current.weather_code")
    code = int(code)
    if code in (0, 1):
        return "晴"
    if code == 2:
        return "多雲"
    if code == 3:
        return "陰"
    if code in (45, 48):
        return "霧"
    if code in (51, 53, 55, 56, 57):
        return "毛毛雨"
    if code in (61, 63, 65, 66, 67, 80, 81, 82):
        return "陣雨" if code >= 80 else "雨"
    if code in (71, 73, 75, 77, 85, 86):
        return "雪"
    if code in (95, 96, 99):
        return "雷雨"
    raise ValueError(f"Unsupported Open-Meteo weather_code: {code}")


def func_weather():
    global weathestate
    global weathe_status
    errcount = 0
    while True:
        try:
            weather = _fetch_weather_status()
            weathe_status = weather
            weathestate = _weather_to_airnut_state(weather)
            _LOGGER.info(
                "Airnut weather updated: location=%.5f,%.5f weather=%s state=%s",
                weather_latitude,
                weather_longitude,
                weather,
                weathestate,
            )
            errcount = 0
            time.sleep(600)
        except Exception as err:  # Keep the socket service alive if weather is unavailable.
            errcount = errcount + 1
            _LOGGER.warning(
                "Airnut weather update failed for location=%.5f,%.5f (%s/%s): %s",
                weather_latitude,
                weather_longitude,
                errcount,
                3,
                err,
            )
            if errcount >= 3:
                errcount = 0
                time.sleep(600)
            else:
                time.sleep(30)



def get_time():
    return (datetime.datetime.utcnow() + datetime.timedelta(hours=8)).strftime("%Y-%m-%d %H:%M:%S")

def get_time_unix():
    # AirNut expects local display time encoded as unix timestamp, not true UTC.
    global display_time_offset
    local_time = datetime.datetime.now() + datetime.timedelta(hours=display_time_offset)
    return int(local_time.timestamp())
        
async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry):
    domain_data = hass.data.setdefault(DOMAIN, {})
    _ensure_server(hass, _entry_settings(entry), "entry")
    domain_data.setdefault("config_entries", set()).add(entry.entry_id)

    await hass.config_entries.async_forward_entry_setups(entry, ("sensor",))
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry):
    """Unload a config entry."""

    unload_ok = await hass.config_entries.async_unload_platforms(entry, ("sensor",))
    if not unload_ok:
        return False

    domain_data = hass.data.get(DOMAIN, {})
    config_entries = domain_data.get("config_entries", set())
    config_entries.discard(entry.entry_id)

    # YAML and all UI entries share one TCP listener. Do not close it while
    # another source still uses it.
    if not config_entries and not domain_data.get("yaml_configured"):
        server = domain_data.pop("server", None)
        if server:
            await hass.async_add_executor_job(server.unload)

    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Apply Options Flow changes without restarting Home Assistant."""

    domain_data = hass.data.get(DOMAIN, {})
    if domain_data.get("yaml_configured"):
        _LOGGER.warning("Airnut YAML 設定仍在使用；請移除 YAML 後再使用 UI 選項")
        return

    server = domain_data.get("server")
    if server is None:
        return

    settings = _entry_settings(entry)
    _set_global_settings(settings)
    server.apply_config(settings)
    await hass.async_add_executor_job(server.update)

class AirnutSocketServer:

    def __init__(self, night_start_hour, night_end_hour, is_night_update, scan_interval,weathe_code,config):
        self._lastUpdateTime = ZERO_TIME
        self.apply_config({
            CONF_NIGHT_START_HOUR: night_start_hour,
            CONF_NIGHT_END_HOUR: night_end_hour,
            CONF_IS_NIGHT_UPDATE: is_night_update,
            CONF_SCAN_INTERVAL: scan_interval,
            CONF_WEATHE_CODE: weathe_code,
        })
        self._config = config

        self._socketServer = socket(AF_INET, SOCK_STREAM)
        self._socketServer.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)
        try:
            self._socketServer.bind((HOST_IP, 10512))
            self._socketServer.listen(5)
        except OSError as e:
            _LOGGER.error("server got %s", e)
            pass

        global socket_ip_dict
        socket_ip_dict[self._socketServer] = HOST_IP

        _LOGGER.debug("socket Server loaded")
        self.update()

    def apply_config(self, settings):
        """Apply shared runtime settings from YAML or Options Flow."""

        self._night_start_hour = _format_time(
            settings.get(CONF_NIGHT_START_HOUR, DEFAULT_NIGHT_START_HOUR)
        )
        self._night_end_hour = _format_time(
            settings.get(CONF_NIGHT_END_HOUR, DEFAULT_NIGHT_END_HOUR)
        )
        self._is_night_update = settings.get(
            CONF_IS_NIGHT_UPDATE, DEFAULT_IS_NIGHT_UPDATE
        )
        self._scan_interval = _as_timedelta(
            settings.get(CONF_SCAN_INTERVAL, SCAN_INTERVAL)
        )
        self._weathe_code = settings.get(CONF_WEATHE_CODE, DEFAULT_WEATHE_CODE)
        self._config = settings

    def get_state(self):
        return "new"

    def object_to_json_data(self, object):
        return json.dumps(object).encode('utf-8')

    def json_string_to_object(self, data):
        try:
            return json.loads(data)
        except:
            return None

    def _send_detect_after_delay(self, sock, detect_msg):
        """Send the delayed detect packet without blocking sensor updates."""

        if sock not in socket_ip_dict:
            return
        try:
            sock.send(self.object_to_json_data(detect_msg))
        except OSError as err:
            _LOGGER.warning("Delayed Airnut detect send failed: %s", err)
            socket_ip_dict.pop(sock, None)
            try:
                sock.close()
            except OSError:
                pass

    def update(self):
        global socket_ip_dict

        read_sockets, write_sockets, error_sockets = select.select(socket_ip_dict.keys(), [], [], 0)

        self.deal_error_sockets(error_sockets)
        self.deal_read_sockets(read_sockets)

        now_time = datetime.datetime.now()
        if now_time - self._lastUpdateTime < self._scan_interval:
            return True
        
        self._lastUpdateTime = now_time

        now_time_str = datetime.datetime.now().strftime("%H%M%S")
        if ((self._is_night_update is False) and
            (self._night_start_hour < now_time_str or self._night_end_hour > now_time_str)):
            return True

        self.deal_write_sockets(socket_ip_dict.keys())
        
        return True
    
    def deal_error_sockets(self, error_sockets):
        global socket_ip_dict
        for sock in error_sockets:
            del socket_ip_dict[sock]
    
    def deal_read_sockets(self, read_sockets):
        #接收数据
        detect_msg = {"common": {"device": "Fun_pm25", "protocol": "detect"}, "param": {"fromport": 8023, "airid": 1010695, "fromhost": "one"}}
        global weathestate
        check_msg = {"common": {"code": 0, "protocol": "get_weather"}, "param": {"weather": "weathercode", "time": get_time_unix()}}
        check_msg=json.dumps(check_msg)
        check_msg=check_msg.replace("weathercode",str(weathestate))
        check_msg=json.loads(check_msg)
        
        global ip_data_dict
        global sockfda
        for sock in read_sockets:
            if sock == self._socketServer:
                _LOGGER.info("going to accept new connection")
                try:
                    sockfd, (host, _) = sock.accept()
                    sockfd.settimeout(1)
                    sockfda = sockfd
                    socket_ip_dict[sockfd] = host
                    _LOGGER.info("Client (%s) connected", socket_ip_dict[sockfd])
                    try:
                        #连接首先发送一次对时
                        sockfd.send(self.object_to_json_data(check_msg))
                        # Preserve the device's 15-second protocol delay, but
                        # do it outside the HA sensor update worker.
                        timer = threading.Timer(
                            15,
                            self._send_detect_after_delay,
                            args=(sockfd, detect_msg),
                        )
                        timer.daemon = True
                        timer.start()
                    except OSError as e:
                        _LOGGER.error("Client error 1 %s", e)
                        sockfd.shutdown(2)
                        sockfd.close()
                        del socket_ip_dict[sockfd]
                        continue
                        
                except OSError:
                    _LOGGER.warning("Client accept failed")
                    continue
            else:
                originData = None
                try:
                    originData = sock.recv(1024)
                    _LOGGER.debug("Receive originData %s", originData)
                except OSError as e:
                    _LOGGER.warning("Processing Client error 2 %s", e)
                    continue
                if originData:
                    datas = originData.decode('utf-8').split("\n\r")
                    for singleData in datas:
                        jsonData = self.json_string_to_object(singleData)
                        if (jsonData is not None and
                            jsonData["common"]["protocol"] == "login"):
                            sock.send(self.object_to_json_data({"common": {"data": {}, "code": 0, "protocol": "login"}}))
                        if (jsonData is not None and
                            jsonData["common"]["protocol"] == "post"):
                            global weathe_status
                            ip_data_dict[socket_ip_dict[sock]] = {
                                ATTR_PM25: int(jsonData["param"]["pm25"]),
                                ATTR_TEMPERATURE: format(float(jsonData["param"]["t"]), '.1f'),
                                ATTR_HUMIDITY: format(float(jsonData["param"]["h"]), '.1f'),
                                ATTR_BATTERY: int(jsonData["param"]["battery"]),
                                ATTR_WEATHE: weathe_status,
                                ATTR_TIME: get_time(),
                            }
                            _LOGGER.debug("ip_data_dict %s", ip_data_dict)
                        if (jsonData is not None and
                            jsonData["common"]["protocol"] == "heartbeat"):
                            #心跳一次更新一次时间和天气
                            sock.send(self.object_to_json_data(check_msg))
                            continue
    def deal_write_sockets(self, write_sockets):
        #发送数据
        #持续检测，持续亮屏，风扇问题晚上很吵 ，调整 SCAN_INTERVAL = datetime.timedelta(seconds=60)  里面的数字
        global socket_ip_dict
        global weathestate
        check_msg = {"common": {"device": "Fun_pm25", "protocol": "detect"}, "param": {"fromport": 8023, "airid": 1010695, "fromhost": "interval"}}
        for sock in write_sockets:
            if sock == self._socketServer:
                continue
            try:
                sock.send(self.object_to_json_data(check_msg))
            except:
                del socket_ip_dict[sock]


    def get_data(self, ip):
        try:
            global ip_data_dict
            return ip_data_dict[ip]
        except:
            return {}

    def get_weather_status(self):
        """Return the latest weather text fetched for the AirNut display."""

        return weathe_status or None

    def unload(self):
        """Signal shutdown of sock."""
        _LOGGER.info("AirnutSensor Sock close")
        socket_ip_dict.pop(self._socketServer, None)
        try:
            self._socketServer.shutdown(2)
        except OSError:
            pass
        self._socketServer.close()
