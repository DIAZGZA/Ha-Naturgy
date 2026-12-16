"""Configuración desde la interfaz."""

from __future__ import annotations

from collections.abc import Mapping
import hashlib
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.httpx_client import create_async_httpx_client
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    NaturgyAuthError,
    NaturgyBlockedError,
    NaturgyClient,
    NaturgyError,
    NaturgyUnavailableError,
    normalize_user,
)
from .const import (
    CONF_FREQUENCY,
    CONF_HOMES,
    CONF_NAMES,
    DEFAULT_FREQUENCY,
    DOMAIN,
    FAMILIES,
    FREQUENCIES,
    MAX_NAMES,
)
from .energy import (
    CONF_ENERGY,
    async_energy_suggestions,
    energy_errors,
    energy_options,
    energy_schema,
)
from .secret import async_encrypt
from .solar import CONF_SOLAR, solar_errors, solar_schema

_LOGGER = logging.getLogger(__name__)

PASSWORD = TextSelector(
    TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password")
)
USER_SCHEMA = vol.Schema(
    {vol.Required(CONF_USERNAME): TextSelector(), vol.Required(CONF_PASSWORD): PASSWORD}
)
REAUTH_SCHEMA = vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD})


def _services(supply: dict[str, Any]) -> str:
    families = {p["family"] for p in supply["products"] if p["active"]}
    found = ", ".join(f for f in FAMILIES if f in families)
    return f" ({found})" if found else ""


def homes_list(supplies: list[dict[str, Any]]) -> dict[str, str]:
    """Qué dirección es cada número del formulario, para no cruzar los nombres."""
    lines = [
        f"{number}. {(s['street'] or s['city'] or s['name']).title()}{_services(s)}"
        for number, s in enumerate(supplies[:MAX_NAMES], 1)
    ]
    return {"homes_list": "\n".join(lines)}


def homes_schema(
    supplies: list[dict[str, Any]],
    chosen: list[str] | None = None,
    frequency: str = DEFAULT_FREQUENCY,
) -> vol.Schema:
    """Viviendas con sus servicios, sus nombres y cada cuánto se consultan."""
    options = [
        SelectOptionDict(value=s["id"], label=f"{s['name']}{_services(s)}") for s in supplies
    ]
    ids = [o["value"] for o in options]
    default = ids if chosen is None else [i for i in ids if i in chosen]
    selector = SelectSelector(
        SelectSelectorConfig(options=options, multiple=True, mode=SelectSelectorMode.LIST)
    )
    fields: dict[Any, Any] = {
        vol.Required(CONF_HOMES, default=default): selector,
        vol.Required(CONF_FREQUENCY, default=frequency): SelectSelector(
            SelectSelectorConfig(
                options=list(FREQUENCIES),
                mode=SelectSelectorMode.DROPDOWN,
                translation_key=CONF_FREQUENCY,
            )
        ),
    }
    for number, supply in enumerate(supplies[:MAX_NAMES], 1):
        key = vol.Optional(
            f"name_{number}", description={"suggested_value": supply["name"]}
        )
        fields[key] = TextSelector()
    return vol.Schema(fields)


def homes_options(
    supplies: list[dict[str, Any]], user_input: dict[str, Any]
) -> dict[str, Any]:
    """Opciones a partir del formulario."""
    names = {
        supply["id"]: name
        for number, supply in enumerate(supplies[:MAX_NAMES], 1)
        if (name := user_input.get(f"name_{number}", "").strip())
    }
    return {
        CONF_HOMES: user_input[CONF_HOMES],
        CONF_FREQUENCY: user_input[CONF_FREQUENCY],
        CONF_NAMES: names,
    }


class NaturgyConfigFlow(ConfigFlow, domain=DOMAIN):
    """Alta de una cuenta y renovación de la contraseña."""

    VERSION = 2

    def __init__(self) -> None:
        """Datos que pasan de una pantalla a la siguiente."""
        self._data: dict[str, str] = {}
        self._supplies: list[dict[str, Any]] = []
        self._options: dict[str, Any] = {}

    async def _check(self, username: str, password: str) -> dict[str, str]:
        """Prueba la entrada una sola vez y lee las viviendas."""
        client = NaturgyClient(create_async_httpx_client(self.hass))
        try:
            await client.login(username, password)
            self._supplies = await client.supplies()
        except NaturgyError as err:
            _LOGGER.warning("No se pudo entrar en Naturgy: %s", err)
            if isinstance(err, NaturgyAuthError):
                return {"base": "invalid_auth"}
            if isinstance(err, NaturgyBlockedError):
                return {"base": "blocked"}
            if isinstance(err, NaturgyUnavailableError):
                return {"base": "cannot_connect"}
            return {"base": "api_changed"}
        finally:
            await client.logout()
        return {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pide el DNI y la contraseña."""
        errors: dict[str, str] = {}
        if user_input is not None:
            username = normalize_user(user_input[CONF_USERNAME])
            # Un resumen, para no dejar el DNI como identificador.
            await self.async_set_unique_id(
                hashlib.sha256(username.encode()).hexdigest()[:16]
            )
            self._abort_if_unique_id_configured()
            errors = await self._check(username, user_input[CONF_PASSWORD])
            if not errors:
                self._data = {
                    CONF_USERNAME: username,
                    CONF_PASSWORD: await async_encrypt(
                        self.hass, user_input[CONF_PASSWORD]
                    ),
                }
                return await self.async_step_homes()
        suggested = {CONF_USERNAME: user_input[CONF_USERNAME]} if user_input else None
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, suggested),
            errors=errors,
        )

    async def async_step_homes(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Qué viviendas guardan sus facturas en este servidor."""
        if user_input is not None:
            self._options = homes_options(self._supplies, user_input)
            return await self.async_step_solar()
        return self.async_show_form(
            step_id="homes",
            data_schema=homes_schema(self._supplies),
            description_placeholders=homes_list(self._supplies),
        )

    async def async_step_solar(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Coste y ayudas de las placas. Se puede dejar vacío."""
        errors = solar_errors(user_input or {})
        if user_input is not None and not errors:
            return self.async_create_entry(
                title="Naturgy",
                data=self._data,
                options={**self._options, CONF_SOLAR: user_input},
            )
        return self.async_show_form(
            step_id="solar", data_schema=solar_schema(user_input or {}), errors=errors
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Naturgy ha rechazado la contraseña guardada."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pide la contraseña nueva."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            password = user_input[CONF_PASSWORD]
            errors = await self._check(entry.data[CONF_USERNAME], password)
            if not errors:
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={
                        CONF_PASSWORD: await async_encrypt(self.hass, password)
                    },
                )
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=REAUTH_SCHEMA, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> NaturgyOptionsFlow:
        """Opciones de la cuenta."""
        return NaturgyOptionsFlow()


class NaturgyOptionsFlow(OptionsFlowWithReload):
    """Cambiar las viviendas que se guardan o los datos de las placas."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Qué se quiere cambiar."""
        return self.async_show_menu(step_id="init", menu_options=["homes", "energy", "solar"])

    async def async_step_energy(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Sensores de las placas, la red, la batería y el coche."""
        options = self.config_entry.options
        errors: dict[str, str] = {}
        if user_input is None:
            saved = options.get(CONF_ENERGY) or await async_energy_suggestions(self.hass)
        else:
            saved = energy_options(user_input)
            errors = energy_errors(self.hass, saved)
            if not errors:
                return self.async_create_entry(data={**options, CONF_ENERGY: saved})
        return self.async_show_form(
            step_id="energy", data_schema=energy_schema(saved), errors=errors
        )

    async def async_step_solar(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Coste y ayudas de las placas."""
        options = self.config_entry.options
        errors = solar_errors(user_input or {})
        if user_input is not None and not errors:
            return self.async_create_entry(data={**options, CONF_SOLAR: user_input})
        saved = options.get(CONF_SOLAR, {}) if user_input is None else user_input
        return self.async_show_form(
            step_id="solar", data_schema=solar_schema(saved), errors=errors
        )

    async def async_step_homes(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Viviendas, nombres y frecuencia."""
        coordinator = getattr(self.config_entry, "runtime_data", None)
        if not coordinator or not coordinator.data:
            return self.async_abort(reason="no_data")
        supplies = coordinator.data["viviendas"]
        if user_input is not None:
            return self.async_create_entry(
                data={**self.config_entry.options, **homes_options(supplies, user_input)}
            )
        return self.async_show_form(
            step_id="homes",
            description_placeholders=homes_list(supplies),
            data_schema=homes_schema(
                supplies,
                self.config_entry.options.get(CONF_HOMES),
                self.config_entry.options.get(CONF_FREQUENCY, DEFAULT_FREQUENCY),
            ),
        )
