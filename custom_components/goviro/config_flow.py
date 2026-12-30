"""Legarea telefonului: un cod QR sau un text de copiat, fără token."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from urllib.parse import urlencode

from aiohttp import web
import voluptuous as vol

from homeassistant.components import webhook
from homeassistant.config_entries import SOURCE_REAUTH, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, CONF_WEBHOOK_ID
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import http
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.network import NoURLAvailableError, get_url
from homeassistant.helpers.selector import (
    QrCodeSelector,
    QrCodeSelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from . import PENDING, read_message
from .const import CONF_DEVICE, CONF_NAME, CONF_REFRESH, CONF_UID, DOMAIN, VERSION
from .cont import Account, LoginError, ReachError, sign_in


def addresses(hass: HomeAssistant) -> list[str]:
    """Adresele la care telefonul poate găsi acest Home Assistant."""
    out: list[str] = []
    for options in (
        {"allow_internal": False, "prefer_external": True},
        None,
        {"allow_external": False, "allow_cloud": False},
    ):
        if options is None:  # adresa din care e deschisă pagina acum
            request = http.current_request.get()
            url = str(request.url.origin()) if request is not None else ""
        else:
            try:
                url = get_url(hass, **options)
            except NoURLAvailableError:
                url = ""
        url = url.rstrip("/")
        if url and url not in out and "//localhost" not in url and "//127." not in url:
            out.append(url)
    return out


class GoviroFlow(ConfigFlow, domain=DOMAIN):
    """Ține deschisă o adresă până când telefonul răspunde."""

    VERSION = 1

    def __init__(self) -> None:
        """Pornește fără telefon."""
        self._hook: str | None = None
        self._first: dict[str, Any] | None = None
        self._code = ""

    async def _handle(
        self, hass: HomeAssistant, webhook_id: str, request: web.Request
    ) -> web.Response:
        if (message := await read_message(request)) is None:
            return web.json_response({"goviro": 0}, status=400)
        self._first = message
        return web.json_response({"goviro": 1, "v": VERSION})

    @callback
    def _close(self) -> None:
        if self._hook:
            webhook.async_unregister(self.hass, self._hook)
            self._hook = None

    @callback
    def async_remove(self) -> None:
        """Fereastra a fost închisă."""
        self._close()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Întreabă cum se leagă."""
        return self.async_show_menu(step_id="user", menu_options=["account", "phone"])

    async def async_step_account(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Intră cu emailul și parola din Goviro."""
        errors: dict[str, str] = {}
        if user_input is not None:
            session = async_get_clientsession(self.hass)
            try:
                who = await sign_in(
                    session, user_input[CONF_EMAIL].strip(), user_input[CONF_PASSWORD]
                )
            except LoginError:
                errors["base"] = "invalid_auth"
            except ReachError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(who["uid"])
                keys = {CONF_UID: who["uid"], CONF_REFRESH: who["refresh"]}
                if self.source == SOURCE_REAUTH:
                    self._abort_if_unique_id_mismatch(reason="wrong_account")
                    return self.async_update_reload_and_abort(
                        self._get_reauth_entry(), data_updates=keys
                    )
                self._abort_if_unique_id_configured(updates=keys, error="relinked")
                name = await Account(session, who["uid"], who["refresh"]).name()
                return self.async_create_entry(
                    title=f"Goviro {name}".strip(),
                    data={CONF_DEVICE: who["uid"], CONF_NAME: name, **keys},
                )
        return self.async_show_form(
            step_id="account",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_EMAIL, default=(user_input or {}).get(CONF_EMAIL, "")
                    ): TextSelector(
                        TextSelectorConfig(
                            type=TextSelectorType.EMAIL, autocomplete="username"
                        )
                    ),
                    vol.Required(CONF_PASSWORD): TextSelector(
                        TextSelectorConfig(
                            type=TextSelectorType.PASSWORD,
                            autocomplete="current-password",
                        )
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Parola s-a schimbat."""
        return await self.async_step_account()

    async def async_step_phone(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Arată codul și așteaptă telefonul."""
        if self._hook is None:
            urls = addresses(self.hass)
            if not urls:
                return self.async_abort(reason="no_url")
            self._hook = webhook.async_generate_id()
            webhook.async_register(
                self.hass, DOMAIN, "Goviro", self._hook, self._handle,
                allowed_methods=["POST"],
            )
            self._code = "goviro://ha?" + urlencode(
                [("h", self._hook), *(("u", url) for url in urls)]
            )

        errors: dict[str, str] = {}
        if user_input is not None:
            if self._first is not None:
                return await self._finish(self._first)
            errors["base"] = "not_linked"
        return self.async_show_form(
            step_id="phone",
            data_schema=vol.Schema(
                {
                    vol.Optional("qr"): QrCodeSelector(
                        QrCodeSelectorConfig(data=self._code, scale=5)
                    ),
                    vol.Optional("code", default=self._code): TextSelector(),
                }
            ),
            errors=errors,
        )

    async def _finish(self, first: dict[str, Any]) -> ConfigFlowResult:
        hook = self._hook
        await self.async_set_unique_id(first["dev"], raise_on_progress=False)
        self._close()
        self.hass.data.setdefault(PENDING, {})[first["dev"]] = first
        self._abort_if_unique_id_configured(
            updates={CONF_WEBHOOK_ID: hook, CONF_NAME: first["nume"]},
            error="relinked",
        )
        return self.async_create_entry(
            title=f"Goviro {first['nume']}".strip(),
            data={
                CONF_WEBHOOK_ID: hook,
                CONF_DEVICE: first["dev"],
                CONF_NAME: first["nume"],
            },
        )
