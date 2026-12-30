"""Senzorii Goviro."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfLength, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import GoviroEntry, Hub
from .const import SPORTS
from .date import Phone, midnight, monday
from .entity import GoviroEntity


def details(act: dict[str, Any]) -> dict[str, Any]:
    """Cifrele care depind de sport."""
    out: dict[str, Any] = {}
    if act["m"] and act["s"]:
        if act["sp"] in (1, 2, 3):
            out["pace_min_km"] = round(act["s"] / 60 / (act["m"] / 1000), 2)
        else:
            out["speed_km_h"] = round(act["m"] / act["s"] * 3.6, 1)
    if "hr" in act:
        out["heart_rate"] = round(act["hr"])
    if "up" in act:
        out["ascent_m"] = round(act["up"])
    return out


def _week(now: datetime) -> datetime:
    return monday(now)


def _month(now: datetime) -> datetime:
    return midnight(now).replace(day=1)


def _year(now: datetime) -> datetime:
    return midnight(now).replace(month=1, day=1)


@dataclass(frozen=True, kw_only=True)
class GoviroSensor(SensorEntityDescription):
    """Un senzor și felul în care se calculează."""

    value: Callable[[Phone, datetime], Any]
    start: Callable[[datetime], datetime] | None = None


def _km(key: str, start: Callable[[datetime], datetime]) -> GoviroSensor:
    return GoviroSensor(
        key=key,
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=1,
        start=start,
        value=lambda p, now: round(p.since(start(now)).meters / 1000, 2),
    )


def _last(get: Callable[[dict[str, Any]], Any]) -> Callable[[Phone, datetime], Any]:
    return lambda p, now: get(p.last) if p.last else None


SENSORS = (
    GoviroSensor(key="last", value=_last(lambda a: a["t"] or "Goviro")),
    GoviroSensor(
        key="last_distance",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=1,
        value=_last(lambda a: round(a["m"] / 1000, 2)),
    ),
    GoviroSensor(
        key="last_duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value=_last(lambda a: round(a["s"] / 60)),
    ),
    GoviroSensor(
        key="last_end",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=_last(lambda a: dt_util.utc_from_timestamp(a["z"])),
    ),
    _km("week_distance", _week),
    GoviroSensor(
        key="week_duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.TOTAL,
        start=_week,
        value=lambda p, now: round(p.since(_week(now)).seconds / 60),
    ),
    GoviroSensor(
        key="week_count",
        state_class=SensorStateClass.TOTAL,
        start=_week,
        value=lambda p, now: p.since(_week(now)).count,
    ),
    _km("month_distance", _month),
    _km("year_distance", _year),
    GoviroSensor(
        key="total_distance",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=0,
        value=lambda p, now: round(p.total_meters / 1000, 2),
    ),
    GoviroSensor(
        key="streak",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda p, now: p.streak(now),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: GoviroEntry, add: AddEntitiesCallback
) -> None:
    """Adaugă senzorii."""
    add(Sensor(entry.runtime_data, d) for d in SENSORS)


class Sensor(GoviroEntity, SensorEntity):
    """Un senzor calculat din activități."""

    entity_description: GoviroSensor

    def __init__(self, hub: Hub, description: GoviroSensor) -> None:
        """Leagă senzorul de descrierea lui."""
        super().__init__(hub, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Valoarea de acum."""
        return self.entity_description.value(self.hub.phone, dt_util.now())

    @property
    def last_reset(self) -> datetime | None:
        """Începutul săptămânii, al lunii sau al anului."""
        start = self.entity_description.start
        return start(dt_util.now()) if start else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Amănuntele ultimei activități."""
        last = self.hub.phone.last
        if self.entity_description.key != "last" or last is None:
            return None
        return {"sport": SPORTS[last["sp"]], **details(last)}
