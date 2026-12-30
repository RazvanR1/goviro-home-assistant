"""Activitățile primite de pe telefon și cifrele care se scot din ele."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import voluptuous as vol

from .const import SPORTS

MAX_BODY = 3_000_000


def _num(lo: float, hi: float) -> Callable[[Any], float]:
    def check(value: Any) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise vol.Invalid("nu e număr")
        if not lo <= value <= hi:
            raise vol.Invalid("în afara limitelor")
        return value

    return check


def _text(size: int) -> Callable[[Any], str]:
    def check(value: Any) -> str:
        if not isinstance(value, str):
            raise vol.Invalid("nu e text")
        return value.strip()[:size]

    return check


def _sport(value: Any) -> int | str:
    if isinstance(value, bool) or not isinstance(value, (int, str)) or value not in SPORTS:
        raise vol.Invalid("sport necunoscut")
    return value


ACTIVITY = vol.Schema(
    {
        vol.Required("z"): vol.All(_num(0, 4e9), vol.Coerce(int)),  # sfârșitul, în secunde
        vol.Required("s"): _num(0, 3e6),  # durata, în secunde
        vol.Required("m"): _num(0, 1e8),  # metri
        vol.Required("sp"): _sport,
        vol.Optional("t", default=""): _text(120),
        vol.Optional("hr"): _num(20, 260),
        vol.Optional("up"): _num(0, 1e5),
    },
    extra=vol.REMOVE_EXTRA,
)

MESSAGE = vol.Schema(
    {
        vol.Required("goviro"): 1,
        vol.Required("dev"): vol.All(str, vol.Match(r"^[A-Za-z0-9_-]{8,64}\Z")),
        vol.Optional("nume", default=""): _text(40),
        vol.Optional("v", default=""): _text(20),
        vol.Optional("pornit", default=None): vol.Any(
            None,
            vol.Schema(
                {
                    vol.Required("t"): vol.All(_num(0, 4e9), vol.Coerce(int)),
                    vol.Required("sp"): _sport,
                },
                extra=vol.REMOVE_EXTRA,
            ),
        ),
        vol.Required("act"): vol.All([ACTIVITY], vol.Length(max=20000)),
    },
    extra=vol.REMOVE_EXTRA,
)


@dataclass
class Period:
    """Suma pe o perioadă."""

    start: datetime
    meters: float = 0
    seconds: float = 0
    count: int = 0


@dataclass
class Phone:
    """Ce a trimis un telefon."""

    message: dict[str, Any]
    acts: list[dict[str, Any]] = field(init=False)

    def __post_init__(self) -> None:
        """Așază activitățile de la cea mai veche la cea mai nouă."""
        self.acts = sorted(self.message["act"], key=lambda a: a["z"])

    @property
    def last(self) -> dict[str, Any] | None:
        """Ultima activitate."""
        return self.acts[-1] if self.acts else None

    @property
    def total_meters(self) -> float:
        """Toți metrii."""
        return sum(a["m"] for a in self.acts)

    def running(self, now: datetime) -> dict[str, Any] | None:
        """Activitatea în desfășurare; după 24 de ore se consideră uitată."""
        live = self.message["pornit"]
        return live if live and now.timestamp() - live["t"] < 86400 else None

    def since(self, start: datetime) -> Period:
        """Suma de la o dată încoace, după ziua plecării, ca în aplicație."""
        out, lim = Period(start), start.timestamp()
        for a in self.acts:
            if a["z"] - a["s"] >= lim:
                out.meters += a["m"]
                out.seconds += a["s"]
                out.count += 1
        return out

    def streak(self, now: datetime) -> int:
        """Câte săptămâni la rând au o activitate; cea de acum nu rupe seria."""
        weeks = {
            monday(datetime.fromtimestamp(a["z"] - a["s"], now.tzinfo)).date()
            for a in self.acts
        }
        day = monday(now).date()
        if day not in weeks:
            day -= timedelta(days=7)
        count = 0
        while day in weeks:
            count += 1
            day -= timedelta(days=7)
        return count


def midnight(when: datetime) -> datetime:
    """Începutul zilei."""
    return when.replace(hour=0, minute=0, second=0, microsecond=0)


def monday(when: datetime) -> datetime:
    """Începutul săptămânii."""
    return midnight(when) - timedelta(days=when.weekday())
