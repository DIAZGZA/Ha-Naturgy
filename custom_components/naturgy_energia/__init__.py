"""Naturgy Energía: facturas, consumo y monedero en Home Assistant."""

from __future__ import annotations

from datetime import timedelta
from functools import partial

from homeassistant.const import CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.typing import ConfigType

from .backup import async_check_backups, async_clear_issues
from .const import DOMAIN
from .coordinator import NaturgyConfigEntry, NaturgyCoordinator, data_store
from .energy import EnergyReader
from .frontend import async_register_frontend
from .secret import async_encrypt, key_store

PLATFORMS = [Platform.BUTTON, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Publica la tarjeta y el acceso a los PDF."""
    await async_register_frontend(hass)
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: NaturgyConfigEntry) -> bool:
    """Cifra la contraseña de las cuentas dadas de alta antes de la versión 0.3."""
    if entry.version == 1:
        password = await async_encrypt(hass, entry.data[CONF_PASSWORD])
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_PASSWORD: password}, version=2
        )
    return entry.version == 2


async def async_setup_entry(hass: HomeAssistant, entry: NaturgyConfigEntry) -> bool:
    """Prepara una cuenta de Naturgy."""
    coordinator = NaturgyCoordinator(hass, entry)
    await coordinator.async_load()
    coordinator.energy = EnergyReader(hass, entry, coordinator)
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    coordinator.energy.async_start(entry)
    entry.async_on_unload(async_at_started(hass, async_check_backups))
    entry.async_on_unload(
        async_track_time_interval(
            hass, partial(async_check_backups, hass), timedelta(days=1)
        )
    )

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
    """Borra la cuenta. Los PDF y la base de datos se conservan."""
    await data_store(hass, entry.entry_id).async_remove()
    if not hass.config_entries.async_entries(DOMAIN):
        await key_store(hass).async_remove()
        async_clear_issues(hass)
