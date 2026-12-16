"""Diagnóstico sin datos personales: solo recuentos, meses y nombres de campos."""

from __future__ import annotations

from collections import Counter
import re
from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import NaturgyConfigEntry
from .energy import CONF_ENERGY
from .invoice_pdf import PATTERNS
from .stats import movement_supply


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: NaturgyConfigEntry
) -> dict[str, Any]:
    """Resumen que se puede compartir. No incluye importes, DNI, CUPS ni direcciones."""
    coordinator = entry.runtime_data
    result: dict[str, Any] = {
        "ultima_lectura_correcta": coordinator.last_update_success,
        # Qué campos se han elegido, sin el nombre de los sensores.
        "energia_elegida": sorted(entry.options.get(CONF_ENERGY) or {}),
        "energia_recibida": {k: sorted(v) for k, v in coordinator.energy.reading.items() if isinstance(v, dict)},
    }
    if not (data := coordinator.data):
        return result | {"datos": None}

    homes = {s["id"]: f"vivienda_{i}" for i, s in enumerate(data["viviendas"], 1)}
    movements = data["movimientos"]
    return result | {
        "actualizado": data["updated"],
        "problemas": data["problemas"],
        "facturas_por_descargar": data.get("pendientes", 0),
        "viviendas": {
            homes[s["id"]]: [
                {"servicio": p["family"], "activo": p["active"], "tiene_cups": bool(p["cups"])}
                for p in s["products"]
            ]
            for s in data["viviendas"]
        },
        "facturas": _invoices(data["facturas"], homes),
        "desglose_pdf": _details(data, homes),
        "consumo": {
            # La clave es "<vivienda>_<servicio>".
            f"{homes.get(key.rpartition('_')[0])}_{key.rpartition('_')[2]}": {
                "meses": len(series or []),
                "con_periodos": sum(s["valle"] is not None for s in series or []),
            }
            for key, series in data["consumo"].items()
        },
        "monedero": {
            "saldo_leido": (data["monedero"] or {}).get("balance") is not None,
            "automatico": (data["monedero"] or {}).get("automatic"),
        },
        "movimientos": None
        if movements is None
        else {
            "total": len(movements),
            "tipos": Counter(str(m["kind"]) for m in movements),
            "signos": Counter(
                f"{m['kind']} {'negativo' if m['amount'] < 0 else 'positivo'}"
                for m in movements
                if m["amount"] is not None
            ),
            "por_vivienda": Counter(
                homes.get(movement_supply(data, m), "sin_identificar") for m in movements
            ),
            # Texto del concepto, con cualquier palabra que lleve números oculta.
            "conceptos": sorted(
                {re.sub(r"\S*\d\S*", "#", m["concept"] or "") for m in movements}
            )[:20],
        },
        "formas": data["formas"],
    }


def _details(data: dict[str, Any], homes: dict[str, str]) -> dict[str, Any]:
    """Qué líneas se reconocen en los PDF y cómo son, con las cifras ocultas."""
    result: dict[str, Any] = {}
    for invoice in data["facturas"] or []:
        if not (detail := data["detalle"].get(invoice["id"])):
            continue
        key = f"{homes.get(invoice['supply'])}_{invoice['family']}"
        item = result.setdefault(
            key, {"leidas": 0, "campos": Counter(), "errores": Counter(), "cuadran": Counter()}
        )
        item["leidas"] += 1
        if "error" in detail:
            item["errores"][detail["error"]] += 1
            continue
        item["campos"].update(k for k in PATTERNS if detail[k] is not None)
        parts = [detail[k] for k in ("valoracion", "compensacion", "carga_bateria")]
        if None not in parts:
            # valoración = compensación + carga del monedero
            ok = abs(parts[0] - parts[1] - parts[2]) < 0.02
            item["cuadran"]["si" if ok else "no"] += 1
        item.setdefault("lineas_ultima", detail["lineas"])
    return result


def _invoices(
    invoices: list[dict[str, Any]] | None, homes: dict[str, str]
) -> dict[str, Any] | None:
    if invoices is None:
        return None
    result: dict[str, Any] = {}
    for invoice in invoices:
        key = f"{homes.get(invoice['supply'])}_{invoice['family']}"
        item = result.setdefault(
            key, {"total": 0, "con_pdf": 0, "con_periodo": 0, "ultima": None, "primera": None,
             "clases": Counter(), "periodos": Counter()}
        )
        month = (invoice["date"] or "")[:7] or None
        item["total"] += 1
        item["con_pdf"] += bool(invoice["pdf"])
        item["con_periodo"] += bool(invoice["start"] and invoice["end"])
        item["ultima"] = item["ultima"] or month
        item["primera"] = month or item["primera"]
        # Para reconocer facturas anuladas o rectificadas, que no deben sumar dos veces.
        amount = invoice["amount"]
        sign = "sin importe" if amount is None else "negativa" if amount < 0 else "positiva"
        kind = [invoice.get(k) or "-" for k in ("type", "document", "status")]
        item["clases"][re.sub(r"\d{5,}", "#", " / ".join([*kind, sign]))] += 1
        item["periodos"][(invoice["start"], invoice["end"])] += 1
    for item in result.values():
        item["periodos_repetidos"] = sum(n - 1 for n in item.pop("periodos").values())
    return result
