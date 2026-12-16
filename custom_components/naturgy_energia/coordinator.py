"""Lectura diaria de Naturgy, con los últimos datos guardados en disco."""

from __future__ import annotations

from collections.abc import Awaitable
from datetime import datetime, timedelta
from io import BytesIO
import logging
from pathlib import Path
import re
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
from .const import (
    CONF_HOMES,
    CONF_NAMES,
    DOMAIN,
    FAMILIES,
    MAX_PDFS_PER_REFRESH,
    MAX_STALE,
    MIN_MANUAL_INTERVAL,
    PDF_FOLDER,
    RETRY_INTERVAL,
    STORAGE_VERSION,
    UPDATE_INTERVAL,
)
from .invoice_pdf import PARSER_VERSION, parse_file

_LOGGER = logging.getLogger(__name__)

type NaturgyConfigEntry = ConfigEntry[NaturgyCoordinator]


def data_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Archivo privado con los últimos datos leídos."""
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}", private=True)


class NaturgyCoordinator(DataUpdateCoordinator[dict[str, Any] | None]):
    """Consulta Naturgy una vez al día."""

    config_entry: NaturgyConfigEntry

    def __init__(self, hass: HomeAssistant, entry: NaturgyConfigEntry) -> None:
        """Prepara el coordinador."""
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL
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

    def _apply_names(self, supplies: list[dict[str, Any]]) -> None:
        names = self.config_entry.options.get(CONF_NAMES, {})
        for supply in supplies:
            supply["name"] = names.get(supply["id"]) or supply["name"]

    @property
    def is_fresh(self) -> bool:
        """Si los datos guardados son de hoy."""
        return bool(self.data) and self._age() < UPDATE_INTERVAL * 0.9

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
            self.update_interval = UPDATE_INTERVAL - self._age()
            return self.data

        self._last_attempt = dt_util.utcnow()
        try:
            data = await self._fetch()
        except NaturgyAuthError as err:
            _LOGGER.warning("Naturgy no acepta la entrada: %s", err)
            self.update_interval = UPDATE_INTERVAL
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except NaturgyError as err:
            self.update_interval = RETRY_INTERVAL
            if self.data and self._age() < MAX_STALE:
                _LOGGER.warning("Sin actualizar, se mantienen los últimos datos: %s", err)
                return self.data
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err

        self.update_interval = UPDATE_INTERVAL
        await self._store.async_save(data)
        return data

    async def _fetch(self) -> dict[str, Any]:
        entry = self.config_entry
        client = NaturgyClient(self._http)
        previous = self.data or {}
        problems: dict[str, str] = {}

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

        await client.login(entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD])
        try:
            supplies = await client.supplies()
            self._apply_names(supplies)
            invoices = await section(
                "facturas", client.invoices(supplies), previous.get("facturas")
            )
            today = dt_util.now().date()
            start = today.replace(year=today.year - 1, day=1)
            consumption: dict[str, list[dict[str, Any]] | None] = {}
            for supply in supplies:
                for product in supply["products"]:
                    if (
                        product["active"]
                        and product["family"] in FAMILIES
                        and product["contract"]
                        and product["cups"]
                    ):
                        key = f"{supply['id']}_{product['family']}"
                        consumption[key] = await section(
                            f"consumo_{product['family']}",
                            client.consumption(product, start, today),
                            previous.get("consumo", {}).get(key),
                        )
            battery = await section("monedero", client.battery(), previous.get("monedero"))
            movements = await section(
                "movimientos", client.battery_movements(), previous.get("movimientos")
            )
            details, files = await self._read_pdfs(
                client, supplies, invoices or [], previous.get("detalle", {}), problems
            )
        finally:
            await client.logout()

        return {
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
            "formas": client.shapes,
        }

    async def _read_pdfs(
        self,
        client: NaturgyClient,
        supplies: list[dict[str, Any]],
        invoices: list[dict[str, Any]],
        previous: dict[str, dict[str, Any]],
        problems: dict[str, str],
    ) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
        """Lee el desglose de todas las facturas y guarda las de las viviendas elegidas.

        Las demás se leen en memoria, para que los totales sean los de toda la cuenta.
        Se descargan unas pocas cada vez. Devuelve el desglose y los archivos guardados.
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

        details, missing = await self.hass.async_add_executor_job(
            _read_saved, paths, previous
        )
        pending = [
            i
            for i in invoices
            if i["pdf"]
            and (
                i["id"] in missing
                or details.get(i["id"], {}).get("version") != PARSER_VERSION
            )
        ]
        for invoice in pending[:MAX_PDFS_PER_REFRESH]:
            try:
                content = await client.invoice_pdf(invoice["pdf"])
                details[invoice["id"]] = await self.hass.async_add_executor_job(
                    _process, content, paths.get(invoice["id"])
                )
                missing.discard(invoice["id"])
            except (NaturgyError, OSError) as err:
                # Los PDF son un extra: si fallan, los datos leídos siguen valiendo.
                reason = str(err) if isinstance(err, NaturgyError) else type(err).__name__
                _LOGGER.warning("No se pudo leer una factura en PDF: %s", reason)
                problems["pdf"] = reason
                break
        files = {
            key: path.relative_to(root).as_posix()
            for key, path in paths.items()
            if key not in missing
        }
        return details, files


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
