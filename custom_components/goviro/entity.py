"""Baza comună a entităților."""

from __future__ import annotations

from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from . import Hub


class GoviroEntity(Entity):
    """O entitate a unui telefon."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, hub: Hub, key: str) -> None:
        """Leagă entitatea de telefon."""
        self.hub = hub
        self._attr_translation_key = key
        self._attr_unique_id = f"{hub.entry.entry_id}_{key}"
        self._attr_device_info = hub.device

    async def async_added_to_hass(self) -> None:
        """Ascultă datele noi."""
        self.async_on_remove(
            async_dispatcher_connect(self.hass, self.hub.signal, self._changed)
        )

    @callback
    def _changed(self) -> None:
        self.async_write_ha_state()
