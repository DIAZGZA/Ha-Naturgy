"""Pruebas con un Naturgy simulado. Todos los datos son inventados."""

import base64
from datetime import date, timedelta
import json
from pathlib import Path
import sqlite3
import time
from unittest.mock import patch

import httpx
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_mock_service,
)

from custom_components.naturgy_energia import api, energy
from custom_components.naturgy_energia.backup import (
    async_post_backup,
    async_pre_backup,
)
from custom_components.naturgy_energia.const import DOMAIN
from custom_components.naturgy_energia.coordinator import data_store
from custom_components.naturgy_energia.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.naturgy_energia.invoice_pdf import parse_text
from custom_components.naturgy_energia.secret import async_decrypt, key_store
from homeassistant.components.backup.config import ScheduleRecurrence
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

YEAR = dt_util.utcnow().year
SOLAR = [
    "Consumo electricidad 90,00 kWh x 0,120000 €/kWh 10,80 €",
    "Valoración excedentes -300,00 kWh x 0,060000 €/kWh -18,00 €",
    "Subtotal Compensación Excedentes -10,80 €",
    "Importe a cargar en la Batería Virtual 7,20 €",
    "Impuesto electricidad 10,00 € x 5,000000 % 0,50 €",
    "IVA (20%) 10,00 € x 20% 2,00 €",
    "Total a pagar 5,00 €",
    "Fecha final de contrato: 22/08/2031",
]
BOILER = ["Total consumo 1.200,5 kWh", "Uso Batería Virtual -20,00 €", "Servicios 10,00 €", "IVA (21%) 10,00 € x 21% 2,10 €"]


def make_pdf(lines):
    """PDF mínimo con una línea de texto por renglón."""
    text = " T* ".join(f"({line}) Tj" for line in lines)
    stream = f"BT /F1 10 Tf 14 TL 40 700 Td {text} ET".encode("cp1252")
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R"
        b"/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj%s\nendobj\n" % (number, body)
    start = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n"
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % start


PDFS = {"docF1": make_pdf(["Total a pagar 50,50 €"]), "docF2": make_pdf(BOILER), "docF3": make_pdf(SOLAR)}
CREDENTIALS = {"username": "12345678Z", "password": "secreta"}
COMPONENT = Path(api.__file__).parent


def product(family, number):
    return {
        "contractNumber": number,
        "isActive": True,
        "productType": {"productTypeFamily": family},
        "techData": {"cups": f"ES00{number}"},
        "endDate": "2030-01-31" if number == "12" else None,
    }


def invoice(number, family, contract, amount):
    return {
        "invoiceId": number,
        "issuedDate": f"{YEAR}-01-03",
        "billingDate": f"{YEAR - 1}-12-30",
        "amount": amount,
        "pdfDocumentId": f"doc{number}",
        "productInvoiceRelationList": [
            {"contractNumber": contract, "productFamilyId": family}
        ],
    }


class FakeNaturgy:
    """Servidor simulado."""

    def __init__(self):
        self.calls = []
        self.override = {}
        self.password = "secreta"

    def __call__(self, request):
        path = request.url.path.rpartition("/")[2]
        self.calls.append(path)
        assert str(request.url).startswith(api.BASE_URL)
        if path in self.override:
            answer = self.override[path]
            return answer(request) if callable(answer) else answer
        if path == "authentication":
            if json.loads(request.content)["password"] != self.password:
                return httpx.Response(200, json={"result": {"codResult": "PS04"}})
            return httpx.Response(
                200, json={"authResponse": {"token": "tok", "user": {"clientCode": "1Z"}}}
            )
        assert request.headers["x-access-token"] == "tok"
        home = request.url.params.get("contractAccountId")
        page = request.headers.get("page")
        answers = {
            "logout": {},
            "authorization": {"authorization": [{"accountid": "A", "contactid": "C"}]},
            "clients": {"client": {"docNumber": "12345678Z"}},
            "contractAccountsNew": {
                "serviceAccountList": [
                    {
                        "serviceAccountId": "S1",
                        "supplyAddress": {"city": "TERUEL", "way": "CALLE SECRETA"},
                        "billingAccountList": [
                            {
                                "refNum": "0001111111",
                                "products": [product("luz", "11"), product("gas", "12")],
                            }
                        ],
                    },
                    {
                        "serviceAccountId": "S2",
                        "supplyAddress": {"city": "HUESCA"},
                        "billingAccountList": [
                            {"refNum": "0002222222", "products": [product("luz", "21")]}
                        ],
                    },
                ]
            },
            "invoices": {
                "InvoicesPDS": [invoice("F1", "luz", "11", 50.5), invoice("F2", "gas", "12", "80,25")]
                if home == "0001111111"
                else [invoice("F3", "luz", "21", 5)]
            },
            "consumptions": {
                "consumptionValues": [
                    {"date": f"{YEAR}-01-01", "valueTotal": 120, "valueValley": 60},
                    {"date": f"{YEAR - 1}-12-01", "valueTotal": 100},
                ]
            },
            "balanceBattery": {
                "nif": "12345678Z",
                "current_total": "33.40",
                "is_automatic": True,
            },
            "historyBattery": {
                "totalPages": 2,
                "data": [
                    {"concept": "Excedentes autoconsumo", "quantity": 60, "vkont": "2222222",
                     "accounting_date": f"{YEAR}-01-05"},
                    {"concept": "Gasto en factura 123456", "quantity": -20, "factnum": "F2",
                     "accounting_date": f"{YEAR}-01-06"},
                ]
                if page == "1"
                else [
                    {"concept": "Descarga", "quantity": -6.6, "vkont": "2222222",
                     "accounting_date": f"{YEAR - 1}-12-06"},
                ],
            },
            "pdfDocument": {
                "pdfDocument": base64.b64encode(
                    PDFS.get(request.url.params.get("documentId"), b"")
                ).decode()
            },
        }
        return httpx.Response(200, json=answers[path])


@pytest.fixture(autouse=True)
def _custom(enable_custom_integrations):
    """Permite cargar la integración."""


@pytest.fixture
def naturgy(hass, tmp_path):
    """Simula Naturgy y guarda los PDF en una carpeta temporal."""
    server = FakeNaturgy()

    def client(*args, **kwargs):
        return httpx.AsyncClient(transport=httpx.MockTransport(server))

    module = "custom_components.naturgy_energia"
    original = api.NaturgyClient.__init__
    with (
        patch(f"{module}.coordinator.create_async_httpx_client", client),
        patch(f"{module}.config_flow.create_async_httpx_client", client),
        patch.object(
            api.NaturgyClient, "__init__", lambda self, http: original(self, http, pacing=0)
        ),
        patch.object(hass.config, "path", lambda *p: str(tmp_path.joinpath(*p))),
    ):
        server.folder = tmp_path / "naturgy_facturas"
        yield server


async def setup(hass, **kwargs):
    entry = MockConfigEntry(domain=DOMAIN, data=CREDENTIALS, **kwargs)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


def value(hass, entry, key, supply=""):
    unique = "_".join(p for p in (entry.entry_id, supply, key) if p)
    entity = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, unique)
    assert entity, unique
    return hass.states.get(entity)


async def press(hass, entry):
    entity = er.async_get(hass).async_get_entity_id(
        "button", DOMAIN, f"{entry.entry_id}_refresh"
    )
    await hass.services.async_call("button", "press", {"entity_id": entity}, blocking=True)


async def test_values(hass, naturgy):
    entry = await setup(hass)
    assert entry.state is ConfigEntryState.LOADED
    assert float(value(hass, entry, "luz_last_invoice", "S1").state) == 50.5
    assert float(value(hass, entry, "gas_last_invoice", "S1").state) == 80.25
    assert float(value(hass, entry, "luz_year_invoiced", "S2").state) == 5
    consumption = value(hass, entry, "luz_last_consumption", "S1")
    assert float(consumption.state) == 120
    assert len(consumption.attributes["meses"]) == 2
    balance = value(hass, entry, "wallet_balance")
    assert float(balance.state) == 33.4
    assert balance.attributes["movimientos"][0]["vivienda"] == "Teruel"
    assert float(value(hass, entry, "wallet_added_total").state) == 60
    assert float(value(hass, entry, "wallet_discounted_total").state) == 26.6
    assert float(value(hass, entry, "wallet_used_total", "S1").state) == 20
    assert float(value(hass, entry, "wallet_used_total", "S2").state) == 6.6
    assert float(value(hass, entry, "wallet_used_year", "S2").state) == 0
    names = [s.name for s in hass.states.async_all("sensor")]
    assert len(names) == len(set(names)) == 5 + 11 + 5 + 6
    assert naturgy.calls[-1] == "logout"
    assert {p.parent.name for p in naturgy.folder.rglob("*.pdf")} == {
        "luz", "gas",
    }


async def test_invoice_breakdown(hass, naturgy):
    entry = await setup(hass)
    for key, expected in {
        "excedentes_kwh": 300, "valoracion": 18, "compensacion": 10.8, "carga_bateria": 7.2,
        # 10,80 x 1,05 x 1,20 + 7,20
        "ahorro_excedentes": 20.81,
    }.items():
        assert float(value(hass, entry, f"{key}_year", "S2").state) == expected
    assert float(value(hass, entry, "servicios_iva_year", "S1").state) == 12.1
    row = value(hass, entry, "gas_last_invoice", "S1").attributes["facturas"][0]
    assert (row["uso_bateria"], row["consumo_kwh"], row["valoracion"]) == (20, 1200.5, None)
    details = (await async_get_config_entry_diagnostics(hass, entry))["desglose_pdf"]
    assert details["vivienda_2_luz"]["cuadran"] == {"si": 1}
    assert "Importe a cargar en la Batería Virtual #,## €" in details["vivienda_2_luz"]["lineas_ultima"]


async def test_contract_details(hass, naturgy):
    entry = await setup(hass)
    solar = value(hass, entry, "luz_contract_end", "S2")
    assert (solar.state, solar.attributes["cups"]) == ("2031-08-22", "ES0021")
    assert (solar.attributes["servicio"], solar.attributes["vivienda"]) == ("Luz", "Huesca")
    assert value(hass, entry, "gas_contract_end", "S1").state == "2030-01-31"
    assert value(hass, entry, "luz_contract_end", "S1").state == "unknown"


async def test_contract_notice(hass, naturgy, freezer):
    """Avisa una vez, dos meses antes, también si ese día estaba apagado."""
    await setup(hass)
    blueprint = "ha_naturgy/aviso_fin_contrato.yaml"
    source = COMPONENT.parents[1] / "blueprints/automation" / blueprint
    target = Path(hass.config.path("blueprints/automation")) / blueprint
    target.parent.mkdir(parents=True)
    target.write_text(source.read_text("utf8"), "utf8")
    config = {"automation": {"use_blueprint": {"path": blueprint, "input": {}}}}
    assert await async_setup_component(hass, "automation", config)
    await hass.async_block_till_done()
    assert hass.states.async_entity_ids("automation")
    calls = async_mock_service(hass, "persistent_notification", "create")

    async def run(text):
        freezer.move_to(f"{text} 18:00:00+00:00")
        await hass.services.async_call(
            "automation",
            "trigger",
            {"entity_id": hass.states.async_entity_ids("automation"), "skip_condition": False},
            blocking=True,
        )
        await hass.async_block_till_done()
        return len(calls)

    # El gas termina el 31/01/2030: el aviso toca el 30/11/2029.
    assert await run("2029-11-29") == 0
    assert await run("2029-11-30") == 1
    assert calls[0].data["message"].splitlines()[:4] == [
        "📄 Gas de Teruel",
        "🔌 CUPS: ES0012",
        "📅 Termina el 31/01/2030",
        "⏳ Días restantes: 62",
    ]
    assert await run("2029-12-01") == 1
    # La luz termina el 22/08/2031. El 22/06 estaba apagado: avisa el 25/06.
    assert await run("2031-06-21") == 1
    assert await run("2031-06-25") == 2
    assert "Luz de Huesca" in calls[1].data["message"]
    assert "Gas" not in calls[1].data["message"]
    assert await run("2031-07-25") == 2
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "all"}, blocking=True
    )


@pytest.mark.parametrize("enabled", [True, False])
async def test_contract_notice_channels(hass, naturgy, enabled):
    """Cada interruptor activa su canal, y ejecutarla a mano envía una prueba."""
    await setup(hass)
    blueprint = "ha_naturgy/aviso_fin_contrato.yaml"
    source = COMPONENT.parents[1] / "blueprints/automation" / blueprint
    target = Path(hass.config.path("blueprints/automation")) / blueprint
    target.parent.mkdir(parents=True)
    target.write_text(source.read_text("utf8"), "utf8")
    phone = MockConfigEntry(domain="mobile_app")
    phone.add_to_hass(hass)
    devices = [
        dr.async_get(hass).async_get_or_create(
            config_entry_id=phone.entry_id, identifiers={("mobile_app", name)}, name=name
        )
        for name in ("Mi iPhone", "Viejo")
    ]
    er.async_get(hass).async_get_or_create(
        "notify", "mobile_app", "x", suggested_object_id="mi_iphone", device_id=devices[0].id
    )
    inputs = {
        "push_activo": enabled, "moviles": [d.id for d in devices],
        "whatsapp_activo": enabled, "whatsapp_numeros": "+34 600 000 000, 34600000001",
        "correo_activo": enabled, "correos": ["notify.yo_ejemplo"],
    }
    config = {"automation": {"use_blueprint": {"path": blueprint, "input": inputs}}}
    assert await async_setup_component(hass, "automation", config)
    await hass.async_block_till_done()
    always = async_mock_service(hass, "persistent_notification", "create")
    sent = async_mock_service(hass, "notify", "send_message")
    old_phone = async_mock_service(hass, "notify", "mobile_app_viejo")
    # WhatsApp no está instalado la primera vez: los demás canales avisan igual.
    for number in (1, 2):
        if number == 2:
            whatsapp = async_mock_service(hass, "whatsapp", "send_message")
        await hass.services.async_call(
            "automation", "trigger",
            {"entity_id": hass.states.async_entity_ids("automation")}, blocking=True,
        )
        await hass.async_block_till_done()
        assert len(always) == number
        assert len(old_phone) == number * enabled
        assert sorted(str(c.data["entity_id"]) for c in sent) == sorted(
            ["['notify.mi_iphone']", "['notify.yo_ejemplo']"] * number * enabled
        )
    assert always[0].data["title"] == "✅ Prueba del aviso de Naturgy"
    assert len(whatsapp) == enabled
    if enabled:
        assert whatsapp[0].data["target"] == ["34600000000", "34600000001"]
        assert whatsapp[0].data["message"].startswith("*✅ Prueba del aviso de Naturgy*\n\n")
        assert "Este canal funciona" in sent[0].data["message"]
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "all"}, blocking=True
    )


async def test_broken_pdf_does_not_break_the_reading(hass, naturgy):
    with patch.dict(PDFS, {"docF3": b"%PDF-1.4 roto"}):
        entry = await setup(hass)
    assert float(value(hass, entry, "luz_last_invoice", "S2").state) == 5
    assert "error" in entry.runtime_data.data["detalle"]["F3"]


def test_breakdown_without_price_column():
    parsed = parse_text("Valoración excedentes -300 kWh\nSubtotal Compensación Excedentes -10,80 €\n"
                        "Importe a cargar en la Batería Virtual 7,20 €")
    assert (parsed["excedentes_kwh"], parsed["valoracion"]) == (300, 18)
    assert parse_text("")["valoracion"] is None
    contract = parse_text("Código CUPS: ES9999000011112222AB\nFecha final de contrato: 01/02/2030")
    assert (contract["cups"], contract["fin_contrato"]) == ("ES9999000011112222AB", "2030-02-01")


def test_real_layouts():
    """Mismo formato que las facturas reales, con importes inventados."""
    no_charge = parse_text(
        "Período electricidad del 01/11/2025 al 30/11/2025\n"
        "Valoración excedentes -100 kWh x 0,060000 €/kWh -6,00 €\n"
        "Subtotal Compensación Excedentes -6,00 €"
    )
    assert no_charge["carga_bateria"] == 0
    assert (no_charge["desde"], no_charge["hasta"]) == ("2025-11-01", "2025-11-30")

    two_prices = parse_text(
        "Del 01/07/2025 al 12/07/2025 50 kWh x 0,100000 €/kWh 5,00 €\n"
        "Del 13/07/2025 al 31/07/2025 50 kWh x 0,200000 €/kWh 10,00 €\n"
        "Subtotal Energía Demandada 15,00 €\n"
        "Valoración excedentes -500 kWh x 0,060000 €/kWh -30,00 €\n"
        "Importe a cargar en la Batería Virtual 15,00 €\n"
        "Subtotal Compensación Excedentes -15,00 €\nTotal consumo 100 kWh"
    )
    assert two_prices["precio_kwh"] == 0.15
    assert two_prices["valoracion"] == two_prices["compensacion"] + two_prices["carga_bateria"]

    services = parse_text(
        "electricidad y servicios.\nElectricidad 40,00 €\nServicios 10,00 €\n"
        "Uso Batería\nVirtual -2,50 €\nServicios\nServigas\n"
        "Del 01/01/2025 al 31/01/2025 1 mes x 10,00 €/mes 10,00 €\nTotal servicios 10,00 €"
    )
    assert (services["servicios"], services["uso_bateria"]) == (10, 2.5)
    assert services["valoracion"] is None
    assert services["carga_bateria"] is None


async def test_restart_uses_saved_data(hass, naturgy):
    entry = await setup(hass)
    naturgy.calls.clear()
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert naturgy.calls == []
    assert float(value(hass, entry, "wallet_balance").state) == 33.4
    assert entry.runtime_data.update_interval > timedelta(days=29)


async def test_section_failure_is_unknown_not_zero(hass, naturgy):
    naturgy.override["historyBattery"] = httpx.Response(403)
    naturgy.override["invoices"] = httpx.Response(200, json={"otro": 1})
    entry = await setup(hass)
    assert value(hass, entry, "wallet_discounted_total").state == "unknown"
    assert value(hass, entry, "luz_year_invoiced", "S1").state == "unknown"
    assert float(value(hass, entry, "wallet_balance").state) == 33.4
    assert set(entry.runtime_data.data["problemas"]) == {"movimientos", "facturas"}


async def test_outage_keeps_data_then_expires(hass, naturgy, freezer):
    entry = await setup(hass)
    naturgy.override["authentication"] = httpx.Response(503)
    freezer.tick(timedelta(days=1))
    await press(hass, entry)
    assert float(value(hass, entry, "wallet_balance").state) == 33.4
    freezer.tick(timedelta(days=37))
    await press(hass, entry)
    assert value(hass, entry, "wallet_balance").state == "unavailable"


async def test_first_read_failure_recovers(hass, naturgy, freezer):
    naturgy.override["authentication"] = httpx.Response(503)
    entry = await setup(hass)
    assert naturgy.calls.count("authentication") == 1
    assert value(hass, entry, "wallet_balance").state == "unavailable"
    naturgy.override.clear()
    freezer.tick(timedelta(hours=1))
    await press(hass, entry)
    await hass.async_block_till_done()
    assert float(value(hass, entry, "luz_last_invoice", "S1").state) == 50.5


async def test_button_is_limited(hass, naturgy):
    entry = await setup(hass)
    with pytest.raises(HomeAssistantError):
        await press(hass, entry)
    assert naturgy.calls.count("authentication") == 1


async def test_wrong_password_asks_once_and_recovers(hass, naturgy):
    naturgy.password = "nueva"
    entry = await setup(hass)
    assert naturgy.calls == ["authentication"]
    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == ["reauth"]
    flow = flows[0]["flow_id"]
    configure = hass.config_entries.flow.async_configure
    assert (await configure(flow, {"password": "mal"}))["errors"] == {"base": "invalid_auth"}
    assert (await configure(flow, {"password": "nueva"}))["reason"] == "reauth_successful"
    await hass.async_block_till_done(wait_background_tasks=True)
    assert float(value(hass, entry, "wallet_balance").state) == 33.4


async def test_config_and_options_flow(hass, naturgy):
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": "user"})
    bad = {"username": "12.345.678-z", "password": "mal"}
    result = await flow.async_configure(result["flow_id"], bad)
    assert result["errors"] == {"base": "invalid_auth"}
    naturgy.override["authentication"] = httpx.Response(429)
    result = await flow.async_configure(result["flow_id"], bad)
    assert result["errors"] == {"base": "blocked"}
    naturgy.override.clear()
    result = await flow.async_configure(result["flow_id"], bad | {"password": "secreta"})
    assert result["step_id"] == "homes"
    assert naturgy.calls[-1] == "logout"
    assert result["description_placeholders"] == {
        "homes_list": "1. Calle Secreta (luz, gas)\n2. Huesca (luz)"
    }
    schema = result["data_schema"]
    assert schema({}) == {"homes": ["S1", "S2"], "frequency": "monthly"}
    result = await flow.async_configure(
        result["flow_id"], {"homes": ["S2"], "name_2": " La Casita "}
    )
    assert result["step_id"] == "solar"
    result = await flow.async_configure(result["flow_id"], {})
    assert result["type"] == "create_entry"
    assert result["options"] == {
        "homes": ["S2"], "frequency": "monthly", "names": {"S2": "La Casita"}, "solar": {},
    }
    assert result["data"]["password"] != "secreta"
    assert await async_decrypt(hass, result["data"]["password"]) == "secreta"
    await hass.async_block_till_done(wait_background_tasks=True)
    entry = result["result"]
    assert "12345678" not in entry.unique_id + entry.title
    assert (naturgy.folder / f"la_casita/{YEAR}/luz/{YEAR}-01_F3.pdf").exists()
    assert "Naturgy La Casita" in value(hass, entry, "luz_last_invoice", "S2").name

    again = await flow.async_init(DOMAIN, context={"source": "user"})
    again = await flow.async_configure(again["flow_id"], CREDENTIALS)
    assert again["reason"] == "already_configured"

    assert entry.options["solar"] == {}
    await change(hass, entry, "solar", {"solar_cost": 5000})
    await change(hass, entry, "homes", {"homes": [], "frequency": "weekly"})
    assert entry.options == {
        "homes": [], "frequency": "weekly", "names": {}, "solar": {"solar_cost": 5000},
    }
    assert entry.runtime_data.update_interval <= timedelta(days=7)


async def change(hass, entry, step, values):
    """Cambia una pantalla de las opciones."""
    options = hass.config_entries.options
    flow = await options.async_init(entry.entry_id)
    flow = await options.async_configure(flow["flow_id"], {"next_step_id": step})
    result = await options.async_configure(flow["flow_id"], values)
    await hass.async_block_till_done(wait_background_tasks=True)
    return result


async def test_solar_aid(hass, naturgy):
    """Las ayudas cobradas reducen el coste, y el IBI va a los datos de la tarjeta."""
    entry = await setup(hass)
    ibi = {"solar_ibi": 400, "solar_ibi_percent": 50, "solar_ibi_years": 3, "solar_ibi_from": 2030}
    for values, error in (
        ({"solar_grant": 100}, {"solar_grant_state": "grant_state"}),
        ({"solar_tax": 100}, {"solar_cost": "cost_missing"}),
        ({"solar_cost": 900, "solar_ibi": 400}, {"base": "ibi_incomplete"}),
        ({"solar_cost": 900, **ibi, "solar_ibi_from": 27}, {"solar_ibi_from": "ibi_year"}),
        ({"solar_cost": 900, "solar_tax": 901}, {"base": "aid_too_high"}),
    ):
        assert (await change(hass, entry, "solar", values))["errors"] == error
    values = {"solar_cost": 6000, "solar_tax": 500, "solar_grant": 1000, "solar_grant_state": "asked", **ibi}
    await change(hass, entry, "solar", values)
    cost = value(hass, entry, "solar_net_cost")
    assert float(cost.state) == 5500
    assert cost.attributes["ayuda_pendiente"] == 1000
    assert cost.attributes["ibi_ahorro_anual"] == 200
    assert cost.attributes["ibi_anios"] == [2030, 2031, 2032]
    await change(hass, entry, "solar", {**values, "solar_grant_state": "paid"})
    assert float(value(hass, entry, "solar_net_cost").state) == 4500
    # Vaciar el formulario retira los datos.
    await change(hass, entry, "solar", {})
    assert entry.options["solar"] == {}


GROUPS = ("sun", "grid", "house", "battery", "car")


def chosen(**groups):
    return {name: groups.get(name, {}) for name in GROUPS}


async def test_live_energy(hass, naturgy):
    """Lee sensores de cualquier integración, con su unidad y su signo."""
    entry = await setup(hass)
    assert not er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_energy_now")
    set_state = hass.states.async_set
    set_state("sensor.sol", "3.2", {"unit_of_measurement": "kW"})
    set_state("sensor.red", "1200", {"unit_of_measurement": "W"})
    set_state("sensor.bateria", "unavailable")
    set_state("sensor.nivel", "81", {"unit_of_measurement": "%"})
    set_state("sensor.cargador", "Unplugged")
    set_state("sensor.contador", "5", {"unit_of_measurement": "kWh"})
    result = await change(hass, entry, "energy", chosen(sun={"solar_total": "sensor.contador"}))
    assert result["errors"] == {"base": "no_statistics"}
    await change(hass, entry, "energy", chosen(
        sun={"solar_power": "sensor.sol"},
        grid={"grid_power": "sensor.red", "grid_inverted": True},
        battery={"battery_power": "sensor.bateria", "battery_soc": "sensor.nivel"},
        car={"car_status": "sensor.cargador"},
    ))
    assert entry.options["energy"]["grid_inverted"] is True
    now = value(hass, entry, "energy_now")
    assert float(now.state) == 3200
    assert now.attributes["ahora"] == {
        "solar": 3200, "red": -1200, "bateria_pct": 81,
        "coche_estado": "Unplugged", "coche_conectado": False,
    }
    # La vivienda con placas es la que tiene excedentes en sus facturas.
    assert (now.attributes["vivienda"], now.attributes["otra_vivienda"]) == ("Huesca", "Teruel")
    text = json.dumps(await async_get_config_entry_diagnostics(hass, entry))
    assert "sensor.sol" not in text and "solar_power" in text
    # Vaciarlo todo lo desactiva.
    await change(hass, entry, "energy", chosen(grid={"grid_inverted": True}))
    assert entry.options["energy"] == {}


def test_virtual_battery():
    """En kWh se restan kWh; en euros, como en la factura. Un mes malo no resta de otro."""
    def bill(number, until, exported, used, buy=0.15):
        return (
            {"id": number, "supply": "S2", "family": "luz", "date": until},
            {"excedentes_kwh": exported, "consumo_kwh": used, "valoracion": exported * 0.06,
             "precio_kwh": buy, "desde": f"{until[:8]}01", "hasta": until},
        )
    bills = [bill("A", "2026-03-31", 300, 100), bill("B", "2026-04-30", 50, 80), bill("C", "2026-05-31", 200, 100, 0.16)]
    data = {
        "facturas": [b[0] for b in bills], "detalle": {b[0]["id"]: b[1] for b in bills},
        "monedero": {"balance": 10.0}, "viviendas": [],
    }
    assert energy.period_start(data, date(2026, 6, 20)) == date(2026, 6, 1)
    assert energy.period_start(None, date(2026, 6, 20)) == date(2026, 6, 1)
    result = energy.virtual_battery(data, {"exportado": 400, "importado": 100})
    assert (result["facturas_kwh"], result["periodo_kwh"], result["total_kwh"]) == (300, 300, 600)
    # 400 x 0,06 - 100 x 0,16
    assert (result["periodo_eur"], result["previsto_eur"]) == (8, 18)
    # Sobran kWh, pero no euros.
    result = energy.virtual_battery(data, {"exportado": 200, "importado": 150})
    assert (result["periodo_kwh"], result["periodo_eur"]) == (50, 0)
    result = energy.virtual_battery(data, {"exportado": 200})
    assert (result["periodo_kwh"], result["periodo_eur"], result["total_kwh"]) == (None, None, 300)


def test_remote_reading_is_cleaned():
    """Del otro servidor solo pasan números, la fecha y el estado del cargador."""
    assert energy.clean_reading("x") == {}
    result = energy.clean_reading({
        "ahora": {"solar": "12", "red": "nan", "otro": 1, "coche_estado": "x" * 99, "coche_conectado": True},
        "hoy": {"solar": None, "coche": 3}, "horas": {"solar": [1] * 24, "coche": [1]}, "desde": "<b>",
    })
    assert result == {
        "ahora": {"solar": 12, "coche_estado": "x" * 40, "coche_conectado": True},
        "hoy": {"coche": 3}, "periodo": {}, "horas": {"solar": [1] * 24}, "desde": None,
    }


@pytest.mark.parametrize(("text", "connected"), [
    ("on", True), ("off", False), ("Charging", True), ("Connected", True), ("Disconnected", False),
    ("not_connected", False), ("Available", False), ("No conectado", False), ("Preparing", True),
    ("3.0", None),
])
async def test_car_status(hass, text, connected):
    hass.states.async_set("sensor.c", text)
    entry = MockConfigEntry(options={"energy": {"car_status": "sensor.c"}})
    reader = energy.EnergyReader(hass, entry, None)
    assert reader.local["ahora"].get("coche_conectado") is connected
    # Al pasar por el otro servidor no cambia.
    assert energy.clean_reading(reader.local)["ahora"] == reader.local["ahora"]


async def test_each_server_saves_only_its_home(hass, naturgy):
    entry = await setup(hass, options={"homes": ["S2"]})
    saved = [p.relative_to(naturgy.folder).as_posix() for p in naturgy.folder.rglob("*.pdf")]
    assert saved == [f"huesca/{YEAR}/luz/{YEAR}-01_F3.pdf"]
    # Los totales siguen incluyendo la otra vivienda.
    assert float(value(hass, entry, "servicios_iva_year", "S1").state) == 12.1
    assert float(value(hass, entry, "valoracion_year", "S2").state) == 18


async def test_pdfs_are_not_downloaded_twice(hass, naturgy, freezer):
    entry = await setup(hass, options={"homes": ["S2"]})
    assert naturgy.calls.count("pdfDocument") == 3
    freezer.tick(timedelta(hours=1))
    await press(hass, entry)
    assert naturgy.calls.count("pdfDocument") == 3
    # Al elegir otra vivienda, se guardan las suyas.
    hass.config_entries.async_update_entry(entry, options={"homes": ["S1", "S2"]})
    freezer.tick(timedelta(hours=1))
    await press(hass, entry)
    assert naturgy.calls.count("pdfDocument") == 5
    assert len(list(naturgy.folder.rglob("*.pdf"))) == 3


async def test_swapped_names_are_fixed(hass, naturgy, freezer):
    """Al corregir unos nombres cruzados, los PDF cambian de carpeta sin descargarse."""
    def saved():
        return sorted(p.relative_to(naturgy.folder).as_posix() for p in naturgy.folder.rglob("*.pdf"))

    month = f"{YEAR}-01"
    entry = await setup(hass, options={"names": {"S1": "Solar", "S2": "Piso"}})
    assert saved() == [
        f"piso/{YEAR}/luz/{month}_F3.pdf",
        f"solar/{YEAR}/gas/{month}_F2.pdf",
        f"solar/{YEAR}/luz/{month}_F1.pdf",
    ]
    hass.config_entries.async_update_entry(entry, options={"names": {"S1": "Piso", "S2": "Solar"}})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert "Piso" in value(hass, entry, "gas_last_invoice", "S1").name
    freezer.tick(timedelta(hours=1))
    await press(hass, entry)
    assert saved() == [
        f"piso/{YEAR}/gas/{month}_F2.pdf",
        f"piso/{YEAR}/luz/{month}_F1.pdf",
        f"solar/{YEAR}/luz/{month}_F3.pdf",
    ]
    assert not (naturgy.folder / f"solar/{YEAR}/gas").exists()
    assert naturgy.calls.count("pdfDocument") == 3


async def test_no_home_selected_saves_nothing(hass, naturgy):
    entry = await setup(hass, options={"homes": []})
    assert not list(naturgy.folder.rglob("*.pdf"))
    assert float(value(hass, entry, "valoracion_year", "S2").state) == 18


async def test_card_and_pdf_access(hass, naturgy, hass_client, hass_client_no_auth):
    entry = await setup(hass, options={"homes": ["S2"]})
    rows = value(hass, entry, "luz_last_invoice", "S2").attributes["facturas"]
    url = rows[0]["pdf"]
    assert value(hass, entry, "luz_last_invoice", "S1").attributes["facturas"][0]["pdf"] is None
    client, stranger = await hass_client(), await hass_client_no_auth()
    response = await client.get(url)
    assert response.status == 200
    assert response.content_type == "application/pdf"
    assert await response.read() == PDFS["docF3"]
    assert (await stranger.get(url)).status == 401
    folder = url.removesuffix("F3")
    for bad in ("F3x", "F1", "..%2F..%2Fsecrets.yaml"):
        assert (await client.get(folder + bad)).status in (400, 404)
    assert (await stranger.get("/naturgy_energia/ha-naturgy-card.js")).status == 200
    assert (await stranger.get("/naturgy_energia/symbol.png")).status == 200


async def test_diagnostics_have_no_personal_data(hass, naturgy):
    entry = await setup(hass)
    text = json.dumps(await async_get_config_entry_diagnostics(hass, entry))
    for private in (
        "12345678", "secreta", "SECRETA", "Teruel", "TERUEL", "HUESCA",
        "ES00", "1111111", "2222222", "123456", "33.4", "80.25", "S1", "F1", "tok",
    ):
        assert private not in text, private
    assert "Gasto en factura #" in text


async def test_remove_deletes_saved_data(hass, naturgy):
    entry = await setup(hass)
    assert await data_store(hass, entry.entry_id).async_load()
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert await data_store(hass, entry.entry_id).async_load() is None


async def test_password_is_encrypted(hass, naturgy, hass_storage):
    """También la de una cuenta creada con una versión anterior."""
    entry = await setup(hass)
    assert entry.version == 2
    assert "secreta" not in json.dumps(dict(entry.data))
    assert "secreta" not in json.dumps(hass_storage["naturgy_energia_clave"])
    # Sin la clave, pide la contraseña en vez de enviar algo erróneo a Naturgy.
    await key_store(hass).async_remove()
    naturgy.calls.clear()
    with patch(
        "custom_components.naturgy_energia.coordinator.MIN_MANUAL_INTERVAL", timedelta()
    ):
        await press(hass, entry)
    await hass.async_block_till_done()
    assert naturgy.calls == []
    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == ["reauth"]
    result = await hass.config_entries.flow.async_configure(
        flows[0]["flow_id"], {"password": "secreta"}
    )
    assert result["reason"] == "reauth_successful"
    await hass.async_block_till_done(wait_background_tasks=True)
    assert await async_decrypt(hass, entry.data["password"]) == "secreta"


async def test_history_survives(hass, naturgy, freezer):
    """Lo que Naturgy deja de mostrar, o una reinstalación, no borra el histórico."""
    entry = await setup(hass, unique_id="cuenta")

    def invoices(request):
        first = request.url.params.get("contractAccountId") == "0001111111"
        found = [invoice("F9", "luz", "11", 70)] if first else []
        return httpx.Response(200, json={"InvoicesPDS": found})

    naturgy.override = {
        "invoices": invoices,
        "consumptions": httpx.Response(200, json={"consumptionValues": [
            {"date": f"{YEAR}-01-01", "valueTotal": 130},
            {"date": f"{YEAR}-02-01", "valueTotal": 140}]}),
        "historyBattery": httpx.Response(200, json={"totalPages": 1, "data": [
            {"concept": "Excedentes", "quantity": 60, "vkont": "2222222",
             "accounting_date": f"{YEAR}-01-05"}]}),
    }
    freezer.tick(timedelta(days=30))
    await press(hass, entry)

    def check(entry):
        rows = value(hass, entry, "luz_last_invoice", "S1").attributes["facturas"]
        assert sorted(r["importe"] for r in rows) == [50.5, 70]
        months = value(hass, entry, "luz_last_consumption", "S1").attributes["meses"]
        assert [m["total"] for m in months] == [100, 130, 140]
        # El abono del 05/01 no se duplica, y el descuento antiguo se conserva.
        assert float(value(hass, entry, "wallet_added_total").state) == 60
        assert float(value(hass, entry, "wallet_discounted_total").state) == 6.6
        solar = value(hass, entry, "valoracion_year", "S2")
        assert solar.attributes["total_historico"] == 18

    check(entry)
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    check(await setup(hass, unique_id="cuenta"))
    with sqlite3.connect(naturgy.folder / "naturgy_energia.db") as db:
        assert db.execute("SELECT count(*) FROM facturas").fetchone() == (4,)
        assert db.execute("SELECT saldo FROM saldos").fetchall() == [(33.4,), (33.4,)]
        assert "secreta" not in "".join(db.iterdump())


async def test_database_is_created_from_previous_data(hass, naturgy):
    """Al actualizar desde una versión sin base de datos, sin esperar a otra lectura."""
    entry = await setup(hass)
    database = naturgy.folder / "naturgy_energia.db"
    database.unlink()
    naturgy.calls.clear()
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert naturgy.calls == []
    with sqlite3.connect(database) as db:
        assert db.execute("SELECT count(*) FROM facturas").fetchone() == (3,)


async def test_home_that_disappears_is_kept(hass, naturgy, freezer):
    entry = await setup(hass)
    naturgy.override["contractAccountsNew"] = httpx.Response(200, json={
        "serviceAccountList": [{
            "serviceAccountId": "S1", "supplyAddress": {"city": "TERUEL"},
            "billingAccountList": [{"refNum": "0001111111", "products": [product("luz", "11")]}],
        }]
    })
    freezer.tick(timedelta(days=30))
    await press(hass, entry)
    assert float(value(hass, entry, "luz_last_invoice", "S2").state) == 5
    assert value(hass, entry, "luz_contract_end", "S2").attributes["cups"] == "ES0021"


async def test_damaged_database_is_not_overwritten(hass, naturgy):
    naturgy.folder.mkdir()
    database = naturgy.folder / "naturgy_energia.db"
    database.write_bytes(b"esto no es una base de datos" * 50)
    before = database.read_bytes()
    entry = await setup(hass)
    assert database.read_bytes() == before
    assert "base_datos" in entry.runtime_data.data["problemas"]
    assert float(value(hass, entry, "luz_last_invoice", "S1").state) == 50.5


async def test_database_rests_during_backup(hass, naturgy, freezer):
    """Mientras se hace la copia no se escribe, y después se guarda lo pendiente."""
    entry = await setup(hass)
    database = naturgy.folder / "naturgy_energia.db"
    naturgy.override["balanceBattery"] = httpx.Response(200, json={"current_total": 99})
    freezer.tick(timedelta(days=31))
    await async_pre_backup(hass)
    before = database.read_bytes()
    reading = hass.async_create_task(entry.runtime_data.async_refresh())
    for _ in range(40):
        # Con el reloj parado, asyncio.sleep no terminaría nunca.
        await hass.async_add_executor_job(time.sleep, 0.02)
    assert not reading.done()
    assert database.read_bytes() == before
    await async_post_backup(hass)
    await reading
    with sqlite3.connect(database) as db:
        assert (99,) in db.execute("SELECT saldo FROM saldos").fetchall()
    # Un final de copia sin principio no rompe nada.
    await async_post_backup(hass)


async def test_backup_notices(hass, naturgy):
    """Reparaciones dice qué falta, y el aviso se va al corregirlo."""
    assert await async_setup_component(hass, "backup", {})
    entry = await setup(hass)
    config = hass.data["backup"].config

    def notices():
        return [key for domain, key in ir.async_get(hass).issues if domain == DOMAIN]

    assert notices() == ["backup_off"]
    for changes, expected in (
        ({"schedule": {"recurrence": ScheduleRecurrence.DAILY},
          "create_backup": {"agent_ids": ["hassio.local"], "password": None}}, "backup_not_encrypted"),
        ({"create_backup": {"password": "clave"}}, "backup_only_local"),
        ({"create_backup": {"agent_ids": ["hassio.local", "hassio.nas"]},
          "agents": {"hassio.nas": {"protected": False}}}, "backup_not_encrypted"),
        ({"agents": {"hassio.nas": {"protected": True}}}, None),
        ({"schedule": {"recurrence": ScheduleRecurrence.NEVER}}, "backup_off"),
    ):
        config.update(**changes)
        await async_pre_backup(hass)
        await async_post_backup(hass)
        assert notices() == ([expected] if expected else [])
    await hass.config_entries.async_remove(entry.entry_id)
    assert notices() == []


async def test_monthly_but_finishes_history_first(hass, naturgy, freezer):
    with patch("custom_components.naturgy_energia.coordinator.MAX_PDFS_PER_REFRESH", 2):
        entry = await setup(hass)
        coordinator = entry.runtime_data
        assert coordinator.data["pendientes"] == 1
        assert coordinator.update_interval == timedelta(days=1)
        freezer.tick(timedelta(days=1))
        await coordinator.async_refresh()
    assert coordinator.data["pendientes"] == 0
    assert coordinator.update_interval == timedelta(days=30)
    # A mitad de mes no consulta. Al cumplirse, sí.
    naturgy.calls.clear()
    freezer.tick(timedelta(days=15))
    await coordinator.async_refresh()
    assert naturgy.calls == []
    assert timedelta(days=14) < coordinator.update_interval <= timedelta(days=15)
    freezer.tick(timedelta(days=15))
    await coordinator.async_refresh()
    assert naturgy.calls.count("authentication") == 1


async def test_upgrade_continues_with_missing_invoices(hass, naturgy, hass_storage):
    """La 0.2 no apuntaba las facturas que faltaban: no hay que esperar un mes."""
    with patch("custom_components.naturgy_energia.coordinator.MAX_PDFS_PER_REFRESH", 1):
        entry = await setup(hass)
    stored = hass_storage[f"{DOMAIN}.{entry.entry_id}"]["data"]
    del stored["pendientes"], stored["repasos"]
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data.data["pendientes"] == 2
    assert entry.runtime_data.update_interval <= timedelta(days=1)
    attributes = value(hass, entry, "last_update").attributes
    assert attributes["facturas_por_descargar"] == 2


async def test_cancelled_wallet_movement(hass, naturgy):
    naturgy.override["historyBattery"] = httpx.Response(200, json={"totalPages": 1, "data": [
        {"concept": "Gasto saldo", "quantity": "-20", "factnum": "F2", "accounting_date": "2026-01-06"},
        {"concept": "Anulación gasto saldo", "quantity": "20", "factnum": "F2", "accounting_date": "2026-01-07"},
        {"concept": "Gasto saldo", "quantity": "-12.5", "factnum": "F2", "accounting_date": "2026-01-08"},
        {"concept": "Nuevo saldo", "quantity": "40", "accounting_date": "2026-01-05"},
    ]})
    entry = await setup(hass)
    assert float(value(hass, entry, "wallet_discounted_total").state) == 12.5
    assert float(value(hass, entry, "wallet_used_total", "S1").state) == 12.5
    assert float(value(hass, entry, "wallet_added_total").state) == 40
    rows = value(hass, entry, "wallet_balance").attributes["movimientos"]
    assert [r["tipo"] for r in rows] == ["descuento", "anulacion", "descuento", "abono"]


def test_consumption_periods():
    def read(**values):
        found = api.parse_consumption({"consumptionValues": [{"date": "2026-01-01", **values}]})
        return [found[0][k] for k in ("punta", "llano", "valle")]

    assert read(valueTotal="100", P1="30", P2="20", P3="50") == [30, 20, 50]
    assert read(valueTotal="100", P1="0", P2="0", P3="0") == [None, None, None]


async def test_lasting_problem_does_not_ask_every_day(hass, naturgy, freezer):
    naturgy.override["historyBattery"] = httpx.Response(403)
    entry = await setup(hass)
    days = []
    for _ in range(6):
        days.append(entry.runtime_data.update_interval.days)
        freezer.tick(entry.runtime_data.update_interval)
        await entry.runtime_data.async_refresh()
    assert days == [1, 1, 1, 30, 1, 1]


async def test_pdf_only_from_known_hosts():
    def handler(request):
        assert "x-access-token" not in request.headers
        return httpx.Response(200, content=b"%PDF")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = api.NaturgyClient(http, pacing=0)
        client._headers = {"x-access-token": "tok"}
        assert await client._download("https://docs.naturgy.es/a.pdf") == b"%PDF"
        for url in ("http://docs.naturgy.es/a", "https://naturgy.es.malo.com/a"):
            with pytest.raises(api.NaturgyApiChangedError):
                await client._download(url)


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Nuevo saldo", "abono"),
        ("Excedentes autoconsumo", "abono"),
        ("Carga", "abono"),
        ("Descarga Gasto", "descuento"),
        ("Saldo caducado", "caducado"),
        ("Rectificación", "ajuste"),
        ("Cargo", None),
        (None, None),
    ],
)
def test_movement_kind(text, kind):
    assert api.movement_kind(text) == kind


def test_numbers_and_dates():
    assert api._num("1.234,56") == api._num("1,234.56") == api._num(1234.56) == 1234.56
    assert api._num("") is None
    assert api.iso_date("03/11/2026") == api.iso_date("2026-11-03T10:00:00") == "2026-11-03"


def test_translations_match():
    def keys(node):
        return {k: keys(v) for k, v in node.items()} if isinstance(node, dict) else None

    files = ("strings.json", "translations/en.json", "translations/es.json")
    strings, en, es = (json.loads((COMPONENT / f).read_text("utf8")) for f in files)
    assert strings == en
    assert keys(strings) == keys(es)
