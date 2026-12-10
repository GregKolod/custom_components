"""Support for interface with an Orange Livebox Play TV appliance."""
from datetime import timedelta
import logging

import aiohttp
import voluptuous as vol

from homeassistant.components.media_player import (
    PLATFORM_SCHEMA,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT
import homeassistant.helpers.config_validation as cv
import homeassistant.util.dt as dt_util

from . import epg
from .liveboxplaytv import LiveboxPlayTv

_LOGGER = logging.getLogger(__name__)

DEFAULT_NAME = "Orange TV"
DEFAULT_PORT = 8080

SUPPORT_LIVEBOXPLAYTV = (
    MediaPlayerEntityFeature.TURN_OFF
    | MediaPlayerEntityFeature.TURN_ON
    | MediaPlayerEntityFeature.NEXT_TRACK
    | MediaPlayerEntityFeature.PAUSE
    | MediaPlayerEntityFeature.PREVIOUS_TRACK
    | MediaPlayerEntityFeature.VOLUME_STEP
    | MediaPlayerEntityFeature.VOLUME_MUTE
    | MediaPlayerEntityFeature.SELECT_SOURCE
    | MediaPlayerEntityFeature.PLAY
)

SCAN_INTERVAL = timedelta(seconds=10)

PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend(
    {
        vol.Required(CONF_HOST): cv.string,
        vol.Optional(CONF_PORT, default=DEFAULT_PORT): cv.port,
        vol.Optional(CONF_NAME, default=DEFAULT_NAME): cv.string,
    }
)


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    """Set up the Orange Livebox Play TV platform."""
    device = LiveboxPlayTvDevice(
        config[CONF_HOST], config[CONF_PORT], config[CONF_NAME]
    )
    async_add_entities([device], True)


class LiveboxPlayTvDevice(MediaPlayerEntity):
    """Representation of an Orange Livebox Play TV."""

    _attr_supported_features = SUPPORT_LIVEBOXPLAYTV

    def __init__(self, host, port, name):
        self._client = LiveboxPlayTv(host, port)
        self._attr_name = name
        self._muted = False
        self._state = None
        self._channel_list = {}
        self._current_channel = None
        self._current_program = None
        self._media_duration = None
        self._media_remaining_time = None
        self._media_image_url = None
        self._media_last_updated = None
        self._summary = None
        self._description = None

    async def async_update(self):
        """Retrieve the latest data."""
        try:
            await self._client.async_update()
        except (aiohttp.ClientError, TimeoutError, ConnectionError, ValueError) as err:
            _LOGGER.debug("Livebox Play TV unavailable: %s", err)
            self._state = None
            return

        self._state = self.refresh_state()
        self.refresh_channel_list()
        channel = self._client.channel
        self._current_channel = channel
        self._current_program = None
        self._summary = None
        self._description = None
        self._media_duration = None
        self._media_remaining_time = None
        self._media_image_url = self._client.get_current_channel_image()

        if channel is None:
            return

        try:
            program = await self._client.async_get_current_program()
        except Exception as err:  # noqa: BLE001 - EPG scraping must not break the entity
            _LOGGER.warning("Could not fetch EPG for %s: %s", channel, err)
            return
        if not program:
            return

        self._current_program = program.get("name")
        self._media_duration = epg.get_program_duration(program)
        self._media_remaining_time = epg.get_remaining_time(program)
        self._media_last_updated = dt_util.utcnow()
        self._summary = program.get("summary")
        self._description = program.get("description")
        if program.get("img"):
            self._media_image_url = program["img"]

    @property
    def available(self):
        return self._state is not None

    @property
    def state(self):
        return self._state

    @property
    def is_volume_muted(self):
        return self._muted

    @property
    def source(self):
        return self._current_channel

    @property
    def source_list(self):
        return [self._channel_list[c] for c in sorted(self._channel_list)]

    @property
    def media_content_type(self):
        return self._client.media_type

    @property
    def media_image_url(self):
        return self._media_image_url

    @property
    def media_title(self):
        if self._current_channel:
            if self._current_program:
                return f"{self._current_channel}: {self._current_program}"
            return self._current_channel
        return None

    @property
    def media_duration(self):
        return self._media_duration

    @property
    def media_position(self):
        return self._media_remaining_time

    @property
    def media_position_updated_at(self):
        return self._media_last_updated

    @property
    def extra_state_attributes(self):
        return {"summary": self._summary, "description": self._description}

    def refresh_channel_list(self):
        self._channel_list = {
            int(c["index"]): c["name"] for c in self._client.get_channels()
        }

    def refresh_state(self):
        state = self._client.media_state
        if state == "PLAY":
            return MediaPlayerState.PLAYING
        if state == "PAUSE":
            return MediaPlayerState.PAUSED
        return MediaPlayerState.ON if self._client.is_on else MediaPlayerState.OFF

    def turn_off(self):
        self._state = MediaPlayerState.OFF
        self._client.turn_off()

    def turn_on(self):
        self._state = MediaPlayerState.ON
        self._client.turn_on()

    def volume_up(self):
        self._client.volume_up()

    def volume_down(self):
        self._client.volume_down()

    def mute_volume(self, mute):
        self._muted = mute
        self._client.mute()

    def media_play_pause(self):
        self._client.play_pause()

    def select_source(self, source):
        self._client.set_channel(source)

    def media_play(self):
        self._state = MediaPlayerState.PLAYING
        self._client.play()

    def media_pause(self):
        self._state = MediaPlayerState.PAUSED
        self._client.pause()

    def media_next_track(self):
        self._client.channel_up()

    def media_previous_track(self):
        self._client.channel_down()
