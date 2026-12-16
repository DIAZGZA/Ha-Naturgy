"""Botón para consultar Naturgy ahora."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import NaturgyConfigEntry, NaturgyCoordinator

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NaturgyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Crea el botón."""
    async_add_entities([NaturgyRefreshButton(entry.runtime_data)])


class NaturgyRefreshButton(ButtonEntity):
    """Siempre disponible, también cuando la última lectura falló."""

    _attr_has_entity_name = True
    _attr_translation_key = "refresh"

    def __init__(self, coordinator: NaturgyCoordinator) -> None:
        """Asocia el botón al dispositivo de la cuenta."""
        self._coordinator = coordinator
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_refresh"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry_id)})

    async def async_press(self) -> None:
        """Consulta ahora."""
        await self._coordinator.async_force_refresh()
