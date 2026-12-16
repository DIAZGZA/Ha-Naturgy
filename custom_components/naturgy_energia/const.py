"""Constantes de Naturgy Energía."""

from datetime import timedelta

DOMAIN = "naturgy_energia"

# Viviendas cuyas facturas se guardan aquí. Sin definir: todas.
CONF_HOMES = "homes"
# Nombres elegidos por el usuario: {vivienda: nombre}.
CONF_NAMES = "names"
MAX_NAMES = 6
PDF_FOLDER = "naturgy_facturas"
MAX_PDFS_PER_REFRESH = 12

# Las facturas y el monedero cambian poco: basta una consulta diaria.
UPDATE_INTERVAL = timedelta(hours=24)
RETRY_INTERVAL = timedelta(hours=3)
# Tiempo mínimo entre dos consultas pedidas con el botón.
MIN_MANUAL_INTERVAL = timedelta(minutes=15)
# Con datos más viejos que esto, las entidades pasan a "no disponible".
MAX_STALE = timedelta(days=7)

STORAGE_VERSION = 1

FAMILIES = ("luz", "gas")
