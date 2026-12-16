"""Naturgy Energía: facturas, consumo y monedero en Home Assistant."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .coordinator import NaturgyConfigEntry, NaturgyCoordinator, data_store
from .frontend import async_register_frontend

PLATFORMS = [Platform.BUTTON, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Publica la tarjeta y el acceso a los PDF."""
    await async_register_frontend(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: NaturgyConfigEntry) -> bool:
    """Prepara una cuenta de Naturgy."""
    coordinator = NaturgyCoordinator(hass, entry)
    await coordinator.async_load()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # No se usa async_config_entry_first_refresh: si fallara, Home Assistant
    # repetiría la entrada a los pocos segundos y Naturgy podría bloquear la cuenta.
    # La lectura completa tarda, así que va en segundo plano.
    if coordinator.is_fresh:
        await coordinator.async_refresh()
    else:
        entry.async_create_background_task(
            hass, coordinator.async_refresh(), f"{DOMAIN}_primera_lectura"
        )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: NaturgyConfigEntry) -> bool:
    """Descarga la cuenta."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: NaturgyConfigEntry) -> None:
    """Borra los datos guardados. Los PDF se conservan."""
    await data_store(hass, entry.entry_id).async_remove()
