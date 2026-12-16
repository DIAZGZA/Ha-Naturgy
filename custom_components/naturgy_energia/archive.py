"""Base de datos SQLite con el histórico. Lo que Naturgy deja de mostrar se conserva."""

from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from typing import Any

SCHEMA_VERSION = 1
SCHEMA = """
CREATE TABLE IF NOT EXISTS viviendas (
    cuenta TEXT, id TEXT, nombre TEXT, datos TEXT, PRIMARY KEY (cuenta, id));
CREATE TABLE IF NOT EXISTS facturas (
    cuenta TEXT, id TEXT, vivienda TEXT, servicio TEXT, fecha TEXT, importe REAL,
    datos TEXT, desglose TEXT, PRIMARY KEY (cuenta, id));
CREATE TABLE IF NOT EXISTS consumo (
    cuenta TEXT, serie TEXT, fecha TEXT, kwh REAL, punta REAL, llano REAL, valle REAL,
    PRIMARY KEY (cuenta, serie, fecha));
CREATE TABLE IF NOT EXISTS movimientos (
    cuenta TEXT, fecha TEXT, tipo TEXT, importe REAL, datos TEXT);
CREATE TABLE IF NOT EXISTS saldos (
    cuenta TEXT, fecha TEXT, saldo REAL, PRIMARY KEY (cuenta, fecha));
"""


class Archive:
    """Acceso a la base de datos. Sus métodos bloquean: van en un hilo aparte."""

    def __init__(self, path: Path, account: str) -> None:
        """Cada cuenta de Naturgy tiene sus propias filas."""
        self._path = path
        self._account = account

    def _connect(self) -> sqlite3.Connection:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self._path, timeout=10)
        try:
            found = db.execute("PRAGMA user_version").fetchone()[0]
            if found > SCHEMA_VERSION:
                raise sqlite3.DatabaseError("la creó una versión más nueva")
            if found < SCHEMA_VERSION:  # Al leer no se toca el archivo.
                db.executescript(SCHEMA)
                db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        except sqlite3.Error:
            db.close()
            raise
        return db

    def create(self, data: dict[str, Any]) -> None:
        """Estrena la base de datos con lo ya leído, si todavía no existe."""
        if not self._path.exists():
            self.save(data)

    def load(self) -> dict[str, Any]:
        """Todo lo guardado de la cuenta."""
        with closing(self._connect()) as db:

            def rows(query: str) -> list[tuple[Any, ...]]:
                return db.execute(query, (self._account,)).fetchall()

            invoices = rows("SELECT id, datos, desglose FROM facturas WHERE cuenta = ?")
            series: dict[str, list[dict[str, Any]]] = {}
            for key, when, total, peak, flat, valley in rows(
                "SELECT serie, fecha, kwh, punta, llano, valle FROM consumo"
                " WHERE cuenta = ? ORDER BY fecha"
            ):
                series.setdefault(key, []).append(
                    {"date": when, "total": total, "punta": peak, "llano": flat, "valle": valley}
                )
            homes = rows("SELECT datos FROM viviendas WHERE cuenta = ? ORDER BY rowid")
            movements = rows("SELECT datos FROM movimientos WHERE cuenta = ? ORDER BY rowid")
            return {
                "viviendas": [json.loads(r[0]) for r in homes],
                "facturas": [json.loads(r[1]) for r in invoices],
                "detalle": {r[0]: json.loads(r[2]) for r in invoices if r[2]},
                "consumo": series,
                "movimientos": [json.loads(r[0]) for r in movements],
            }

    def save(self, data: dict[str, Any]) -> None:
        """Guarda los datos, ya unidos a los anteriores, en una sola transacción."""
        account = self._account
        details = data["detalle"]

        def text(value: Any) -> str:
            return json.dumps(value, ensure_ascii=False)

        with closing(self._connect()) as db, db:
            db.executemany(
                "INSERT INTO viviendas VALUES (?, ?, ?, ?) ON CONFLICT DO UPDATE"
                " SET nombre = excluded.nombre, datos = excluded.datos",
                [(account, s["id"], s["name"], text(s)) for s in data["viviendas"]],
            )
            db.executemany(
                "INSERT OR REPLACE INTO facturas VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        account,
                        f["id"],
                        f["supply"],
                        f["family"],
                        f["date"],
                        f["amount"],
                        text(f),
                        text(details[f["id"]]) if f["id"] in details else None,
                    )
                    for f in data["facturas"] or []
                ],
            )
            db.executemany(
                "INSERT OR REPLACE INTO consumo VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (account, key, m["date"], m["total"], m["punta"], m["llano"], m["valle"])
                    for key, series in data["consumo"].items()
                    for m in series or []
                ],
            )
            if data["movimientos"] is not None:
                db.execute("DELETE FROM movimientos WHERE cuenta = ?", (account,))
                db.executemany(
                    "INSERT INTO movimientos VALUES (?, ?, ?, ?, ?)",
                    [
                        (account, m["date"], m["kind"], m["amount"], text(m))
                        for m in data["movimientos"]
                    ],
                )
            balance = (data["monedero"] or {}).get("balance")
            if balance is not None:
                db.execute(
                    "INSERT OR REPLACE INTO saldos VALUES (?, ?, ?)",
                    (account, data["updated"][:10], balance),
                )


def merge_supplies(
    saved: list[dict[str, Any]], fresh: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Añade las viviendas que Naturgy ya no muestra, con sus contratos de baja."""
    known = {s["id"] for s in fresh}
    gone = [
        {**s, "products": [{**p, "active": False} for p in s["products"]]}
        for s in saved
        if s["id"] not in known
    ]
    return fresh + gone


def merge_invoices(
    saved: list[dict[str, Any]], fresh: list[dict[str, Any]] | None
) -> list[dict[str, Any]] | None:
    """Une las facturas por su número, la más reciente primero."""
    if fresh is None and not saved:
        return None
    merged = {f["id"]: f for f in [*saved, *(fresh or [])]}
    return sorted(merged.values(), key=lambda f: f["date"] or "", reverse=True)


def merge_series(
    saved: list[dict[str, Any]], fresh: list[dict[str, Any]] | None
) -> list[dict[str, Any]] | None:
    """Une los meses de consumo. Si un mes se repite, vale el último dato leído."""
    if fresh is None and not saved:
        return None
    merged = {m["date"]: m for m in [*saved, *(fresh or [])]}
    return [merged[when] for when in sorted(merged)]


def merge_movements(
    saved: list[dict[str, Any]], fresh: list[dict[str, Any]] | None
) -> list[dict[str, Any]] | None:
    """Conserva los movimientos anteriores al más antiguo que muestra Naturgy.

    No tienen número propio: unirlos uno a uno podría contar dos veces el mismo.
    """
    if not fresh:
        return saved or fresh
    oldest = min((m["date"] for m in fresh if m["date"]), default=None)
    if oldest is None:
        return fresh
    return fresh + [m for m in saved if m["date"] and m["date"] < oldest]
