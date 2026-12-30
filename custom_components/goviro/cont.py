"""Citirea activităților din contul Goviro (Firebase), doar cu drept de citire a propriilor ture."""

from __future__ import annotations

import asyncio
import base64
from datetime import timedelta
import json
from typing import Any
from urllib.parse import quote
import zlib

from aiohttp import ClientError, ClientSession, ClientTimeout
import voluptuous as vol

from homeassistant.util import dt as dt_util

from .date import ACTIVITY

# Cheia web a proiectului nu e o parolă: accesul e păzit de regulile Firestore.
KEY = "AIzaSyAE1N3pwpAnliKVA8qH_LkZQrRYltGdV8Y"
PROJECT = "pe-pista"
AUTH_URL = "https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword"
TOKEN_URL = "https://securetoken.googleapis.com/v1/token"
DB_URL = "https://firestore.googleapis.com"

POLL = timedelta(minutes=5)
FULL = timedelta(hours=24)  # o dată pe zi se citește tot, ca să se vadă și ștergerile
PAGE = 300
MAX_COPY = 60_000_000  # octeți, după despachetare
FIELDS = ("k", "n", "s", "z", "m", "hr", "ti", "up", "t")
SPORT_NAMES = {"Alergare": 1, "Mers pe jos": 2, "Drumeție": 3}
TITLES = {0: "Tură", 1: "Alergare", 2: "Plimbare", 3: "Drumeție"}
HOME = {"casa": "Bicicletă de casă", "elip": "Eliptică", "forta": "Exerciții"}


class LoginError(Exception):
    """Emailul sau parola nu mai sunt bune."""


class ReachError(Exception):
    """Serverul nu răspunde acum."""

    status = 0


async def _json(session: ClientSession, method: str, url: str, **kw: Any) -> Any:
    try:
        async with session.request(
            method, url, timeout=ClientTimeout(total=30), **kw
        ) as res:
            body = await res.json(content_type=None)
            status = res.status
    except (ClientError, asyncio.TimeoutError, ValueError) as err:
        raise ReachError(type(err).__name__) from err
    if status < 300:
        return body
    error = body.get("error") if isinstance(body, dict) else None
    code = str(error.get("message", "")) if isinstance(error, dict) else ""
    if code.split(" ")[0] in {
        "INVALID_LOGIN_CREDENTIALS", "INVALID_PASSWORD", "EMAIL_NOT_FOUND",
        "INVALID_EMAIL", "USER_DISABLED", "USER_NOT_FOUND", "TOKEN_EXPIRED",
        "INVALID_REFRESH_TOKEN", "MISSING_PASSWORD",
    }:
        raise LoginError(code)
    failure = ReachError(f"{status} {code}")
    failure.status = status
    raise failure


async def sign_in(session: ClientSession, email: str, password: str) -> dict[str, str]:
    """Schimbă emailul și parola pe un cod de reînnoire; parola nu se păstrează."""
    body = await _json(
        session, "POST", AUTH_URL, params={"key": KEY},
        json={"email": email, "password": password, "returnSecureToken": True},
    )
    return {"uid": body["localId"], "refresh": body["refreshToken"]}


def _value(raw: dict[str, Any]) -> Any:
    if "stringValue" in raw:
        return raw["stringValue"]
    if "timestampValue" in raw:
        return raw["timestampValue"]
    return float(raw.get("doubleValue", raw.get("integerValue", 0)))


def _title(sport: int, end: float, seconds: float) -> str:
    """Titlul pe care îl dă și aplicația unei ture fără nume."""
    when = dt_util.as_local(dt_util.utc_from_timestamp(end - seconds)).hour
    for limit, name in (
        (5, "noapte"), (11, "dimineață"), (14, "prânz"), (18, "după-amiază"), (22, "seară"),
    ):
        if when < limit:
            return f"{TITLES[sport]} de {name}"
    return f"{TITLES[sport]} de noapte"


def _check(raw: dict[str, Any]) -> dict[str, Any] | None:
    try:
        return ACTIVITY(raw)
    except vol.Invalid:
        return None


def _activity(d: dict[str, Any]) -> dict[str, Any] | None:
    """O tură de pe server, în forma folosită și de telefon."""
    kind = d.get("k")
    if kind == "tura":
        sport: int | str = SPORT_NAMES.get(d.get("n"), 0)
        title = d.get("ti") or _title(sport, d.get("z", 0), d.get("s", 0))
    elif kind in HOME:
        sport, title = "c", d.get("ti") or HOME[kind]
    else:
        return None  # postare fără activitate
    out = {"z": d.get("z"), "s": d.get("s"), "m": d.get("m", 0), "sp": sport, "t": title}
    out.update({k: d[k] for k in ("hr", "up") if d.get(k)})
    return _check(out)


def _unpack(packed: str) -> dict[int, dict[str, Any]]:
    """Activitățile din copia privată a telefonului, după ora sfârșitului."""
    gz = zlib.decompressobj(wbits=31)
    data = json.loads(gz.decompress(base64.b64decode(packed), MAX_COPY))
    names: dict[int, tuple[str, float]] = {}
    for track in data.get("trasee") or []:
        st = track.get("st") or {}
        if not track.get("uid") and "t0" in st and "el" in st:
            up = (st.get("x") or {}).get("up") or st.get("up") or 0
            names[round(st["t0"] + st["el"])] = (str(track.get("n") or ""), up)
    out: dict[int, dict[str, Any] | None] = {}
    for ride in data.get("ture") or []:
        end, meters, seconds, pulse, _, sport = (*ride, 0, 0, 0, 0, 0)[:6]
        sport = sport if sport in TITLES else 0
        name, up = names.get(round(end), ("", 0))
        raw = {"z": round(end), "s": seconds, "m": meters, "sp": sport}
        raw["t"] = name or _title(sport, end, seconds)
        raw.update({k: v for k, v in (("hr", pulse), ("up", up)) if v})
        out[round(end)] = _check(raw)
    for home in data.get("acasa") or []:
        raw = {"z": round(home["t"]), "s": home["s"], "m": home.get("m", 0), "sp": "c"}
        raw["t"] = home.get("n") or HOME.get(home.get("k"), "Acasă")
        if home.get("hr"):
            raw["hr"] = home["hr"]
        out[raw["z"]] = _check(raw)
    return {k: v for k, v in out.items() if v}


class Account:
    """Contul unui om."""

    def __init__(self, session: ClientSession, uid: str, refresh: str) -> None:
        """Pornește fără cod de intrare; se ia la prima citire."""
        self._session = session
        self._uid = uid
        self._refresh = refresh
        self._token = ""
        self._until = 0.0

    async def _headers(self) -> dict[str, str]:
        now = dt_util.utcnow().timestamp()
        if now > self._until - 60:
            body = await _json(
                self._session, "POST", TOKEN_URL, params={"key": KEY},
                data={"grant_type": "refresh_token", "refresh_token": self._refresh},
            )
            self._token = body["id_token"]
            self._until = now + float(body["expires_in"])
        return {"Authorization": f"Bearer {self._token}"}

    @property
    def _root(self) -> str:
        return (
            f"{DB_URL}/v1/projects/{PROJECT}/databases/(default)/documents"
            f"/useri/{quote(self._uid, safe='')}"
        )

    async def name(self) -> str:
        """Numele din profil."""
        try:
            body = await _json(
                self._session, "GET", self._root, headers=await self._headers(),
                params={"mask.fieldPaths": "n"},
            )
        except ReachError:
            return ""  # profilul poate lipsi
        return str(_value(body.get("fields", {}).get("n", {"stringValue": ""})))[:40]

    async def rides(self, after: str | None) -> tuple[dict[str, Any], str | None]:
        """Turele venite pe server după `after`; fără el, toate. Întoarce și ora ultimei."""
        out: dict[str, Any] = {}
        while True:
            query: dict[str, Any] = {
                "from": [{"collectionId": "ture"}],
                "select": {"fields": [{"fieldPath": f} for f in FIELDS]},
                "orderBy": [{"field": {"fieldPath": "t"}, "direction": "ASCENDING"}],
                "limit": PAGE,
            }
            if after:
                query["where"] = {
                    "fieldFilter": {
                        "field": {"fieldPath": "t"},
                        "op": "GREATER_THAN",
                        "value": {"timestampValue": after},
                    }
                }
            rows = await _json(
                self._session, "POST", f"{self._root}:runQuery",
                headers=await self._headers(), json={"structuredQuery": query},
            )
            docs = [r["document"] for r in rows if "document" in r]
            for doc in docs:
                fields = {k: _value(v) for k, v in doc.get("fields", {}).items()}
                after = fields.get("t", after)
                if act := _activity(fields):
                    out[doc["name"].rsplit("/", 1)[1]] = act
            if len(docs) < PAGE:
                return out, after

    async def _doc(self, path: str) -> dict[str, Any]:
        body = await _json(
            self._session, "GET", f"{self._root}/{path}", headers=await self._headers()
        )
        return {k: _value(v) for k, v in body.get("fields", {}).items()}

    async def copy(
        self, seen: str | None
    ) -> tuple[dict[int, dict[str, Any]] | None, str | None]:
        """Copia privată a telefonului, dacă s-a schimbat de la `seen`; altfel None."""
        try:
            index = await self._doc("copie/i")
        except ReachError as err:
            if err.status in (403, 404):
                return None, seen  # contul nu are (încă) o copie
            raise
        version = str(index.get("v"))
        if version == seen:
            return None, seen
        parts = [
            await self._doc(f"copie/{index['s']}{i}")
            for i in range(min(int(index["n"]), 200))
        ]
        if any(str(p.get("v")) != version for p in parts):
            return None, seen  # telefonul tocmai scrie alta; data viitoare
        try:
            packed = "".join(p["d"] for p in parts)
            rides = await asyncio.get_running_loop().run_in_executor(
                None, _unpack, packed
            )
        except (ValueError, TypeError, KeyError, AttributeError, zlib.error) as err:
            raise ReachError(f"copie: {type(err).__name__}") from err
        return rides, version
