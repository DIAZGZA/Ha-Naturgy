"""Desglose de las facturas en PDF.

Qué significa cada línea de la factura:

- Valoración excedentes: lo aportado a la red en el periodo.
- Compensación Excedentes: la parte que paga el consumo de ese mismo periodo.
- Importe a cargar en la Batería Virtual: lo que sobra y entra en el monedero.
  Por tanto, valoración = compensación + carga.
- Uso Batería Virtual: lo descontado del monedero en esta factura.
- Servicios: cuota de mantenimiento de la caldera, sin IVA. No es energía.

Los importes se guardan en positivo. None significa que la línea no aparece.
Este módulo bloquea: hay que llamarlo fuera del bucle de eventos.
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
import re
from typing import Any

from pypdf import PdfReader

from .api import _num, iso_date

# Súbelo al cambiar los patrones, para que se vuelvan a leer los PDF guardados.
PARSER_VERSION = 3

_N = r"(-?\s?[0-9][0-9.,]*)"
_FLAGS = re.IGNORECASE | re.MULTILINE

PATTERNS = {
    "excedentes_kwh": rf"Valoraci[óo]n\s+excedentes\s+{_N}\s*kWh",
    "valoracion": rf"Valoraci[óo]n\s+excedentes\b[^\n€]*(?:€/kWh[^\n€]*)?\s{_N}\s*€(?!/)",
    "compensacion": rf"Subtotal\s+Compensaci[óo]n\s+Excedentes\s+{_N}\s*€",
    "carga_bateria": rf"Importe\s+a\s+cargar\s+en\s+la\s+Bater[íi]a\s+Virtual\s+{_N}\s*€",
    "uso_bateria": rf"Uso\s+Bater[íi]a\s+Virtual\s+{_N}\s*€",
    "servicios": rf"^\s*(?:Sub)?(?:total\s+)?Servicios\s+{_N}\s*€",
    "total": rf"Total\s+a\s+pagar\s+{_N}\s*€",
    "consumo_kwh": rf"Total\s+consumo\s+{_N}\s*kWh",
    "energia": rf"Subtotal\s+Energ[íi]a\s+Demandada\s+{_N}\s*€",
    "precio_kwh": rf"Consumo\s+electricidad\s+[0-9.,]+\s*kWh\s*x\s*{_N}\s*€/kWh",
    "iva_pct": rf"IVA\s*\(\s*{_N}\s*%\s*\)",
    "iee_pct": rf"Impuesto\s+electricidad\s+[0-9.,]+\s*€\s*x\s*{_N}\s*%",
}
_ISSUED = re.compile(r"Fecha\s+de\s+emisi[óo]n\s*:?\s*(\d\d/\d\d/\d{4})", re.IGNORECASE)
_CUPS = re.compile(r"C[óo]digo\s+CUPS\s*:\s*(ES[0-9A-Z]{18,20})\b")
_CONTRACT_END = re.compile(
    r"Fecha\s+final\s+de(?:l)?\s+contrato\s*:\s*(\d\d/\d\d/\d{4})", re.IGNORECASE
)
_PERIOD = re.compile(
    r"Per[íi]odo\s+(?:electricidad|gas)\s+del\s+(\S{10})\s+al\s+(\S{10})", re.IGNORECASE
)
_RELEVANT = re.compile(r"excedent|bater[íi]a|servicio|caldera|mantenimiento", re.IGNORECASE)


def parse_text(text: str) -> dict[str, Any]:
    """Importes del desglose a partir del texto de la factura."""
    values: dict[str, Any] = {}
    for key, pattern in PATTERNS.items():
        match = re.search(pattern, text, _FLAGS)
        number = _num(match.group(1).replace(" ", "")) if match else None
        values[key] = None if number is None else abs(number)

    compensated, charged = values["compensacion"], values["carga_bateria"]
    if values["valoracion"] is None and compensated is not None and charged is not None:
        values["valoracion"] = round(compensated + charged, 2)
    if charged is None and values["valoracion"] is not None and compensated is not None:
        # Si no sobra nada, la factura no trae la línea de carga.
        values["carga_bateria"] = round(values["valoracion"] - compensated, 2)
    if values["precio_kwh"] is None and values["energia"] and values["consumo_kwh"]:
        # Con dos precios en el mismo periodo, el precio medio.
        values["precio_kwh"] = round(values["energia"] / values["consumo_kwh"], 6)

    vat = None if values["iva_pct"] is None else 1 + values["iva_pct"] / 100
    taxes = None
    if vat and values["iee_pct"] is not None:
        taxes = vat * (1 + values["iee_pct"] / 100)
    values["servicios_iva"] = _times(values["servicios"], vat, 2)
    values["precio_final"] = _times(values["precio_kwh"], taxes, 6)
    # La compensación se resta antes de impuestos; el monedero, al final.
    compensated = _times(compensated, taxes, 2)
    values["ahorro_excedentes"] = (
        None if compensated is None else round(compensated + (values["carga_bateria"] or 0), 2)
    )

    cups = _CUPS.search(text)
    values["cups"] = cups.group(1) if cups else None
    contract_end = _CONTRACT_END.search(text)
    values["fin_contrato"] = iso_date(contract_end.group(1)) if contract_end else None
    issued = _ISSUED.search(text)
    values["emision"] = iso_date(issued.group(1)) if issued else None
    period = _PERIOD.search(text)
    values["desde"] = iso_date(period.group(1)) if period else None
    values["hasta"] = iso_date(period.group(2)) if period else None

    # Solo el formato de las líneas, con las cifras ocultas, para el diagnóstico.
    values["lineas"] = [
        re.sub(r"\d", "#", " ".join(line.split()))[:120]
        for line in text.splitlines()
        if _RELEVANT.search(line) and re.search(r"\d\s*(?:€|kWh)", line)
    ][:12]
    return values


def _times(value: float | None, factor: float | None, digits: int) -> float | None:
    return None if value is None or factor is None else round(value * factor, digits)


def parse_file(source: Path | BytesIO) -> dict[str, Any]:
    """Desglose de un PDF. Si no se puede leer, solo devuelve el tipo de error."""
    try:
        reader = PdfReader(source)
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception as err:  # noqa: BLE001 - pypdf falla de muchas formas distintas
        return {"version": PARSER_VERSION, "error": type(err).__name__}
    return {"version": PARSER_VERSION, **parse_text(text)}
