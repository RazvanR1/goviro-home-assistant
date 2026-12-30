"""Calendarul activităților."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import GoviroEntry
from .entity import GoviroEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: GoviroEntry, add: AddEntitiesCallback
) -> None:
    """Adaugă calendarul."""
    add([Activities(entry.runtime_data, "activities")])


def _event(act: dict[str, Any]) -> CalendarEvent:
    info = [f"{act['m'] / 1000:.1f} km".replace(".", ",")] if act["m"] else []
    info.append(f"{round(act['s'] / 60)} min")
    if "hr" in act:
        info.append(f"{round(act['hr'])} bpm")
    return CalendarEvent(
        start=dt_util.as_local(dt_util.utc_from_timestamp(act["z"] - max(act["s"], 60))),
        end=dt_util.as_local(dt_util.utc_from_timestamp(act["z"])),
        summary=act["t"] or "Goviro",
        description=", ".join(info),
        uid=str(act["z"]),
    )


class Activities(GoviroEntity, CalendarEntity):
    """Fiecare activitate, la ora ei."""

    @property
    def event(self) -> CalendarEvent | None:
        """Ultima activitate."""
        last = self.hub.phone.last
        return _event(last) if last else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Activitățile dintr-un interval."""
        lo, hi = start_date.timestamp(), end_date.timestamp()
        return [
            _event(a)
            for a in self.hub.phone.acts
            if a["z"] > lo and a["z"] - max(a["s"], 60) < hi
        ]
