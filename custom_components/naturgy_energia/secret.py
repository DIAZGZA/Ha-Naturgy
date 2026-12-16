"""Cifrado de la contraseña guardada.

La clave está en otro archivo del mismo servidor, porque la integración la necesita
para entrar sola. Evita que la contraseña quede a la vista en la configuración, pero
no protege frente a quien tenga acceso a todo el servidor.
"""

from __future__ import annotations

import asyncio

from cryptography.fernet import Fernet, InvalidToken

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN

_LOCK: HassKey[asyncio.Lock] = HassKey(f"{DOMAIN}_clave")


def key_store(hass: HomeAssistant) -> Store[dict[str, str]]:
    """Archivo privado con la clave."""
    return Store(hass, 1, f"{DOMAIN}_clave", private=True)


async def async_encrypt(hass: HomeAssistant, text: str) -> str:
    """Cifra un texto. Crea la clave la primera vez."""
    async with hass.data.setdefault(_LOCK, asyncio.Lock()):
        store = key_store(hass)
        if not (saved := await store.async_load()):
            saved = {"clave": Fernet.generate_key().decode()}
            await store.async_save(saved)
    return Fernet(saved["clave"]).encrypt(text.encode()).decode()


async def async_decrypt(hass: HomeAssistant, token: str) -> str | None:
    """Descifra un texto, o None si la clave falta o es otra."""
    saved = await key_store(hass).async_load()
    try:
        return Fernet(saved["clave"]).decrypt(token.encode()).decode() if saved else None
    except (InvalidToken, ValueError):
        return None
