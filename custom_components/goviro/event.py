"""Eveniment la încheierea unei activități, pentru automatizări."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import GoviroEntry
from .const import SPORTS
from .entity import GoviroEntity
from .sensor import details


async def async_setup_entry(
    hass: HomeAssistant, entry: GoviroEntry, add: AddEntitiesCallback
) -> None:
    """Adaugă evenimentul."""
    add([Finished(entry.runtime_data, "finished")])


class Finished(GoviroEntity, EventEntity):
    """Se aprinde la fiecare activitate nouă."""

    _attr_event_types = list(SPORTS.values())

    async def async_added_to_hass(self) -> None:
        """Ascultă activitățile noi."""
        self.async_on_remove(
            async_dispatcher_connect(self.hass, self.hub.signal_new, self._new)
        )

    @callback
    def _new(self, act: dict[str, Any]) -> None:
        self._trigger_event(
            SPORTS[act["sp"]],
            {
                "title": act["t"],
                "distance_km": round(act["m"] / 1000, 2),
                "duration_min": round(act["s"] / 60),
                **details(act),
            },
        )
        self.async_write_ha_state()
