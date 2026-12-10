"""EPG scraper for programtv.onet.pl."""
import datetime
import logging

import aiohttp
from bs4 import BeautifulSoup
from fuzzywuzzy import process

_CACHE = {}
_LOGGER = logging.getLogger(__name__)
BASE_URL = "https://programtv.onet.pl"
FAKE_IMG = (
    "http://ocdn.eu/program-tv-transforms/1/LCFktlEYWRtL2IzNzk5OGMwYTExODlhNWNmYzA4ZWY5"
    "OTQwNTllNTQ4N2Q3N2U2Y2RkMWVlMTIxMGU4NTRmYjdiYzllNmNmNjKRlQLNASwAwsM"
)
_TIMEOUT = aiohttp.ClientTimeout(total=15)


async def _async_request_soup(url, session=None):
    """Perform a GET request and return a BeautifulSoup parser."""
    _LOGGER.debug("GET %s", url)
    if session is None:
        async with aiohttp.ClientSession(timeout=_TIMEOUT) as own:
            return await _async_request_soup(url, own)
    async with session.get(url) as resp:
        resp.raise_for_status()
        return BeautifulSoup(await resp.text(), "html.parser")


async def async_get_channels(no_cache=False, refresh_interval=4):
    """Get channel list and corresponding urls."""
    now = datetime.datetime.now()
    max_age = datetime.timedelta(hours=refresh_interval)
    cache = _CACHE.get("channels")
    if cache and not no_cache:
        if now - cache["last_updated"] < max_age:
            return cache
        _CACHE.pop("channels", None)

    soup = await _async_request_soup(BASE_URL + "/stacje")
    ul = soup.find("ul", class_="channelList")
    channels = {}
    for li in ul.find_all("li") if ul else []:
        link = li.find("a")
        if link and link.get("href") and link.get("title"):
            channels[link["title"]] = BASE_URL + link["href"]
    if channels:
        _CACHE["channels"] = {"last_updated": now, "data": channels}
        return _CACHE["channels"]
    _LOGGER.error("Channel list is empty - programtv.onet.pl layout changed?")
    return None


async def async_determine_channel(channel):
    """Return the EPG channel name best matching `channel`."""
    channel_data = await async_get_channels()
    if not channel_data:
        _LOGGER.error("No channel data. Cannot determine requested channel.")
        return None
    channels = list(channel_data["data"].keys())
    if channel in channels:
        return channel
    match = process.extractOne(channel, channels)
    if not match:
        return None
    _LOGGER.debug("No direct match for %s. Guessed %s", channel, match[0])
    return match[0]


def get_program_duration(program):
    """Program duration in seconds."""
    start = program.get("start_time")
    end = program.get("end_time")
    if not start or not end:
        _LOGGER.debug("Could not determine program start/end: %s", program)
        return None
    return int((end - start).total_seconds())


def get_current_program_progress(program):
    """Progress of the program in %."""
    duration = get_program_duration(program)
    if not duration:
        return None
    elapsed = (datetime.datetime.now() - program["start_time"]).total_seconds()
    return elapsed * 100 / duration


def get_remaining_time(program):
    """Seconds elapsed since the start of the current program (0 if ended)."""
    start = program.get("start_time")
    end = program.get("end_time")
    if not start or not end:
        _LOGGER.debug("Could not determine program start/end: %s", program)
        return None
    now = datetime.datetime.now()
    if now > end:
        return 0
    return int((now - start).total_seconds())


async def _async_program_details(session, url):
    """Return (description, image) from a program detail page."""
    try:
        soup = await _async_request_soup(url, session)
        desc_tag = soup.find("p", class_="entryDesc")
        desc = desc_tag.text.strip() if desc_tag else ""
        img_tag = soup.find("img", attrs={"class": "lazyImg"})
        img = "http:" + img_tag["data-original"] if img_tag else ""
        if img == FAKE_IMG:
            img = ""
        return desc, img
    except Exception as exc:  # noqa: BLE001
        _LOGGER.debug("No details for %s: %s", url, exc)
        return "", ""


async def async_get_program_guide(channel, no_cache=False, refresh_interval=4):
    """Get the program data for a channel."""
    chan = await async_determine_channel(channel)
    if not chan:
        return None

    now = datetime.datetime.now()
    max_age = datetime.timedelta(hours=refresh_interval)
    cached = _CACHE.get("guide", {}).get(chan)
    if cached and not no_cache:
        if now - cached["last_updated"] < max_age:
            return cached["data"]
        _CACHE["guide"].pop(chan, None)

    chans = await async_get_channels()
    url = (chans or {}).get("data", {}).get(chan)
    if not url:
        _LOGGER.error("Could not determine URL for %s", chan)
        return None

    async with aiohttp.ClientSession(timeout=_TIMEOUT) as session:
        soup = await _async_request_soup(url, session)
        emissions = soup.find("div", class_="emissions")
        if not emissions or not emissions.find("ul"):
            _LOGGER.error("Unexpected EPG page layout for %s", chan)
            return None
        items = emissions.find("ul").find_all("li")
        day = datetime.datetime.strptime(
            emissions.find("span", class_="date").find("span").text.strip(),
            "%Y-%m-%d",
        ).date()

        programs = []
        for i, item in enumerate(items):
            try:
                link = item.find("a")
                name = link.text.strip()
                prog_url = BASE_URL + link["href"]
                type_tag = item.find("span", class_="type")
                prog_type = type_tag.text.strip() if type_tag else ""
                titles = item.find("div", class_="titles")
                p_tag = titles.find("p") if titles else None
                summary = p_tag.text.strip() if p_tag else ""

                start_t = datetime.datetime.strptime(
                    item.find("span", class_="hour").text.strip(), "%H:%M"
                )
                try:
                    stop_t = datetime.datetime.strptime(
                        items[i + 1].find("span", class_="hour").text.strip(), "%H:%M"
                    )
                except (IndexError, AttributeError, ValueError):
                    stop_t = start_t + datetime.timedelta(hours=2)

                prog_start = datetime.datetime.combine(day, start_t.time())
                if start_t > stop_t:
                    day += datetime.timedelta(days=1)
                prog_end = datetime.datetime.combine(day, stop_t.time())

                desc, img = await _async_program_details(session, prog_url)
                programs.append(
                    {
                        "name": name,
                        "type": prog_type,
                        "img": img,
                        "url": prog_url,
                        "summary": summary,
                        "start_time": prog_start,
                        "end_time": prog_end,
                        "description": desc,
                    }
                )
            except Exception as exc:  # noqa: BLE001
                _LOGGER.error("Error parsing program for %s: %s", chan, exc)

    if programs:
        _CACHE.setdefault("guide", {})[chan] = {"last_updated": now, "data": programs}
    return programs


async def async_get_current_program(channel, no_cache=False):
    """Get the current program info."""
    guide = await async_get_program_guide(channel, no_cache)
    if not guide:
        _LOGGER.warning("Could not retrieve TV program for %s", channel)
        return None
    now = datetime.datetime.now()
    for prog in guide:
        if prog["start_time"] < now < prog["end_time"]:
            return prog
    return None
