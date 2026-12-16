"""Lectura periódica de Naturgy, con los datos guardados en disco."""

from __future__ import annotations

from collections.abc import Awaitable
from datetime import datetime, timedelta
from io import BytesIO
import logging
from pathlib import Path
import re
import sqlite3
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.httpx_client import create_async_httpx_client
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util, slugify

from .api import NaturgyAuthError, NaturgyBlockedError, NaturgyClient, NaturgyError
from .archive import (
    Archive,
    merge_invoices,
    merge_movements,
    merge_series,
    merge_supplies,
)
from .backup import async_writing
from .const import (
    CONF_FREQUENCY,
    CONF_HOMES,
    CONF_NAMES,
    DATABASE,
    DEFAULT_FREQUENCY,
    DOMAIN,
    FAMILIES,
    FOLLOW_UP_INTERVAL,
    FREQUENCIES,
    MAX_DELAY,
    MAX_FOLLOW_UPS,
    MAX_PDFS_PER_REFRESH,
    MIN_MANUAL_INTERVAL,
    PDF_FOLDER,
    RETRY_INTERVAL,
    STORAGE_VERSION,
)
from .energy import EnergyReader
from .invoice_pdf import PARSER_VERSION, parse_file
from .secret import async_decrypt

_LOGGER = logging.getLogger(__name__)

type NaturgyConfigEntry = ConfigEntry[NaturgyCoordinator]


def data_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Archivo privado con los últimos datos leídos."""
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}", private=True)


class NaturgyCoordinator(DataUpdateCoordinator[dict[str, Any] | None]):
    """Consulta Naturgy una vez al mes, o con la frecuencia elegida."""

    config_entry: NaturgyConfigEntry
    energy: EnergyReader

    def __init__(self, hass: HomeAssistant, entry: NaturgyConfigEntry) -> None:
        """Prepara el coordinador."""
        days = FREQUENCIES[entry.options.get(CONF_FREQUENCY, DEFAULT_FREQUENCY)]
        self._frequency = timedelta(days=days)
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=self._frequency
        )
        self._archive = Archive(
            Path(hass.config.path(PDF_FOLDER)) / DATABASE, entry.unique_id or entry.entry_id
        )
        self._store = data_store(hass, entry.entry_id)
        # Cliente propio: el compartido de Home Assistant mezclaría las cookies.
        self._http = create_async_httpx_client(hass)
        self._force = False
        self._last_attempt: datetime | None = None

    async def async_load(self) -> None:
        """Recupera los datos guardados, para no consultar en cada reinicio."""
        self.data = await self._store.async_load()
        if self.data:
            self._apply_names(self.data["viviendas"])
            # Las versiones anteriores a la 0.3 no apuntaban cuántas faltaban.
            self.data.setdefault(
                "pendientes",
                sum(
                    bool(f["pdf"]) and f["id"] not in self.data["detalle"]
                    for f in self.data["facturas"] or []
                ),
            )
            try:
                async with async_writing(self.hass):
                    await self.hass.async_add_executor_job(
                        self._archive.create, self.data
                    )
            except (sqlite3.Error, OSError) as err:
                _LOGGER.error("No se pudo crear la base de datos: %s", err)

    def _apply_names(self, supplies: list[dict[str, Any]]) -> None:
        names = self.config_entry.options.get(CONF_NAMES, {})
        for supply in supplies:
            supply["name"] = names.get(supply["id"]) or supply["name"]

    @property
    def is_fresh(self) -> bool:
        """Si todavía no toca consultar."""
        return bool(self.data) and self._age() < self._interval(self.data) * 0.95

    def _interval(self, data: dict[str, Any]) -> timedelta:
        """Tiempo hasta la lectura siguiente."""
        unfinished = data.get("pendientes") or data["problemas"]
        if unfinished and data.get("repasos", 0) < MAX_FOLLOW_UPS:
            return min(FOLLOW_UP_INTERVAL, self._frequency)
        return self._frequency

    def _follow_ups(self, pending: int, problems: dict[str, str]) -> int:
        """Lecturas seguidas sin avanzar. Vuelve a cero al empezar otro periodo."""
        previous = self.data or {}
        count = previous.get("repasos", 0)
        if (
            not (pending or problems)
            or not (previous.get("pendientes") or previous.get("problemas"))
            or pending < previous.get("pendientes", 0)
            or count >= MAX_FOLLOW_UPS
        ):
            return 0
        return count + 1

    async def async_force_refresh(self) -> None:
        """Consulta ahora, aunque los datos sean recientes."""
        now = dt_util.utcnow()
        if self._last_attempt and now - self._last_attempt < MIN_MANUAL_INTERVAL:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="too_soon",
                translation_placeholders={
                    "minutes": str(int(MIN_MANUAL_INTERVAL.total_seconds() // 60))
                },
            )
        self._force = True
        await self.async_refresh()

    def _age(self) -> timedelta:
        return dt_util.utcnow() - datetime.fromisoformat(self.data["updated"])

    async def _async_update_data(self) -> dict[str, Any]:
        force, self._force = self._force, False
        if self.is_fresh and not force:
            self.update_interval = self._interval(self.data) - self._age()
            return self.data

        self._last_attempt = dt_util.utcnow()
        try:
            data = await self._fetch()
        except NaturgyAuthError as err:
            _LOGGER.warning("Naturgy no acepta la entrada: %s", err)
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except NaturgyError as err:
            self.update_interval = RETRY_INTERVAL
            if self.data and self._age() < self._interval(self.data) + MAX_DELAY:
                _LOGGER.warning("Sin actualizar, se mantienen los últimos datos: %s", err)
                return self.data
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err

        self.update_interval = self._interval(data)
        await self._store.async_save(data)
        return data

    async def _fetch(self) -> dict[str, Any]:
        entry = self.config_entry
        password = await async_decrypt(self.hass, entry.data[CONF_PASSWORD])
        if password is None:
            raise NaturgyAuthError("falta la clave que descifra la contraseña")
        client = NaturgyClient(self._http)
        previous = self.data or {}
        problems: dict[str, str] = {}
        saved = await self._load_archive(problems)
        old = saved or {
            "viviendas": previous.get("viviendas", []),
            "facturas": previous.get("facturas") or [],
            "detalle": {},
            "consumo": previous.get("consumo", {}),
            "movimientos": previous.get("movimientos") or [],
        }

        async def section(name: str, call: Awaitable[Any], before: Any) -> Any:
            """Lee un apartado. Si solo falla ese, conserva el valor anterior."""
            try:
                return await call
            except NaturgyError as err:
                # Una cuenta sin monedero puede recibir un 403 al consultarlo.
                no_wallet = name in ("monedero", "movimientos") and err.code == 403
                if (
                    isinstance(err, (NaturgyAuthError, NaturgyBlockedError))
                    and not no_wallet
                ):
                    raise
                _LOGGER.warning("No se pudo leer %s: %s", name, err)
                problems[name] = str(err)
                return before

        await client.login(entry.data[CONF_USERNAME], password)
        try:
            current = await client.supplies()
            available = await section("facturas", client.invoices(current), None)
            supplies = merge_supplies(old["viviendas"], current)
            self._apply_names(supplies)
            invoices = merge_invoices(old["facturas"], available)
            today = dt_util.now().date()
            start = today.replace(year=today.year - 1, day=1)
            consumption: dict[str, list[dict[str, Any]] | None] = dict(old["consumo"])
            for supply in current:
                for product in supply["products"]:
                    if (
                        product["active"]
                        and product["family"] in FAMILIES
                        and product["contract"]
                        and product["cups"]
                    ):
                        key = f"{supply['id']}_{product['family']}"
                        series = await section(
                            f"consumo_{product['family']}",
                            client.consumption(product, start, today),
                            None,
                        )
                        consumption[key] = merge_series(consumption.get(key) or [], series)
            battery = await section("monedero", client.battery(), previous.get("monedero"))
            movements = merge_movements(
                old["movimientos"],
                await section("movimientos", client.battery_movements(), None),
            )
            details, files, pending = await self._read_pdfs(
                client,
                supplies,
                invoices or [],
                {f["id"] for f in available or []},
                {**old["detalle"], **previous.get("detalle", {})},
                problems,
            )
        finally:
            await client.logout()

        data = {
            "updated": dt_util.utcnow().isoformat(),
            "viviendas": supplies,
            "facturas": invoices,
            "detalle": details,
            "archivos": files,
            "cuenta": entry.entry_id,
            "consumo": consumption,
            "monedero": battery,
            "movimientos": movements,
            "problemas": problems,
            "pendientes": pending,
            "formas": client.shapes,
        }
        if saved is not None:
            try:
                async with async_writing(self.hass):
                    await self.hass.async_add_executor_job(self._archive.save, data)
            except (sqlite3.Error, OSError) as err:
                _LOGGER.error("No se pudo guardar en la base de datos: %s", err)
                problems["base_datos"] = str(err)
        data["repasos"] = self._follow_ups(pending, problems)
        return data

    async def _load_archive(self, problems: dict[str, str]) -> dict[str, Any] | None:
        """Histórico guardado. Si no se puede leer, None, y no se escribe encima."""
        try:
            return await self.hass.async_add_executor_job(self._archive.load)
        except (sqlite3.Error, OSError, ValueError) as err:
            _LOGGER.error("No se pudo leer la base de datos: %s", err)
            problems["base_datos"] = str(err)
            return None

    async def _read_pdfs(
        self,
        client: NaturgyClient,
        supplies: list[dict[str, Any]],
        invoices: list[dict[str, Any]],
        available: set[str],
        previous: dict[str, dict[str, Any]],
        problems: dict[str, str],
    ) -> tuple[dict[str, dict[str, Any]], dict[str, str], int]:
        """Lee el desglose de todas las facturas y guarda las de las viviendas elegidas.

        Las demás se leen en memoria, para que los totales sean los de toda la cuenta.
        Se descargan unas pocas cada vez, y solo las que Naturgy aún muestra. Devuelve
        el desglose, los archivos guardados y cuántas quedan por descargar.
        """
        names = {s["id"]: s["name"] for s in supplies}
        chosen = self.config_entry.options.get(CONF_HOMES, list(names))
        root = Path(self.hass.config.path(PDF_FOLDER))
        paths: dict[str, Path] = {}
        for invoice in invoices:
            if not invoice["pdf"] or invoice["supply"] not in chosen:
                continue
            # vivienda/año de emisión/servicio/mes_factura.pdf
            issued = invoice["date"] or "sin-fecha"
            safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", invoice["id"])[:60]
            paths[invoice["id"]] = (
                root
                / slugify(names.get(invoice["supply"], "vivienda"))
                / (issued[:4] if invoice["date"] else issued)
                / (invoice["family"] or "otros")
                / f"{issued[:7]}_{safe_id}.pdf"
            )

        # Si ha cambiado el nombre de una vivienda, sus facturas se mudan de carpeta.
        before = (self.data or {}).get("archivos", {})
        await self.hass.async_add_executor_job(
            _move_renamed, root, {k: before[k] for k in paths if k in before}, paths
        )
        details, missing = await self.hass.async_add_executor_job(
            _read_saved, paths, previous
        )
        pending = [
            i
            for i in invoices
            if i["pdf"]
            and i["id"] in available
            and (
                i["id"] in missing
                or details.get(i["id"], {}).get("version") != PARSER_VERSION
            )
        ]
        read = failed = 0
        for invoice in pending[:MAX_PDFS_PER_REFRESH]:
            try:
                content = await client.invoice_pdf(invoice["pdf"])
                details[invoice["id"]] = await self.hass.async_add_executor_job(
                    _process, content, paths.get(invoice["id"])
                )
                missing.discard(invoice["id"])
                read += 1
            except (NaturgyError, OSError) as err:
                # Los PDF son un extra: si fallan, los datos leídos siguen valiendo.
                reason = str(err) if isinstance(err, NaturgyError) else type(err).__name__
                _LOGGER.warning("No se pudo leer una factura en PDF: %s", reason)
                problems["pdf"] = reason
                failed += 1
                # Una factura suelta puede fallar sin impedir que se lean las demás.
                if failed >= 3 or isinstance(err, (NaturgyAuthError, NaturgyBlockedError)):
                    break
        files = {
            key: path.relative_to(root).as_posix()
            for key, path in paths.items()
            if key not in missing
        }
        return details, files, len(pending) - read


def _move_renamed(root: Path, before: dict[str, str], paths: dict[str, Path]) -> None:
    """Lleva los PDF ya guardados a su carpeta actual y quita las que queden vacías."""
    for key, relative in before.items():
        old, new = root / relative, paths[key]
        if old == new or new.exists() or not old.is_file():
            continue
        try:
            new.parent.mkdir(parents=True, exist_ok=True)
            old.replace(new)
            for folder in list(old.parents)[:3]:
                folder.rmdir()
        except OSError as err:
            # rmdir falla si la carpeta aún tiene algo, y es lo normal.
            _LOGGER.debug("Al mover una factura: %s", type(err).__name__)


def _read_saved(
    paths: dict[str, Path], previous: dict[str, dict[str, Any]]
) -> tuple[dict[str, dict[str, Any]], set[str]]:
    """Desglose de los PDF ya guardados, sin repetir los leídos, y cuáles faltan."""
    details, missing = dict(previous), set()
    for key, path in paths.items():
        if not path.exists():
            missing.add(key)
        elif details.get(key, {}).get("version") != PARSER_VERSION:
            details[key] = parse_file(path)
    return details, missing


def _process(content: bytes, path: Path | None) -> dict[str, Any]:
    """Guarda el PDF, si toca, y devuelve su desglose."""
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".part")
        temporary.write_bytes(content)
        temporary.replace(path)
    return parse_file(BytesIO(content))
