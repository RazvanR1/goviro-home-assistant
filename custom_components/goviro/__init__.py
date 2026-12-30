"""Goviro: activitățile de pe telefon, în Home Assistant."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
import json
import logging
from pathlib import Path
from typing import Any

from aiohttp import web
import voluptuous as vol

from homeassistant.components import panel_custom, webhook, websocket_api
from homeassistant.components.frontend import async_remove_panel
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_WEBHOOK_ID, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import (
    async_dispatcher_connect,
    async_dispatcher_send,
)
from homeassistant.helpers.event import (
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .const import CONF_DEVICE, CONF_NAME, CONF_REFRESH, CONF_UID, DOMAIN, VERSION
from .cont import FULL, POLL, Account, LoginError, ReachError
from .date import MAX_BODY, MESSAGE, Phone

_LOGGER = logging.getLogger(__name__)
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.CALENDAR, Platform.EVENT, Platform.SENSOR]
SIGNAL_ANY = f"{DOMAIN}_schimbat"
PANEL = "goviro"
PENDING = f"{DOMAIN}_nou"  # primul mesaj, venit în timpul legării

type GoviroEntry = ConfigEntry[Hub]


class Hub:
    """Datele unui telefon, păstrate și după repornire."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Pregătește locul de păstrare."""
        self.hass = hass
        self.entry = entry
        self.store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.{entry.entry_id}", private=True, atomic_writes=True
        )
        self.phone = Phone({"act": [], "pornit": None})
        self.signal = f"{DOMAIN}_{entry.entry_id}"
        self.signal_new = f"{self.signal}_nou"
        self.device = DeviceInfo(
            identifiers={(DOMAIN, entry.data[CONF_DEVICE])},
            name=entry.title,
            manufacturer="Goviro",
            model="Cont" if CONF_UID in entry.data else "Telefon",
        )

    async def load(self) -> None:
        """Ia datele venite la legare sau pe cele păstrate."""
        first = self.hass.data.get(PENDING, {}).pop(self.entry.data[CONF_DEVICE], None)
        if first is not None:
            await self.store.async_save(first)
        if (data := first or await self.store.async_load()) is not None:
            self.phone = Phone(data)

    @callback
    def refresh(self) -> None:
        """Anunță entitățile și pagina Goviro."""
        async_dispatcher_send(self.hass, self.signal)
        async_dispatcher_send(self.hass, SIGNAL_ANY)

    async def receive(self, message: dict[str, Any]) -> None:
        """Pune datele noi în locul celor vechi."""
        old = {a["z"] for a in self.phone.acts}
        self.phone = Phone(message)
        await self.store.async_save(message)
        self.refresh()
        fresh = dt_util.utcnow().timestamp() - 86400
        for act in self.phone.acts:
            if act["z"] not in old and act["z"] > fresh:
                async_dispatcher_send(self.hass, self.signal_new, act)


async def read_message(request: web.Request) -> dict[str, Any] | None:
    """Citește și verifică mesajul; None dacă nu e de la Goviro."""
    if (request.content_length or 0) > MAX_BODY:
        return None
    try:
        return MESSAGE(json.loads(await request.text()))
    except (ValueError, RecursionError, vol.Invalid) as err:
        _LOGGER.warning("Mesaj Goviro nepotrivit: %s", err)
        return None


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Pregătește ce e comun tuturor telefoanelor."""
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                "/goviro_static", str(Path(__file__).parent / "frontend"), True
            )
        ]
    )
    websocket_api.async_register_command(hass, ws_subscribe)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: GoviroEntry) -> bool:
    """Pornește un telefon sau un cont legat."""
    hub = Hub(hass, entry)
    await hub.load()
    entry.runtime_data = hub
    poll = await _account(hass, entry, hub) if CONF_UID in entry.data else None

    async def handle(
        hass: HomeAssistant, webhook_id: str, request: web.Request
    ) -> web.Response:
        message = await read_message(request)
        if message is None or message["dev"] != entry.data[CONF_DEVICE]:
            return web.json_response({"goviro": 0}, status=400)
        await hub.receive(message)
        return web.json_response({"goviro": 1, "v": VERSION})

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    if poll:
        entry.async_on_unload(async_track_time_interval(hass, poll, POLL))
    else:
        webhook.async_register(
            hass, DOMAIN, entry.title, entry.data[CONF_WEBHOOK_ID], handle,
            allowed_methods=["POST"],
        )
        entry.async_on_unload(
            lambda hook=entry.data[CONF_WEBHOOK_ID]: webhook.async_unregister(hass, hook)
        )

    @callback
    def new_day(_: datetime) -> None:
        hub.refresh()  # săptămâna, luna și anul pot începe din nou

    entry.async_on_unload(
        async_track_time_change(hass, new_day, hour=0, minute=0, second=5)
    )
    if PANEL not in hass.data.get("frontend_panels", {}):
        await panel_custom.async_register_panel(
            hass,
            frontend_url_path=PANEL,
            webcomponent_name="goviro-panel",
            sidebar_title="Goviro",
            sidebar_icon="mdi:bike-fast",
            module_url=f"/goviro_static/panou.js?v={VERSION}",
        )
    async_dispatcher_send(hass, SIGNAL_ANY)
    return True


async def _account(
    hass: HomeAssistant, entry: GoviroEntry, hub: Hub
) -> Callable[[datetime], Any]:
    """Citește contul și întoarce funcția care îl recitește."""
    account = Account(
        async_get_clientsession(hass), entry.data[CONF_UID], entry.data[CONF_REFRESH]
    )
    rides: dict[str, Any] = {}
    copy: dict[int, Any] = {}
    last = seen = None
    full = dt_util.utcnow()

    async def read(everything: bool) -> None:
        nonlocal rides, copy, last, seen, full
        new, at = await account.rides(None if everything else last)
        if everything:
            full = dt_util.utcnow()
        last = at
        rides = new if everything else {**rides, **new}
        try:
            fresh, seen = await account.copy(seen)
        except ReachError as err:
            _LOGGER.debug("Copia contului nu poate fi citită: %s", err)
            fresh = None
        if fresh is not None:
            copy = fresh
        # copia are tot istoricul; serverul poate avea o tură mai nouă decât ea
        acts = sorted(({a["z"]: a for a in rides.values()} | copy).values(), key=lambda a: a["z"])
        if acts != hub.phone.acts:
            await hub.receive({"act": acts, "pornit": None})

    async def poll(_: datetime) -> None:
        try:
            await read(dt_util.utcnow() - full > FULL)
        except LoginError:
            entry.async_start_reauth(hass)
        except ReachError as err:
            _LOGGER.debug("Serverul Goviro nu răspunde: %s", err)

    try:
        await read(True)
    except LoginError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except ReachError as err:
        if not hub.phone.acts:
            raise ConfigEntryNotReady(str(err)) from err
    return poll


async def async_unload_entry(hass: HomeAssistant, entry: GoviroEntry) -> bool:
    """Oprește un telefon."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    if not [e for e in hass.config_entries.async_loaded_entries(DOMAIN) if e is not entry]:
        async_remove_panel(hass, PANEL)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: GoviroEntry) -> None:
    """Șterge și datele păstrate."""
    await Hub(hass, entry).store.async_remove()
    async_dispatcher_send(hass, SIGNAL_ANY)


@websocket_api.websocket_command({vol.Required("type"): "goviro/subscribe"})
@callback
def ws_subscribe(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Trimite paginii Goviro datele, acum și la fiecare schimbare."""

    @callback
    def send() -> None:
        now = dt_util.now()
        people = [
            {
                "id": entry.entry_id,
                "nume": entry.data[CONF_NAME] or entry.title,
                "act": entry.runtime_data.phone.acts,
                "pornit": entry.runtime_data.phone.running(now),
                "serie": entry.runtime_data.phone.streak(now),
            }
            for entry in hass.config_entries.async_loaded_entries(DOMAIN)
        ]
        connection.send_message(
            websocket_api.event_message(msg["id"], {"oameni": people})
        )

    stop: Callable[[], None] = async_dispatcher_connect(hass, SIGNAL_ANY, send)
    connection.subscriptions[msg["id"]] = stop
    connection.send_result(msg["id"])
    send()
