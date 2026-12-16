"""Cliente asíncrono y de solo lectura del Área de Clientes de Naturgy.

Las rutas, las cabeceras y los nombres de los campos proceden de naturgy-cli
(https://github.com/Jotis86/naturgy_cli, licencia MIT). Es una API sin documentar:
cualquier campo puede faltar y se trata como desconocido, nunca como cero.

Ningún error incluye datos enviados por el servidor ni por el usuario.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
from datetime import date, datetime
import re
import secrets
from typing import Any

import httpx

BASE_URL = "https://api.naturgy.com/ntgy-fua-e-fua/fua/api"
TIMEOUT = 45
PACING = 0.6
HISTORY_LIMIT = 100
HISTORY_MAX_PAGES = 20
PDF_HOSTS = ("naturgy.es", "naturgy.com", "cloudhub.io", "amazonaws.com")
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
ACTIVE_STATUSES = {"02", "03", "04", "05", "06", "07", "09", "17", "18", "22", "23"}


class NaturgyError(Exception):
    """Error base. El texto es fijo, apto para registros."""

    def __init__(self, reason: str, code: str | int | None = None) -> None:
        super().__init__(reason if code is None else f"{reason} ({code})")
        self.code = code


class NaturgyAuthError(NaturgyError):
    """Credenciales o sesión rechazadas."""


class NaturgyBlockedError(NaturgyError):
    """Demasiadas peticiones o protección contra robots."""


class NaturgyUnavailableError(NaturgyError):
    """Naturgy no responde o devuelve un error temporal."""


class NaturgyApiChangedError(NaturgyError):
    """La respuesta no tiene el formato esperado."""


class NaturgyClient:
    """Una sesión de lectura. Las peticiones van de una en una."""

    def __init__(self, http: httpx.AsyncClient, pacing: float = PACING) -> None:
        self._http = http
        self._pacing = pacing
        self._lock = asyncio.Lock()
        self._headers: dict[str, str] = {}
        self._doc_number: str | None = None
        self.shapes: dict[str, Any] = {}

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: Any = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        async with self._lock:
            await asyncio.sleep(self._pacing)
            try:
                response = await self._http.request(
                    method,
                    f"{BASE_URL}/{path}",
                    params=params,
                    json=json,
                    timeout=TIMEOUT,
                    headers={
                        "Accept": "application/json, text/plain, */*",
                        "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
                        "User-Agent": USER_AGENT,
                        # Sin este contexto de traza, la API responde 400.
                        "traceparent": (
                            f"00-{secrets.token_hex(16)}-{secrets.token_hex(8)}-01"
                        ),
                        **self._headers,
                        **(headers or {}),
                    },
                )
            except httpx.HTTPError as err:
                raise NaturgyUnavailableError("sin conexión con Naturgy") from err

        status = response.status_code
        if status == 401:
            raise NaturgyAuthError("sesión rechazada", status)
        if status in (403, 429):
            raise NaturgyBlockedError("petición bloqueada", status)
        if status >= 500:
            raise NaturgyUnavailableError("error del servidor", status)
        if status == 204:
            return None
        if not response.content:
            raise NaturgyBlockedError("respuesta vacía", status)
        try:
            data = response.json()
        except ValueError as err:
            if response.text[:200].lstrip().startswith("<"):
                raise NaturgyBlockedError("respuesta inesperada", status) from err
            raise NaturgyApiChangedError("respuesta sin JSON", status) from err

        if isinstance(data, dict):
            _check_result(_text(_dict(data.get("result")).get("codResult")))
            error = data.get("error")
            if isinstance(error, str) and error.strip():
                if "token" in error.lower():
                    raise NaturgyAuthError("sesión rechazada", status)
                raise NaturgyApiChangedError("error inesperado", status)
        if status >= 300:
            raise NaturgyApiChangedError("petición rechazada", status)
        return data

    async def login(self, nif: str, password: str) -> None:
        """Abre la sesión. Hace un solo intento, para no bloquear la cuenta."""
        user = normalize_user(nif)
        self._headers = {}
        self._http.cookies.clear()
        try:
            data = await self._request(
                "POST",
                "authentication",
                # La web también quita los espacios de la contraseña.
                json={"user": user, "password": password.replace(" ", "")},
            )
        except NaturgyApiChangedError as err:
            if err.code == 400:
                raise NaturgyAuthError("entrada rechazada", 400) from err
            raise
        data = _dict(data)
        auth = _dict(data.get("authResponse")) or data
        info = _dict(auth.get("user")) or _dict(data.get("user"))
        token = _text(auth.get("token")) or _text(data.get("token"))
        if not token:
            raise NaturgyApiChangedError("la entrada no devolvió una sesión")
        code = _text(info.get("clientCode")) or _text(info.get("docNumber")) or user
        self._doc_number = code
        self._headers = {
            "x-access-token": token,
            "x-user-role": _text(info.get("roleTypeId")) or "newcoClient",
            "x-trading-company": "newco",
            "x-language": "es",
            "x-origin": "AC",
            "x-client-code": code,
            "x-client-doc-number": code,
            "nif": code,
        }
        if id_token := _text(
            auth.get("idToken") or auth.get("id_token") or data.get("idToken")
        ):
            self._headers["x-id-token"] = id_token
        await self._load_identity()

    async def _load_identity(self) -> None:
        data = _dict(await self._request("GET", "authorization"))
        entry = _dict(next(iter(_list(data.get("authorization"))), None))
        account = _text(entry.get("accountid")) or _text(entry.get("accountId"))
        contact = _text(entry.get("contactid")) or _text(entry.get("contactId"))
        if not account:
            raise NaturgyApiChangedError("falta el identificador de cliente")
        self._headers["x-client-id"] = account
        if contact:
            self._headers["x-contact-id"] = contact
        info = _dict(await self._request("GET", "clients", params={"loginDate": "false"}))
        client = _dict(info.get("client")) or _dict(info.get("clientInfo"))
        if doc := _text(client.get("docNumber")) or _text(client.get("clientCode")):
            self._doc_number = doc
            self._headers["x-client-code"] = doc
            self._headers["nif"] = doc

    async def logout(self) -> None:
        """Cierra la sesión. Si falla, caduca sola."""
        token = self._headers.get("x-access-token")
        if not token:
            return
        try:
            await self._request("POST", "logout", json={"accessToken": token})
        except NaturgyError:
            pass
        finally:
            self._headers = {}

    async def supplies(self) -> list[dict[str, Any]]:
        """Viviendas y contratos."""
        data = await self._request("GET", "contractAccountsNew")
        self.shapes["contratos"] = shape(data)
        items = _find_list(
            data, "serviceAccountList", "serviceAccountListList", "contracts", "supplies"
        )
        if items is None:
            raise NaturgyApiChangedError("falta la lista de contratos")
        return name_supplies([parse_supply(i) for i in items if isinstance(i, dict)])

    async def invoices(self, supplies: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Facturas de todas las viviendas, la más reciente primero."""
        found: dict[str, dict[str, Any]] = {}
        for supply in supplies:
            for ref in supply["accounts"]:
                products = [p for p in supply["products"] if p["account"] == ref]
                data = await self._request(
                    "GET",
                    "invoices",
                    params={
                        "contractAccountId": ref,
                        "contractNumbers": ",".join(_unique(p["contract"] for p in products)),
                        "cups": ",".join(_unique(p["cups"] for p in products)),
                    },
                )
                self.shapes["facturas"] = shape(data)
                items = _find_list(
                    data, "InvoicesPDS", "invoicesPDS", "invoices", "Invoices", "invoiceList"
                )
                if items is None:
                    raise NaturgyApiChangedError("falta la lista de facturas")
                for item in items:
                    if isinstance(item, dict) and (invoice := parse_invoice(item, supply)):
                        found.setdefault(invoice["id"], invoice)
        return sorted(found.values(), key=lambda i: i["date"] or "", reverse=True)

    async def consumption(
        self, product: dict[str, Any], start: date, end: date
    ) -> list[dict[str, Any]]:
        """Consumo mensual de un contrato."""
        data = await self._request(
            "GET",
            "consumptions",
            params={
                "contractAccountId": "",
                "contractNumber": product["contract"],
                "period": "month",
                "startDate": start.strftime("%d/%m/%Y"),
                "endDate": end.strftime("%d/%m/%Y"),
                "productType": product["family"],
                "cups": product["cups"],
            },
        )
        self.shapes[f"consumo_{product['family']}"] = shape(data)
        return parse_consumption(data)

    async def battery(self) -> dict[str, Any]:
        """Saldo del monedero."""
        data = await self._request("GET", "balanceBattery")
        self.shapes["monedero"] = shape(data)
        return parse_battery(data)

    async def battery_movements(self) -> list[dict[str, Any]]:
        """Todos los movimientos del monedero."""
        movements: list[dict[str, Any]] = []
        for page in range(1, HISTORY_MAX_PAGES + 1):
            # Esta consulta se pagina con cabeceras, no con parámetros.
            data = await self._request(
                "GET",
                "historyBattery",
                headers={"page": str(page), "limit": str(HISTORY_LIMIT)},
            )
            if page == 1:
                self.shapes["movimientos"] = shape(data)
            if not isinstance(data, dict):
                raise NaturgyApiChangedError("movimientos del monedero no válidos")
            items = [i for i in _list(data.get("data")) if isinstance(i, dict)]
            movements.extend(parse_movement(i) for i in items)
            if not items or page >= (_num(data.get("totalPages")) or 0):
                break
        return movements

    async def invoice_pdf(self, document_id: str) -> bytes:
        """PDF de una factura."""
        data = await self._request(
            "GET",
            "pdfDocument",
            params={
                "pdfDocumentType": "invoice",
                "docNumber": self._doc_number,
                "documentId": document_id,
            },
        )
        value = data
        if isinstance(data, dict):
            keys = ("pdfDocument", "pdf", "document", "file")
            value = next((data[k] for k in keys if data.get(k)), None)
        if not isinstance(value, str):
            raise NaturgyApiChangedError("la respuesta no contiene el PDF")
        value = value.strip()
        if value.startswith("data:"):
            value = value.partition(",")[2]
        if value.startswith(("http://", "https://")):
            content = await self._download(value)
        else:
            try:
                content = base64.b64decode(value)
            except (binascii.Error, ValueError) as err:
                raise NaturgyApiChangedError("PDF no válido") from err
        if not content.lstrip().startswith(b"%PDF"):
            raise NaturgyApiChangedError("el documento no es un PDF")
        return content

    async def _download(self, url: str) -> bytes:
        # Sin las cabeceras de sesión, y solo desde dominios conocidos.
        try:
            parsed = httpx.URL(url)
        except httpx.InvalidURL as err:
            raise NaturgyApiChangedError("dirección de PDF no válida") from err
        if parsed.scheme != "https" or not any(
            parsed.host == d or parsed.host.endswith(f".{d}") for d in PDF_HOSTS
        ):
            raise NaturgyApiChangedError("dirección de PDF inesperada")
        try:
            response = await self._http.get(parsed, timeout=TIMEOUT)
            response.raise_for_status()
        except httpx.HTTPError as err:
            raise NaturgyUnavailableError("no se pudo descargar el PDF") from err
        return response.content


def _check_result(code: str | None) -> None:
    if code in (None, "0000"):
        return
    if code == "CG08":
        raise NaturgyBlockedError("demasiados intentos", code)
    if code.startswith(("CG", "PS")):
        raise NaturgyAuthError("entrada rechazada", code)
    raise NaturgyUnavailableError("Naturgy devolvió un error", code)


# --------------------------------------------------------------- interpretación


def normalize_user(value: str) -> str:
    """DNI/NIE como lo envía la web: sin espacios, puntos ni guiones."""
    return re.sub(r"[\s.\-]+", "", value or "").upper()


def parse_supply(raw: dict[str, Any]) -> dict[str, Any]:
    """Vivienda con sus cuentas de facturación y contratos."""
    accounts: list[str] = []
    aliases: list[str] = []
    products: list[dict[str, Any]] = []
    for account in _list(
        raw.get("billingAccountList")
        or raw.get("billingAccount")
        or raw.get("billingAccounts")
    ):
        if not isinstance(account, dict):
            continue
        ref_num = _text(account.get("refNum"))
        account_id = _text(account.get("billingAccountId"))
        aliases += [a for a in (ref_num, account_id) if a]
        ref = ref_num or account_id
        if ref:
            accounts.append(ref)
        products += [
            _parse_product(p, ref)
            for p in _list(account.get("products"))
            if isinstance(p, dict)
        ]
    address = raw.get("supplyAddress") or raw.get("address")
    parts = _dict(address)
    street = " ".join(
        t for t in (_text(parts.get(k)) for k in ("wayType", "way", "number")) if t
    )
    return {
        "id": _text(raw.get("serviceAccountId")) or (accounts[0] if accounts else "0"),
        "city": _text(parts.get("city")),
        "street": street or _text(parts.get("fullAddress")) or _text(address),
        "accounts": accounts,
        "aliases": aliases,
        "products": products,
    }


def _parse_product(raw: dict[str, Any], ref: str | None) -> dict[str, Any]:
    kind = _dict(raw.get("productType"))
    tech = _dict(raw.get("techData"))
    family = _text(kind.get("productTypeFamily")) or _text(tech.get("productTypeFamily"))
    status = _text(kind.get("productStatus")) or _text(raw.get("contractStatus"))
    active = raw.get("isActive")
    return {
        "contract": _text(raw.get("contractNumber")),
        "family": family.lower() if family else None,
        "active": _bool(active) if active is not None else status in ACTIVE_STATUSES,
        "cups": _text(tech.get("cups")),
        "end": iso_date(raw.get("endDate")),
        "account": ref,
    }


def name_supplies(supplies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Nombre legible: la localidad, o la calle si se repite."""
    cities = [s["city"] for s in supplies]
    for index, supply in enumerate(supplies, 1):
        city = supply["city"]
        if city and cities.count(city) == 1:
            supply["name"] = city.title()
        else:
            supply["name"] = (supply["street"] or f"Vivienda {index}").title()
    return supplies


def parse_invoice(raw: dict[str, Any], supply: dict[str, Any]) -> dict[str, Any] | None:
    """Factura, o None si no tiene identificador."""
    invoice_id = _text(raw.get("invoiceId"))
    if not invoice_id:
        return None
    families = {p["contract"]: p["family"] for p in supply["products"] if p["contract"]}
    relations = [_dict(r) for r in _list(raw.get("productInvoiceRelationList"))]
    contracts = [_text(r.get("contractNumber")) for r in relations]
    contracts.append(_text(raw.get("contractNumber")))
    family = next(
        (f for f in (_text(r.get("productFamilyId")) for r in relations) if f), None
    ) or next((families[c] for c in contracts if families.get(c)), None)
    if not family:
        known = {f for f in families.values() if f}
        family = known.pop() if len(known) == 1 else None
    return {
        "id": invoice_id,
        "supply": supply["id"],
        "family": family.lower() if family else None,
        "date": iso_date(raw.get("issuedDate") or raw.get("billingDate")),
        "start": iso_date(
            raw.get("periodFrom") or raw.get("periodStart") or raw.get("startDate")
        ),
        "end": iso_date(raw.get("periodEnd") or raw.get("endDate")),
        "amount": _num(raw.get("amount")),
        "pending": _num(raw.get("pendingAmount")),
        "type": _text(raw.get("type")),
        "status": _text(raw.get("status")),
        "document": _text(raw.get("documentType")),
        "pdf": _text(raw.get("pdfDocumentId")) or _text(raw.get("pdfDocumentID")),
    }


def parse_consumption(data: Any) -> list[dict[str, Any]]:
    """Serie de consumo, del más antiguo al más reciente."""
    keys = ("consumptionValues", "consumptionValueList", "values")
    values = _find_list(data, *keys)
    if values is None and isinstance(data, dict):
        values = _find_list(data.get("consumptions"), *keys)
    if values is None:
        raise NaturgyApiChangedError("falta la serie de consumo")
    series = []
    for item in (x for v in values for x in (v if isinstance(v, list) else [v])):
        if not isinstance(item, dict):
            continue
        when = iso_date(item.get("date") or item.get("readingDate"))
        total = _num(item.get("valueTotal"))
        if when and total is not None:
            periods = [_num(item.get(k)) for k in ("valuePoint", "valuePlain", "valueValley")]
            if periods == [None, None, None]:
                # En otras cuentas llegan como P1 a P3. Solo valen si suman el total.
                found = [_num(item.get(k)) for k in ("P1", "P2", "P3")]
                if None not in found and total and abs(sum(found) - total) <= 1:
                    periods = found
            peak, flat, valley = periods
            series.append(
                {"date": when, "total": total, "punta": peak, "llano": flat, "valle": valley}
            )
    return sorted(series, key=lambda s: s["date"])


def parse_battery(data: Any) -> dict[str, Any]:
    """Saldo en euros y si el descuento es automático."""
    if not isinstance(data, dict):
        raise NaturgyApiChangedError("saldo del monedero no válido")
    balance = _num(data.get("current_total"))
    if balance is None:
        totals = [_num(v.get("total")) for v in data.values() if isinstance(v, dict)]
        known = [t for t in totals if t is not None]
        balance = round(sum(known), 2) if known else None
    return {"balance": balance, "automatic": _bool(data.get("is_automatic"))}


def parse_movement(raw: dict[str, Any]) -> dict[str, Any]:
    """Movimiento del monedero."""
    concept = _text(raw.get("concept"))
    return {
        "concept": concept,
        "kind": movement_kind(concept),
        "amount": _num(raw.get("quantity")),
        "invoice": _text(raw.get("factnum")),
        "contract": _text(raw.get("vkont")),
        "supply": _text(raw.get("supply")),
        "date": iso_date(raw.get("accounting_date") or raw.get("created_at")),
    }


def movement_kind(concept: str | None) -> str | None:
    """Tipo de movimiento según su texto. None si no se reconoce."""
    text = (concept or "").casefold()
    for kind, pattern in (
        ("caducado", r"caduc"),
        ("ajuste", r"rectific"),
        ("descuento", r"gasto|descarg|descuent|\bconsum"),
        ("abono", r"nuevo saldo|excedent|abono|\bcargas?\b|recarg"),
    ):
        if re.search(pattern, text):
            return kind
    return None


def shape(value: Any, level: int = 0) -> Any:
    """Nombres de campos y tipos, sin ningún valor. Para el diagnóstico."""
    if isinstance(value, dict):
        if level >= 8:
            return "dict"
        return {
            re.sub(r"\S*\d{5,}\S*", "<id>", str(k)): shape(v, level + 1)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [shape(value[0], level + 1), f"x{len(value)}"] if value else []
    return type(value).__name__


def iso_date(value: Any) -> str | None:
    """Fecha en formato AAAA-MM-DD, o None si no se entiende."""
    text = (_text(value) or "")[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d", "%d-%m-%Y", "%Y-%m", "%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _find_list(data: Any, *keys: str) -> list[Any] | None:
    if isinstance(data, list):
        return data
    for key in keys:
        if isinstance(found := _dict(data).get(key), list):
            return found
    return None


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _unique(values: Any) -> list[str]:
    return list(dict.fromkeys(v for v in values if v))


def _text(value: Any) -> str | None:
    if value is None or isinstance(value, (dict, list)):
        return None
    return str(value).strip() or None


def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if "," in text:
        # El último separador es el decimal: 1.234,56 o 1,234.56
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def _bool(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().casefold() in {"true", "1", "si", "sí", "yes"}
    return bool(value)
