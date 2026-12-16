"""Energía en directo: placas, red, batería, coche y batería virtual.

Los datos salen de los sensores que elija el usuario, de cualquier integración.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
import math
import re
from typing import Any

import voluptuous as vol

from homeassistant.components.energy.data import async_get_manager
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.components.sensor import (
    ATTR_STATE_CLASS,
    SensorDeviceClass,
    SensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    CURRENCY_EURO,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfEnergy,
    UnitOfPower,
)
from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
)
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import PowerConverter

from .const import DOMAIN

CONF_ENERGY = "energy"

POWER = EntitySelector(
    EntitySelectorConfig(domain="sensor", device_class=SensorDeviceClass.POWER)
)
TOTAL = EntitySelector(
    EntitySelectorConfig(domain="sensor", device_class=SensorDeviceClass.ENERGY)
)
PERCENT = EntitySelector(EntitySelectorConfig(domain="sensor"))
STATUS = EntitySelector(EntitySelectorConfig(domain=["sensor", "binary_sensor"]))
SWITCH = BooleanSelector()

SECTIONS: dict[str, dict[str, Any]] = {
    "sun": {"solar_power": POWER, "solar_total": TOTAL},
    "grid": {
        "grid_power": POWER,
        "grid_inverted": SWITCH,
        "grid_export_power": POWER,
        "grid_import": TOTAL,
        "grid_export": TOTAL,
        "grid_fossil": PERCENT,
    },
    "house": {"home_power": POWER, "other_power": POWER, "other_total": TOTAL},
    "battery": {
        "battery_power": POWER,
        "battery_inverted": SWITCH,
        "battery_soc": PERCENT,
        "battery_charge": TOTAL,
        "battery_discharge": TOTAL,
    },
    "car": {"car_power": POWER, "car_total": TOTAL, "car_status": STATUS},
}
TOTALS = {
    "solar": "solar_total",
    "importado": "grid_import",
    "exportado": "grid_export",
    "carga": "battery_charge",
    "descarga": "battery_discharge",
    "coche": "car_total",
    "otra": "other_total",
}
LIVE = ("solar", "red", "bateria", "bateria_pct", "casa", "otra", "coche", "fosil")

# Los sensores pueden cambiar cada segundo: se juntan los cambios.
PUBLISH_DELAY = 5
STATS_INTERVAL = timedelta(minutes=5)
REMOTE_EXPIRES = timedelta(minutes=5)
MAX_STATUS = 40
NOT_CONNECTED = re.compile(
    r"disconnect|unplug|not.?(connected|plugged)|no.?(car|vehicle|cable)|^available$|^idle$"
    r"|descon|no conectado|sin (coche|cable|veh)|^disponible$",
    re.IGNORECASE,
)


# ------------------------------------------------------------------ formulario


def energy_schema(saved: dict[str, Any]) -> vol.Schema:
    """Sensores por grupos. Todos se pueden dejar vacíos."""
    return vol.Schema(
        {
            vol.Required(name): section(
                vol.Schema(
                    {
                        vol.Optional(key, default=bool(saved.get(key)))
                        if selector is SWITCH
                        else vol.Optional(
                            key, description={"suggested_value": saved.get(key)}
                        ): selector
                        for key, selector in fields.items()
                    }
                ),
                {"collapsed": name in ("battery", "car") and not any(map(saved.get, fields))},
            )
            for name, fields in SECTIONS.items()
        }
    )


def energy_options(user_input: dict[str, Any]) -> dict[str, Any]:
    """Los sensores elegidos, sin grupos ni campos vacíos."""
    chosen = {k: v for group in user_input.values() for k, v in group.items() if v}
    return chosen if any(isinstance(v, str) for v in chosen.values()) else {}


def energy_errors(hass: HomeAssistant, options: dict[str, Any]) -> dict[str, str]:
    """Un contador sin estadísticas no permite saber lo de hoy ni lo del mes."""
    for key in TOTALS.values():
        if (
            (state := hass.states.get(options.get(key, "")))
            and state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)
            and state.attributes.get(ATTR_STATE_CLASS) not in ("total", "total_increasing")
        ):
            return {"base": "no_statistics"}
    return {}


async def async_energy_suggestions(hass: HomeAssistant) -> dict[str, Any]:
    """Los sensores que ya usa el panel de Energía de Home Assistant."""
    if "energy" not in hass.config.components:
        return {}
    found: dict[str, Any] = {}
    names = {
        "solar": {"stat_energy_from": "solar_total", "stat_rate": "solar_power"},
        "grid": {
            "stat_energy_from": "grid_import",
            "stat_energy_to": "grid_export",
            "stat_rate": "grid_power",
        },
        "battery": {
            "stat_energy_from": "battery_discharge",
            "stat_energy_to": "battery_charge",
            "stat_rate": "battery_power",
            "stat_soc": "battery_soc",
        },
    }
    for source in ((await async_get_manager(hass)).data or {}).get("energy_sources", []):
        for field, key in names.get(source["type"], {}).items():
            entity_id = source.get(field)
            if entity_id and hass.states.get(entity_id):
                found.setdefault(key, entity_id)
    return found


# -------------------------------------------------------------- batería virtual


def _solar_bills(data: dict[str, Any]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Facturas con excedentes ya leídas, la más reciente primero."""
    bills = [
        (invoice, detail)
        for invoice in data["facturas"] or []
        if (detail := data["detalle"].get(invoice["id"], {})).get("excedentes_kwh") is not None
    ]
    return sorted(bills, key=lambda b: b[1].get("hasta") or b[0]["date"] or "", reverse=True)


def solar_home(data: dict[str, Any]) -> str | None:
    """Vivienda con placas: la que tiene excedentes en sus facturas."""
    return next((invoice["supply"] for invoice, _ in _solar_bills(data)), None)


def period_start(data: dict[str, Any] | None, today: date) -> date:
    """Primer día sin facturar. Sin facturas leídas, el primero del mes."""
    ends = [d["hasta"] for _, d in _solar_bills(data) if d.get("hasta")] if data else []
    if not ends:
        return today.replace(day=1)
    return min(date.fromisoformat(ends[0]) + timedelta(days=1), today)


def virtual_battery(data: dict[str, Any], period: dict[str, float]) -> dict[str, Any]:
    """Lo acumulado según las facturas, y lo que se suma desde la última.

    En kWh, lo tomado de la red se resta de lo exportado. La factura hace la
    misma resta en euros, y cada kWh exportado vale menos que uno consumido.
    Lo que falte un mes se paga: no se resta de los meses anteriores.
    """
    bills = _solar_bills(data)
    billed = sum(
        max(d["excedentes_kwh"] - (d.get("consumo_kwh") or 0), 0) for _, d in bills
    )
    sell = next(
        (
            d["valoracion"] / d["excedentes_kwh"]
            for _, d in bills
            if d["excedentes_kwh"] and d.get("valoracion")
        ),
        None,
    )
    buy = next((d["precio_kwh"] for _, d in bills if d.get("precio_kwh")), None)
    exported, imported = period.get("exportado"), period.get("importado")
    kwh = euros = None
    if exported is not None and imported is not None:
        kwh = max(exported - imported, 0)
        if sell is not None and buy is not None:
            euros = max(exported * sell - imported * buy, 0)
    balance = (data["monedero"] or {}).get("balance")
    return {
        "facturas": len(bills),
        "primera": min((d["desde"] for _, d in bills if d.get("desde")), default=None),
        "facturas_kwh": round(billed, 1) if bills else None,
        "periodo_kwh": None if kwh is None else round(kwh, 1),
        "total_kwh": round(billed + (kwh or 0), 1) if bills or kwh is not None else None,
        "saldo": balance,
        "periodo_eur": None if euros is None else round(euros, 2),
        "previsto_eur": None
        if euros is None or balance is None
        else round(balance + euros, 2),
        "precio_exportado": None if sell is None else round(sell, 6),
        "precio_consumido": buy,
    }


# -------------------------------------------------------------------- lecturas


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def clean_reading(raw: Any) -> dict[str, Any]:
    """Lectura del otro servidor. Solo pasan números y el estado del cargador."""
    if not isinstance(raw, dict):
        return {}

    def group(name: str, keys: Any) -> dict[str, float]:
        values = raw.get(name)
        if not isinstance(values, dict):
            return {}
        return {k: n for k in keys if (n := _number(values.get(k))) is not None}

    now: dict[str, Any] = group("ahora", LIVE)
    status = raw["ahora"].get("coche_estado") if isinstance(raw.get("ahora"), dict) else None
    if isinstance(status, str):
        now["coche_estado"] = status[:MAX_STATUS]
        if isinstance(connected := raw["ahora"].get("coche_conectado"), bool):
            now["coche_conectado"] = connected
    hours = raw.get("horas") if isinstance(raw.get("horas"), dict) else {}
    since = raw.get("desde")
    return {
        "ahora": now,
        "hoy": group("hoy", TOTALS),
        "periodo": group("periodo", TOTALS),
        "horas": {
            k: [_number(v) or 0 for v in hours[k]]
            for k in TOTALS
            if isinstance(hours.get(k), list) and len(hours[k]) == 24
        },
        "desde": since
        if isinstance(since, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", since)
        else None,
    }


class EnergyReader:
    """Lee los sensores de este servidor y los une a los que mande el otro."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, coordinator: Any) -> None:
        """Guarda los sensores elegidos."""
        self._hass = hass
        self._options: dict[str, Any] = entry.options.get(CONF_ENERGY) or {}
        self._coordinator = coordinator
        self._totals: dict[str, Any] = {}
        self._billing: tuple[Any, dict[str, float], str | None] | None = None
        self._remote: dict[str, Any] = {}
        self._remote_at: datetime | None = None
        self._listeners: list[Callable[[], None]] = []
        self._pending: Callable[[], None] | None = None

    @property
    def configured(self) -> bool:
        """Si se ha elegido algún sensor en este servidor."""
        return bool(self._options)

    @property
    def active(self) -> bool:
        """Si hay algo que mostrar, de aquí o del otro servidor."""
        return self.configured or bool(self._remote)

    @callback
    def async_start(self, entry: ConfigEntry) -> None:
        """Empieza a seguir los sensores."""
        entry.async_on_unload(self._async_stop)
        if not self.configured:
            return
        ids = [v for v in self._options.values() if isinstance(v, str)]
        entry.async_on_unload(
            async_track_state_change_event(self._hass, ids, self._async_changed)
        )
        entry.async_on_unload(async_at_started(self._hass, self._async_read_totals))
        entry.async_on_unload(
            async_track_time_interval(self._hass, self._async_read_totals, STATS_INTERVAL)
        )

    @callback
    def _async_stop(self) -> None:
        if self._pending:
            self._pending()
            self._pending = None

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Avisa cuando hay lecturas nuevas."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def _async_publish(self, _now: datetime | None = None) -> None:
        self._pending = None
        for listener in list(self._listeners):
            listener()

    @callback
    def _async_changed(self, _event: Event[Any]) -> None:
        if not self._pending:
            self._pending = async_call_later(
                self._hass, PUBLISH_DELAY, self._async_publish
            )

    @callback
    def async_set_remote(self, raw: Any) -> None:
        """Lecturas del otro servidor. Aquí mandan los sensores propios."""
        reading = clean_reading(raw)
        if any(reading.get(k) for k in ("ahora", "hoy", "periodo")):
            self._remote = reading
            self._remote_at = dt_util.utcnow()
            self._async_publish()

    # ------------------------------------------------------------ este servidor

    def _state(self, key: str) -> State | None:
        state = self._hass.states.get(self._options.get(key, ""))
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        return state

    def _watts(self, key: str) -> float | None:
        state = self._state(key)
        value = _number(state.state) if state else None
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) if state else None
        if value is None or unit not in PowerConverter.VALID_UNITS:
            return None
        return round(PowerConverter.convert(value, unit, UnitOfPower.WATT))

    def _signed(self, key: str, inverted: str) -> float | None:
        value = self._watts(key)
        return -value if value and self._options.get(inverted) else value

    def _percent(self, key: str) -> float | None:
        state = self._state(key)
        value = _number(state.state) if state else None
        return None if value is None else round(min(max(value, 0), 100), 1)

    def _now(self) -> dict[str, Any]:
        grid = self._signed("grid_power", "grid_inverted")
        export = self._watts("grid_export_power")
        if export is not None and grid is not None:
            # Dos sensores: uno para lo que entra y otro para lo que sale.
            grid = max(grid, 0) - abs(export)
        values: dict[str, Any] = {
            "solar": self._watts("solar_power"),
            "red": grid,
            "bateria": self._signed("battery_power", "battery_inverted"),
            "bateria_pct": self._percent("battery_soc"),
            "casa": self._watts("home_power"),
            "otra": self._watts("other_power"),
            "coche": self._watts("car_power"),
            "fosil": self._percent("grid_fossil"),
        }
        if status := self._state("car_status"):
            text = status.state
            values["coche_estado"] = text[:MAX_STATUS]
            # Algunos cargadores dan un código numérico: no dice si está conectado.
            if _number(text) is None:
                values["coche_conectado"] = (
                    text == STATE_ON
                    if text in (STATE_ON, STATE_OFF)
                    else not NOT_CONNECTED.search(text)
                )
        return {k: v for k, v in values.items() if v is not None}

    async def _async_read_totals(self, _now: Any = None) -> None:
        """Energía de hoy y desde la última factura, de las estadísticas."""
        ids = {k: self._options[o] for k, o in TOTALS.items() if self._options.get(o)}
        if not ids or "recorder" not in self._hass.config.components:
            return
        today = dt_util.start_of_local_day()
        start = period_start(self._coordinator.data, today.date())
        mark = (start, today)
        cached = self._billing if self._billing and self._billing[0] == mark else None
        totals, billing = await get_instance(self._hass).async_add_executor_job(
            _read_totals, self._hass, ids, today, start, cached and cached[1:]
        )
        # La última hora de ayer tarda unos minutos en cerrarse.
        if dt_util.now() - today > timedelta(minutes=15):
            self._billing = (mark, *billing)
        self._totals = totals
        self._async_publish()

    @property
    def local(self) -> dict[str, Any]:
        """Lecturas de este servidor: solo números, sin nombres de sensores."""
        return {"ahora": self._now(), **self._totals} if self.configured else {}

    @property
    def reading(self) -> dict[str, Any]:
        """Todo lo que se sabe ahora."""
        local, remote = self.local, dict(self._remote)
        if not self._remote_at or dt_util.utcnow() - self._remote_at > REMOTE_EXPIRES:
            remote["ahora"] = {}
        merged: dict[str, Any] = {
            name: {**(remote.get(name) or {}), **(local.get(name) or {})}
            for name in ("ahora", "hoy", "periodo", "horas")
        }
        own = "exportado" in (local.get("periodo") or {})
        merged["desde"] = (local if own else remote).get("desde") or local.get("desde")
        return merged


def _read_totals(
    hass: HomeAssistant,
    ids: dict[str, str],
    today: datetime,
    start: date,
    cached: tuple[dict[str, float], str | None] | None,
) -> tuple[dict[str, Any], tuple[dict[str, float], str | None]]:
    """Suma las estadísticas. Bloquea: va en el hilo de la base de datos."""
    wanted = set(ids.values())
    units = {"energy": UnitOfEnergy.KILO_WATT_HOUR}

    def rows(since: datetime, until: datetime | None, period: Any) -> dict[str, Any]:
        return statistics_during_period(
            hass, since, until, wanted, period, units, {"change"}
        )

    if cached is None:
        before: dict[str, float] = {}
        measured = None
        since = dt_util.start_of_local_day(start)
        if since < today:
            days = rows(since, today, "day")
            for key, entity_id in ids.items():
                # Al agrupar por días, Home Assistant incluye también el día de hoy.
                if found := [
                    r for r in days.get(entity_id, []) if r["start"] < today.timestamp()
                ]:
                    before[key] = sum(r.get("change") or 0 for r in found)
                    if key == "exportado":
                        first = dt_util.as_local(dt_util.utc_from_timestamp(found[0]["start"]))
                        measured = max(first.date(), start).isoformat()
        cached = (before, measured)

    # La hora en curso, y la anterior hasta que se cierra, van de 5 en 5 minutos.
    hour = dt_util.now().replace(minute=0, second=0, microsecond=0)
    closed = rows(today, None, "hour")
    recent = rows(max(today, hour - timedelta(hours=1)), None, "5minute")
    per_hour: dict[str, list[float]] = {}
    for key, entity_id in ids.items():
        done = closed.get(entity_id, [])
        hours = [0.0] * 24
        seen = set()
        for row in done:
            local = dt_util.as_local(dt_util.utc_from_timestamp(row["start"]))
            seen.add(local.replace(minute=0))
            hours[local.hour] += row.get("change") or 0
        short = recent.get(entity_id, [])
        for row in short:
            local = dt_util.as_local(dt_util.utc_from_timestamp(row["start"]))
            if local.replace(minute=0) not in seen:
                hours[local.hour] += row.get("change") or 0
        if done or short or key in cached[0]:
            per_hour[key] = [round(v, 3) for v in hours]
    now = {key: round(sum(values), 3) for key, values in per_hour.items()}
    totals = {
        "hoy": now,
        "horas": per_hour,
        "periodo": {k: round(v + cached[0].get(k, 0), 3) for k, v in now.items()},
        "desde": cached[1] or today.date().isoformat(),
    }
    return totals, cached


# -------------------------------------------------------------------- sensores


@callback
def async_setup_energy(
    entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Crea los sensores cuando hay alguna lectura."""
    reader: EnergyReader = entry.runtime_data.energy
    created = False

    @callback
    def create() -> None:
        nonlocal created
        if reader.active and not created:
            created = True
            async_add_entities(
                [
                    EnergyNowSensor(entry),
                    VirtualBatterySensor(entry, "virtual_battery_kwh", "total_kwh"),
                    VirtualBatterySensor(entry, "virtual_battery_eur", "previsto_eur"),
                ]
            )

    create()
    entry.async_on_unload(reader.async_add_listener(create))


class _EnergySensor(SensorEntity):
    """Se actualiza con cada lectura y con cada factura nueva."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: ConfigEntry, key: str) -> None:
        """Asocia el sensor al dispositivo de la cuenta."""
        self._coordinator = entry.runtime_data
        self._reader: EnergyReader = entry.runtime_data.energy
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})

    async def async_added_to_hass(self) -> None:
        """Empieza a escuchar."""
        for source in (self._reader, self._coordinator):
            self.async_on_remove(source.async_add_listener(self.async_write_ha_state))

    def _battery(self) -> dict[str, Any] | None:
        data = self._coordinator.data
        return virtual_battery(data, self._reader.reading["periodo"]) if data else None


class EnergyNowSensor(_EnergySensor):
    """Producción solar. Sus atributos son todo lo que dibuja la tarjeta."""

    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_suggested_display_precision = 0
    _unrecorded_attributes = frozenset(
        {"ahora", "hoy", "horas", "periodo", "desde", "bateria_virtual", "vivienda", "otra_vivienda"}
    )

    def __init__(self, entry: ConfigEntry) -> None:
        """Un solo sensor para toda la pestaña."""
        super().__init__(entry, "energy_now")

    @property
    def native_value(self) -> float | None:
        """Vatios que producen las placas."""
        return self._reader.reading["ahora"].get("solar")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Lecturas y nombres de las viviendas."""
        data = self._coordinator.data
        home = solar_home(data) if data else None
        names = {
            s["id"]: s["name"]
            for s in (data or {"viviendas": []})["viviendas"]
            if any(p["family"] == "luz" for p in s["products"])
        }
        return {
            **self._reader.reading,
            "bateria_virtual": self._battery(),
            "vivienda": names.get(home) if home else None,
            "otra_vivienda": next((n for i, n in names.items() if home and i != home), None),
        }


class VirtualBatterySensor(_EnergySensor):
    """Estimación de la batería virtual, en kWh o en euros."""

    def __init__(self, entry: ConfigEntry, key: str, field: str) -> None:
        """El campo del cálculo decide la unidad."""
        super().__init__(entry, key)
        self._field = field
        euros = field.endswith("eur")
        self._attr_device_class = (
            SensorDeviceClass.MONETARY if euros else SensorDeviceClass.ENERGY_STORAGE
        )
        self._attr_native_unit_of_measurement = (
            CURRENCY_EURO if euros else UnitOfEnergy.KILO_WATT_HOUR
        )
        self._attr_suggested_display_precision = 2 if euros else 0

    @property
    def native_value(self) -> float | None:
        """Lo acumulado."""
        return battery[self._field] if (battery := self._battery()) else None
