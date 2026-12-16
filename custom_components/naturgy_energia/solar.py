"""Coste de la instalación solar y ayudas, para calcular la amortización."""

from __future__ import annotations

from datetime import date
from typing import Any

import voluptuous as vol

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CURRENCY_EURO, UnitOfTime
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.selector import (
    DateSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import DOMAIN

CONF_SOLAR = "solar"
CONF_COST = "solar_cost"
CONF_START = "solar_start"
CONF_SELF = "solar_self"
CONF_GRANT = "solar_grant"
CONF_GRANT_STATE = "solar_grant_state"
CONF_TAX = "solar_tax"
CONF_IBI = "solar_ibi"
CONF_IBI_PERCENT = "solar_ibi_percent"
CONF_IBI_YEARS = "solar_ibi_years"
CONF_IBI_FROM = "solar_ibi_from"

# Solo la ayuda ya cobrada reduce el coste.
GRANT_NONE, GRANT_ASKED, GRANT_PAID = GRANT_STATES = ("none", "asked", "paid")


def _number(unit: str | None, top: float, step: float = 0.01) -> NumberSelector:
    config = NumberSelectorConfig(min=0, max=top, step=step, mode=NumberSelectorMode.BOX)
    if unit:
        config["unit_of_measurement"] = unit
    return NumberSelector(config)


EURO = _number(CURRENCY_EURO, 1_000_000)


def solar_schema(saved: dict[str, Any]) -> vol.Schema:
    """Formulario, con lo ya guardado. Todos los campos se pueden dejar vacíos."""
    fields = {
        CONF_COST: EURO,
        CONF_START: DateSelector(),
        CONF_SELF: EntitySelector(
            EntitySelectorConfig(domain="sensor", device_class=SensorDeviceClass.ENERGY)
        ),
        CONF_GRANT_STATE: SelectSelector(
            SelectSelectorConfig(
                options=list(GRANT_STATES),
                mode=SelectSelectorMode.DROPDOWN,
                translation_key=CONF_GRANT_STATE,
            )
        ),
        CONF_GRANT: EURO,
        CONF_TAX: EURO,
        CONF_IBI: EURO,
        CONF_IBI_PERCENT: _number("%", 100),
        CONF_IBI_YEARS: _number(UnitOfTime.YEARS, 50, 1),
        CONF_IBI_FROM: _number(None, 2100, 1),
    }
    return vol.Schema(
        {
            vol.Optional(key, description={"suggested_value": saved.get(key)}): selector
            for key, selector in fields.items()
        }
    )


def solar_errors(user_input: dict[str, Any]) -> dict[str, str]:
    """Datos que no permiten calcular nada."""
    ibi = (CONF_IBI, CONF_IBI_PERCENT, CONF_IBI_YEARS, CONF_IBI_FROM)
    filled = [key for key in ibi if user_input.get(key)]
    if filled and len(filled) < len(ibi):
        return {"base": "ibi_incomplete"}
    if filled and user_input[CONF_IBI_FROM] < 2000:
        return {CONF_IBI_FROM: "ibi_year"}
    if user_input.get(CONF_GRANT) and user_input.get(
        CONF_GRANT_STATE, GRANT_NONE
    ) == GRANT_NONE:
        return {CONF_GRANT_STATE: "grant_state"}
    if user_input and not user_input.get(CONF_COST):
        # Un desplegable sin tocar no cuenta como dato.
        if set(user_input) - {CONF_GRANT_STATE}:
            return {CONF_COST: "cost_missing"}
    elif user_input and net_cost(user_input) < 0:
        return {"base": "aid_too_high"}
    return {}


def net_cost(solar: dict[str, Any]) -> float:
    """Lo que queda por amortizar al empezar: coste menos ayudas ya recibidas."""
    paid = solar.get(CONF_GRANT_STATE) == GRANT_PAID
    grant = solar.get(CONF_GRANT) or 0 if paid else 0
    return round((solar.get(CONF_COST) or 0) - grant - (solar.get(CONF_TAX) or 0), 2)


def _ibi_years(solar: dict[str, Any]) -> list[int]:
    start, count = solar.get(CONF_IBI_FROM), solar.get(CONF_IBI_YEARS)
    return list(range(int(start), int(start) + int(count))) if start and count else []


def solar_sensors(entry: ConfigEntry) -> list[SensorEntity]:
    """El sensor del coste, si se ha indicado."""
    solar = entry.options.get(CONF_SOLAR) or {}
    return [SolarCostSensor(entry, solar)] if solar.get(CONF_COST) else []


class SolarCostSensor(SensorEntity):
    """Coste sin las ayudas recibidas. Sus atributos son los datos de la tarjeta."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "solar_net_cost"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_native_unit_of_measurement = CURRENCY_EURO
    _attr_suggested_display_precision = 2

    def __init__(self, entry: ConfigEntry, solar: dict[str, Any]) -> None:
        """El valor solo cambia al guardar las opciones, que recargan la integración."""
        paid = solar.get(CONF_GRANT_STATE) == GRANT_PAID
        grant = solar.get(CONF_GRANT) or 0
        start = solar.get(CONF_START)
        yearly = (solar.get(CONF_IBI) or 0) * (solar.get(CONF_IBI_PERCENT) or 0) / 100
        self._attr_unique_id = f"{entry.entry_id}_solar_net_cost"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})
        self._attr_native_value = net_cost(solar)
        self._attr_extra_state_attributes = {
            "coste": solar[CONF_COST],
            "fecha_inicio": date.fromisoformat(start).isoformat() if start else None,
            "autoconsumo": solar.get(CONF_SELF),
            "ayuda_cobrada": grant if paid else 0,
            "ayuda_pendiente": 0 if paid else grant,
            "deduccion_renta": solar.get(CONF_TAX) or 0,
            "ibi_ahorro_anual": round(yearly, 2),
            "ibi_anios": _ibi_years(solar),
        }
