"""Cálculos sobre los datos leídos. None significa "no se sabe", no cero."""

from __future__ import annotations

from typing import Any


def family_invoices(
    data: dict[str, Any], supply_id: str, family: str
) -> list[dict[str, Any]] | None:
    """Facturas de una vivienda y un servicio, la más reciente primero."""
    if data["facturas"] is None:
        return None
    return [
        f for f in data["facturas"] if f["supply"] == supply_id and f["family"] == family
    ]


def year_total(invoices: list[dict[str, Any]] | None, year: int) -> float | None:
    """Importe facturado en un año."""
    if invoices is None:
        return None
    return round(
        sum(f["amount"] or 0 for f in invoices if (f["date"] or "").startswith(str(year))),
        2,
    )


def detail_total(
    data: dict[str, Any], supply_id: str, field: str, year: int | None = None
) -> float | None:
    """Suma de una línea del desglose en las facturas ya leídas de una vivienda."""
    values = [
        value
        for f in data["facturas"] or []
        if f["supply"] == supply_id
        and (year is None or (f["date"] or "").startswith(str(year)))
        and (value := data["detalle"].get(f["id"], {}).get(field)) is not None
    ]
    return round(sum(values), 2) if values else None


def movement_supply(data: dict[str, Any], movement: dict[str, Any]) -> str | None:
    """Vivienda a la que se aplicó un movimiento del monedero."""
    for invoice in data["facturas"] or []:
        if movement["invoice"] and _same(invoice["id"], movement["invoice"]):
            return invoice["supply"]
    wanted = [v for v in (movement["contract"], movement["supply"]) if v]
    for supply in data["viviendas"]:
        ids = [supply["id"], *supply["aliases"]]
        ids += [x for p in supply["products"] for x in (p["contract"], p["cups"]) if x]
        if any(_same(i, v) for i in ids for v in wanted):
            return supply["id"]
    return None


def wallet_total(
    data: dict[str, Any],
    kind: str,
    supply_id: str | None = None,
    year: int | None = None,
) -> float | None:
    """Suma de los movimientos de un tipo, siempre en positivo."""
    if data["movimientos"] is None:
        return None
    total = 0.0
    for movement in data["movimientos"]:
        if movement["kind"] != kind or movement["amount"] is None:
            continue
        if year and not (movement["date"] or "").startswith(str(year)):
            continue
        if supply_id and movement_supply(data, movement) != supply_id:
            continue
        total += abs(movement["amount"])
    return round(total, 2)


def _same(left: str, right: str) -> bool:
    # Naturgy rellena con ceros a la izquierda en unos sitios y en otros no.
    return left.lstrip("0") == right.lstrip("0")
