"""Client for the Orange Livebox Play TV (Poland) remote-control API."""
import json
import logging
import time
from collections import OrderedDict

import aiohttp
import requests
from fuzzywuzzy import process

from .channels import CHANNELS
from .epg import async_get_current_program as async_get_cprg
from .keys import KEYS

_LOGGER = logging.getLogger(__name__)

__version__ = "0.0.5"

LOGO_URL = "https://klient.orange.pl/tv-pakiety/channels/{}-logo.png"


class LiveboxPlayTv:
    def __init__(self, hostname, port, timeout=3):
        self.hostname = hostname
        self.port = port
        self.timeout = timeout
        self._cache_channel_img = {}
        self._media_type = None
        self._media_state = None
        self._osd_contex = None
        self._media_position = None
        self._epg_id = None
        self._standby_state = None
        self._timeshift_state = None
        self._mac_address = None
        self._name = None
        self._wol_support = None

    @property
    def _url(self):
        return "http://{}:{}/remoteControl/cmd".format(self.hostname, self.port)

    async def async_update(self):
        _LOGGER.debug("Refresh Orange API data")
        data = await self.async_rq("10")
        res = (data or {}).get("result", {}).get("data")
        if not res:
            raise ConnectionError("Empty response from Livebox Play TV")
        _LOGGER.debug("async_rq %s", res)
        self._media_type = res.get("playedMediaType")
        self._media_state = res.get("playedMediaState")
        self._osd_contex = res.get("osdContext")
        self._media_position = res.get("playedMediaPosition")
        self._epg_id = res.get("playedMediaId")
        self._standby_state = res.get("activeStandbyState")
        self._timeshift_state = res.get("timeShiftingState")
        self._mac_address = res.get("macAddress")
        self._name = res.get("friendlyName")
        self._wol_support = res.get("wol_support")

    @property
    def standby_state(self):
        return self._standby_state == "0"

    @property
    def channel(self):
        return self.get_current_channel_name()

    @property
    def channel_img(self):
        return self.get_current_channel_image()

    @channel.setter
    def channel(self, value):
        self.set_channel(value)

    @property
    def epg_id(self):
        return self._epg_id

    @epg_id.setter
    def epg_id(self, value):
        self.set_epg_id(value)

    @property
    def osd_context(self):
        return self._osd_contex

    @property
    def media_state(self):
        return self._media_state

    @property
    def media_position(self):
        return self._media_position

    @property
    def media_type(self):
        return self._media_type

    @property
    def timeshift_state(self):
        return self._timeshift_state

    @property
    def mac_address(self):
        return self._mac_address

    @property
    def name(self):
        return self._name

    @property
    def wol_support(self):
        return self._wol_support == "0"

    @property
    def is_on(self):
        return self.standby_state

    def rq(self, operation, params=None):
        get_params = OrderedDict({"operation": operation})
        if params:
            get_params.update(params)
            _LOGGER.debug("GET parameters: %s", get_params)
        resp = requests.get(self._url, params=get_params, timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()

    async def async_rq(self, operation, params=None):
        get_params = OrderedDict({"operation": operation})
        if params:
            get_params.update(params)
            _LOGGER.debug("GET parameters: %s", get_params)
        timeout = aiohttp.ClientTimeout(total=self.timeout)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(self._url, params=get_params) as resp:
                resp.raise_for_status()
                return await resp.json(content_type=None)

    def turn_on(self):
        if not self.standby_state:
            self.press_key(key=KEYS["POWER"])
            time.sleep(2)
            self.press_key(key=KEYS["OK"])

    def turn_off(self):
        if self.standby_state:
            return self.press_key(key=KEYS["POWER"])

    async def async_get_current_program(self):
        channel = self.channel
        if channel and channel != "N/A":
            return await async_get_cprg(channel)

    def get_current_channel(self):
        return self.get_channel_from_epg_id(self._epg_id)

    def get_current_channel_name(self):
        channel = self.get_current_channel()
        if channel is None:
            return None
        name = channel["name"]
        if name == "N/A":
            if self.osd_context == "Catchup":
                return "Catchup"
            if self.osd_context == "AdvPlayer":
                return "Replay"
        return name

    def get_current_channel_image(self):
        channel = self.channel
        if not channel or channel == "N/A":
            return None
        return self.get_channel_image(channel)

    def get_channel_image(self, channel, skip_cache=False):
        if not channel:
            _LOGGER.error("Channel is not set. Could not retrieve image.")
            return None
        if channel in self._cache_channel_img and not skip_cache:
            return self._cache_channel_img[channel]
        for item in CHANNELS:
            if item["name"] == channel:
                img = LOGO_URL.format(item["logo"])
                self._cache_channel_img[channel] = img
                return img
        return None

    def get_channels(self):
        return CHANNELS

    def get_channel_names(self, json_output=False):
        names = [x["name"] for x in CHANNELS]
        return json.dumps(names) if json_output else names

    def get_channel_info(self, channel):
        if channel.startswith("#"):
            idx = channel[1:]
            for chan in CHANNELS:
                if chan["index"] == idx:
                    return chan
            return None
        for chan in CHANNELS:
            if chan["name"].lower() == channel.lower():
                return chan
        match = process.extractOne(channel, [c["name"] for c in CHANNELS])
        if not match:
            return None
        return next(c for c in CHANNELS if c["name"] == match[0])

    def get_channel_epg_id(self, channel):
        info = self.get_channel_info(channel)
        return info["epg_id"] if info else None

    def get_channel_from_epg_id(self, epg_id):
        for chan in CHANNELS:
            if chan["epg_id"] == epg_id:
                return chan
        return None

    def set_epg_id(self, epg_id):
        if epg_id is None:
            _LOGGER.error("Unknown channel, cannot tune")
            return None
        epg_id_str = str(epg_id).rjust(10, "*")
        chan = self.get_channel_from_epg_id(epg_id)
        _LOGGER.info("Tune to %s", chan["name"] if chan else epg_id)
        return self.rq("09", OrderedDict([("epg_id", epg_id_str), ("uui", 1)]))

    def set_channel(self, channel):
        return self.set_epg_id(self.get_channel_epg_id(channel))

    def _key_name(self, key_id):
        for name, kid in KEYS.items():
            if kid == key_id:
                return name

    def press_key(self, key, mode=0):
        """mode: 0 press, 1 long press, 2 release after long press."""
        if isinstance(key, str):
            assert key in KEYS, "No such key: {}".format(key)
            key = KEYS[key]
        _LOGGER.info("Press key %s", self._key_name(key))
        return self.rq("01", OrderedDict([("key", key), ("mode", mode)]))

    def volume_up(self):
        return self.press_key(KEYS["VOL+"])

    def volume_down(self):
        return self.press_key(KEYS["VOL-"])

    def mute(self):
        return self.press_key(KEYS["MUTE"])

    def channel_up(self):
        return self.press_key(KEYS["CH+"])

    def channel_down(self):
        return self.press_key(KEYS["CH-"])

    def play_pause(self):
        return self.press_key(KEYS["PLAY/PAUSE"])

    def play(self):
        if self.media_state == "PAUSE":
            return self.play_pause()
        _LOGGER.debug("Media is already playing.")

    def pause(self):
        if self.media_state == "PLAY":
            return self.play_pause()
        _LOGGER.debug("Media is already paused.")
