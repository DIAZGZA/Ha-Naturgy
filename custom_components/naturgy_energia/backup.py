"""Copias de seguridad: base de datos en reposo y avisos si no protegen los datos."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
import logging

from homeassistant.components.backup import async_get_manager
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

_LOCK: HassKey[asyncio.Lock] = HassKey(f"{DOMAIN}_copia")
# Si el bloqueo lo tiene una copia de seguridad, y no una escritura.
_COPYING: HassKey[bool] = HassKey(f"{DOMAIN}_copiando")
# Si Home Assistant no avisara del final de una copia, no se espera más que esto.
MAX_WAIT = 3600
# Copias que se quedan en el propio servidor.
LOCAL_AGENTS = {"backup.local", "hassio.local"}
ISSUES = ("backup_off", "backup_not_encrypted", "backup_only_local")


def _lock(hass: HomeAssistant) -> asyncio.Lock:
    return hass.data.setdefault(_LOCK, asyncio.Lock())


@asynccontextmanager
async def async_writing(hass: HomeAssistant) -> AsyncIterator[None]:
    """Escribe en la base de datos solo cuando no se está copiando."""
    lock = _lock(hass)
    try:
        async with asyncio.timeout(MAX_WAIT):
            await lock.acquire()
    except TimeoutError:
        _LOGGER.warning("La copia de seguridad tarda demasiado; se guarda sin esperar")
        yield
        return
    try:
        yield
    finally:
        lock.release()


async def async_pre_backup(hass: HomeAssistant) -> None:
    """Espera a que termine la escritura en curso y retiene las siguientes."""
    lock = _lock(hass)
    try:
        async with asyncio.timeout(30):
            await lock.acquire()
        hass.data[_COPYING] = True
    except TimeoutError:
        # SQLite se recupera sola: es mejor tener la copia que cancelarla.
        _LOGGER.warning("La copia de seguridad empieza con la base de datos en uso")


async def async_post_backup(hass: HomeAssistant) -> None:
    """Permite escribir de nuevo."""
    if hass.data.pop(_COPYING, False):
        _lock(hass).release()
    async_check_backups(hass)


def _problem(hass: HomeAssistant) -> str | None:
    """Lo más importante que le falta a la copia automática."""
    try:
        config = async_get_manager(hass).config.data
    except HomeAssistantError:
        return None  # Instalación sin la integración de copias de seguridad.
    agents = config.create_backup.agent_ids
    if config.schedule.recurrence == "never" or not agents:
        return "backup_off"
    outside = [agent for agent in agents if agent not in LOCAL_AGENTS]
    if not config.create_backup.password or any(
        agent in config.agents and not config.agents[agent].protected for agent in outside
    ):
        return "backup_not_encrypted"
    return None if outside else "backup_only_local"


@callback
def async_check_backups(hass: HomeAssistant, _now: datetime | None = None) -> None:
    """Avisa en Reparaciones de lo que falta, o retira el aviso si ya está bien."""
    found = _problem(hass)
    for issue in ISSUES:
        if issue != found:
            ir.async_delete_issue(hass, DOMAIN, issue)
    if found:
        ir.async_create_issue(
            hass,
            DOMAIN,
            found,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=found,
            learn_more_url="homeassistant://config/backup",
        )


@callback
def async_clear_issues(hass: HomeAssistant) -> None:
    """Retira los avisos al quitar la integración."""
    for issue in ISSUES:
        ir.async_delete_issue(hass, DOMAIN, issue)
