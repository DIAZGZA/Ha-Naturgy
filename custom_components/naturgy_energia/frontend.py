"""Tarjeta para los paneles y descarga de las facturas guardadas."""

from __future__ import annotations

from http import HTTPStatus
from pathlib import Path

from aiohttp import web

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import HomeAssistantView, StaticPathConfig
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN, PDF_FOLDER

CARD = "ha-naturgy-card.js"


async def async_register_frontend(hass: HomeAssistant) -> None:
    """Carga la tarjeta en todos los paneles, sin añadir recursos a mano."""
    here = Path(__file__).parent
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(f"/{DOMAIN}/{CARD}", str(here / "www" / CARD), False),
            StaticPathConfig(f"/{DOMAIN}/symbol.png", str(here / "www" / "symbol.png"), True),
        ]
    )
    version = (await async_get_integration(hass, DOMAIN)).version
    add_extra_js_url(hass, f"/{DOMAIN}/{CARD}?v={version}")
    hass.http.register_view(NaturgyPdfView(hass))


class NaturgyPdfView(HomeAssistantView):
    """Factura en PDF. Solo para usuarios con la sesión iniciada."""

    url = f"/api/{DOMAIN}/pdf/{{entry_id}}/{{invoice_id}}"
    name = f"api:{DOMAIN}:pdf"

    def __init__(self, hass: HomeAssistant) -> None:
        """Guarda la carpeta de las facturas."""
        self._hass = hass

    async def get(
        self, request: web.Request, entry_id: str, invoice_id: str
    ) -> web.StreamResponse:
        """La ruta sale de los datos guardados, nunca de la petición."""
        entry = self._hass.config_entries.async_get_entry(entry_id)
        if not entry or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        relative = (entry.runtime_data.data or {}).get("archivos", {}).get(invoice_id)
        if not relative:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        path = Path(self._hass.config.path(PDF_FOLDER)) / relative
        return web.FileResponse(
            path,
            headers={
                "Content-Type": "application/pdf",
                "Content-Disposition": f'inline; filename="{path.name}"',
                "Cache-Control": "private, no-store",
            },
        )
