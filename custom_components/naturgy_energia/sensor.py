"""Sensores de las viviendas y del monedero."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from urllib.parse import quote

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import CURRENCY_EURO, EntityCategory, UnitOfEnergy
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN, FAMILIES
from .coordinator import NaturgyConfigEntry, NaturgyCoordinator
from .energy import async_setup_energy
from .solar import solar_sensors
from .stats import (
    contract_info,
    detail_total,
    family_invoices,
    is_cancellation,
    movement_supply,
    wallet_total,
    year_total,
)

PARALLEL_UPDATES = 0
# Filas que recibe la tarjeta. El histórico completo está en la base de datos.
MAX_ITEMS = 240
DETAIL_FIELDS = (
    "consumo_kwh",
    "precio_kwh",
    "excedentes_kwh",
    "valoracion",
    "compensacion",
    "carga_bateria",
    "uso_bateria",
    "servicios_iva",
    "precio_final",
    "ahorro_excedentes",
)


@dataclass(frozen=True, kw_only=True)
class NaturgySensorDescription(SensorEntityDescription):
    """Cómo obtener el valor. Recibe los datos, la vivienda y el servicio."""

    value: Callable[[dict[str, Any], str, str], Any]
    attributes: Callable[[dict[str, Any], str, str], dict[str, Any]] | None = None


def _year() -> int:
    return dt_util.now().year


def _last_invoice(data: dict[str, Any], supply: str, family: str) -> dict[str, Any]:
    return next(iter(family_invoices(data, supply, family) or []), {})


def _invoice_row(data: dict[str, Any], invoice: dict[str, Any]) -> dict[str, Any]:
    detail = data["detalle"].get(invoice["id"], {})
    return {
        "fecha": invoice["date"],
        "desde": invoice["start"] or detail.get("desde"),
        "hasta": invoice["end"] or detail.get("hasta"),
        "importe": invoice["amount"],
        **{k: detail.get(k) for k in DETAIL_FIELDS},
        "pdf": f"/api/{DOMAIN}/pdf/{data['cuenta']}/{quote(invoice['id'], safe='')}"
        if invoice["id"] in data["archivos"]
        else None,
    }


def _invoice_attributes(data: dict[str, Any], supply: str, family: str) -> dict[str, Any]:
    last = _last_invoice(data, supply, family)
    rows = [
        _invoice_row(data, f)
        for f in (family_invoices(data, supply, family) or [])[:MAX_ITEMS]
    ]
    first = rows[0] if rows else {}
    return {
        "fecha": last.get("date"),
        "desde": first.get("desde"),
        "hasta": first.get("hasta"),
        "pendiente": last.get("pending"),
        "facturas": rows,
    }


def _series(data: dict[str, Any], supply: str, family: str) -> list[dict[str, Any]]:
    return data["consumo"].get(f"{supply}_{family}") or []


def _consumption_attributes(
    data: dict[str, Any], supply: str, family: str
) -> dict[str, Any]:
    series = _series(data, supply, family)
    return {"mes": series[-1]["date"][:7] if series else None, "meses": series}


def _contract_end(data: dict[str, Any], supply: str, family: str) -> date | None:
    end = contract_info(data, supply, family)["end"]
    return date.fromisoformat(end) if end else None


def _contract_attributes(
    data: dict[str, Any], supply: str, family: str
) -> dict[str, Any]:
    # "servicio" y "vivienda" los usa la automatización de aviso.
    return {
        "cups": contract_info(data, supply, family)["cups"],
        "servicio": family.capitalize(),
        "vivienda": next((s["name"] for s in data["viviendas"] if s["id"] == supply), None),
    }


def _movement_attributes(
    data: dict[str, Any], supply: str = "", family: str = ""
) -> dict[str, Any]:
    names = {s["id"]: s["name"] for s in data["viviendas"]}
    movements = data["movimientos"] or []
    return {
        "descuento_automatico": (data["monedero"] or {}).get("automatic"),
        "sin_clasificar": sum(m["kind"] is None for m in movements),
        "movimientos": [
            {
                "fecha": m["date"],
                "tipo": "anulacion" if is_cancellation(m) else m["kind"],
                "concepto": m["concept"],
                "importe": m["amount"],
                "vivienda": names.get(movement_supply(data, m)),
            }
            for m in sorted(movements, key=lambda m: m["date"] or "", reverse=True)[
                :MAX_ITEMS
            ]
        ],
    }


EURO = {
    "device_class": SensorDeviceClass.MONETARY,
    "native_unit_of_measurement": CURRENCY_EURO,
    "suggested_display_precision": 2,
}

ENERGY = {
    "device_class": SensorDeviceClass.ENERGY,
    "native_unit_of_measurement": UnitOfEnergy.KILO_WATT_HOUR,
    "suggested_display_precision": 0,
}

FAMILY_SENSORS = (
    NaturgySensorDescription(
        key="last_invoice",
        value=lambda d, s, f: _last_invoice(d, s, f).get("amount"),
        attributes=_invoice_attributes,
        **EURO,
    ),
    NaturgySensorDescription(
        key="year_invoiced",
        value=lambda d, s, f: year_total(family_invoices(d, s, f), _year()),
        **EURO,
    ),
    NaturgySensorDescription(
        key="last_consumption",
        value=lambda d, s, f: next((m["total"] for m in _series(d, s, f)[-1:]), None),
        attributes=_consumption_attributes,
        **ENERGY,
    ),
    NaturgySensorDescription(
        key="contract_end",
        device_class=SensorDeviceClass.DATE,
        value=_contract_end,
        attributes=_contract_attributes,
    ),
)

HOME_SENSORS = (
    NaturgySensorDescription(
        key="wallet_used_year",
        value=lambda d, s, f: wallet_total(d, "descuento", s, _year()),
        **EURO,
    ),
    NaturgySensorDescription(
        key="wallet_used_total",
        value=lambda d, s, f: wallet_total(d, "descuento", s),
        **EURO,
    ),
)

# Salen del PDF y solo existen si alguna factura de la vivienda trae esa línea.
DETAIL_SENSORS = tuple(
    NaturgySensorDescription(
        key=f"{field}_year",
        value=lambda d, s, f, field=field: detail_total(d, s, field, _year()),
        attributes=lambda d, s, f, field=field: {
            "total_historico": detail_total(d, s, field)
        },
        **(ENERGY if field == "excedentes_kwh" else EURO),
    )
    for field in ("excedentes_kwh", "valoracion", "compensacion", "carga_bateria", "ahorro_excedentes", "servicios_iva")
)

ACCOUNT_SENSORS = (
    NaturgySensorDescription(
        key="wallet_balance",
        state_class=SensorStateClass.TOTAL,
        value=lambda d, s, f: (d["monedero"] or {}).get("balance"),
        attributes=_movement_attributes,
        **EURO,
    ),
    NaturgySensorDescription(
        key="wallet_added_total",
        value=lambda d, s, f: wallet_total(d, "abono"),
        **EURO,
    ),
    NaturgySensorDescription(
        key="wallet_discounted_total",
        value=lambda d, s, f: wallet_total(d, "descuento"),
        **EURO,
    ),
    NaturgySensorDescription(
        key="wallet_expired_total",
        value=lambda d, s, f: wallet_total(d, "caducado"),
        **EURO,
    ),
    NaturgySensorDescription(
        key="last_update",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda d, s, f: datetime.fromisoformat(d["updated"]),
        attributes=lambda d, s, f: {
            "problemas": d["problemas"],
            "facturas_por_descargar": d.get("pendientes", 0),
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NaturgyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Crea los sensores de la cuenta y los de cada vivienda cuando aparece."""
    coordinator = entry.runtime_data
    async_add_entities(
        [*(NaturgySensor(coordinator, d) for d in ACCOUNT_SENSORS), *solar_sensors(entry)]
    )
    known: set[tuple[str, str]] = set()

    @callback
    def add_homes() -> None:
        data = coordinator.data
        if not data:
            return
        new: list[NaturgySensor] = []
        for supply in data["viviendas"]:
            families = {p["family"] for p in supply["products"] if p["active"]}
            families |= {
                f["family"] for f in data["facturas"] or [] if f["supply"] == supply["id"]
            }
            found = [f for f in FAMILIES if f in families]
            for family in ["", *found] if found else []:
                if (supply["id"], family) in known:
                    continue
                known.add((supply["id"], family))
                new += [
                    NaturgySensor(coordinator, d, supply, family)
                    for d in (FAMILY_SENSORS if family else HOME_SENSORS)
                ]
            for description in DETAIL_SENSORS:
                field = description.key.removesuffix("_year")
                if (supply["id"], field) in known or not detail_total(
                    data, supply["id"], field
                ):
                    continue
                known.add((supply["id"], field))
                new.append(NaturgySensor(coordinator, description, supply))
        if new:
            async_add_entities(new)

    async_setup_energy(entry, async_add_entities)
    add_homes()
    entry.async_on_unload(coordinator.async_add_listener(add_homes))


class NaturgySensor(CoordinatorEntity[NaturgyCoordinator], SensorEntity):
    """Un dato de la cuenta, de una vivienda o de un servicio."""

    _attr_has_entity_name = True
    _unrecorded_attributes = frozenset({"facturas", "meses", "movimientos"})
    entity_description: NaturgySensorDescription

    def __init__(
        self,
        coordinator: NaturgyCoordinator,
        description: NaturgySensorDescription,
        supply: dict[str, Any] | None = None,
        family: str = "",
    ) -> None:
        """Asocia el sensor a su dispositivo."""
        super().__init__(coordinator)
        self.entity_description = description
        self._supply = supply["id"] if supply else ""
        self._family = family
        entry_id = coordinator.config_entry.entry_id
        self._attr_translation_key = "_".join(p for p in (description.key, family) if p)
        self._attr_unique_id = "_".join(
            p for p in (entry_id, self._supply, family, description.key) if p
        )
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_{self._supply}" if supply else entry_id)},
            name=f"Naturgy {supply['name']}" if supply else "Naturgy",
            manufacturer="Naturgy",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> Any:
        """Valor actual."""
        if not (data := self.coordinator.data):
            return None
        return self.entity_description.value(data, self._supply, self._family)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Listas para las tablas y gráficas."""
        data, attributes = self.coordinator.data, self.entity_description.attributes
        if not data or not attributes:
            return None
        return attributes(data, self._supply, self._family)
