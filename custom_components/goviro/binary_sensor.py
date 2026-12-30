"""Activitate în desfășurare."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import GoviroEntry
from .const import CONF_UID, SPORTS
from .entity import GoviroEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: GoviroEntry, add: AddEntitiesCallback
) -> None:
    """Adaugă senzorul."""
    if CONF_UID not in entry.data:  # contul nu știe ce faci chiar acum
        add([Running(entry.runtime_data, "running")])


class Running(GoviroEntity, BinarySensorEntity):
    """Pornit cât timp înregistrezi."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING

    @property
    def is_on(self) -> bool:
        """Dacă înregistrează acum."""
        return self.hub.phone.running(dt_util.utcnow()) is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Sportul și ora pornirii."""
        if (live := self.hub.phone.running(dt_util.utcnow())) is None:
            return {}
        return {
            "sport": SPORTS[live["sp"]],
            "started_at": dt_util.utc_from_timestamp(live["t"]).isoformat(),
        }
