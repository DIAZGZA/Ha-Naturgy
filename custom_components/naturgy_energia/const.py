"""Constantes de Naturgy Energía."""

from datetime import timedelta

DOMAIN = "naturgy_energia"

# Viviendas cuyas facturas se guardan aquí. Sin definir: todas.
CONF_HOMES = "homes"
# Nombres elegidos por el usuario: {vivienda: nombre}.
CONF_NAMES = "names"
MAX_NAMES = 6
# Cada cuánto se consulta Naturgy, en días.
CONF_FREQUENCY = "frequency"
FREQUENCIES = {"monthly": 30, "weekly": 7, "daily": 1}
DEFAULT_FREQUENCY = "monthly"
PDF_FOLDER = "naturgy_facturas"
DATABASE = "naturgy_energia.db"
MAX_PDFS_PER_REFRESH = 12

# Si quedan facturas por descargar o algo falló, se sigue al día siguiente,
# hasta este número de veces sin avanzar.
FOLLOW_UP_INTERVAL = timedelta(hours=24)
MAX_FOLLOW_UPS = 3
RETRY_INTERVAL = timedelta(hours=3)
# Tiempo mínimo entre dos consultas pedidas con el botón.
MIN_MANUAL_INTERVAL = timedelta(minutes=15)
# Con este retraso sobre lo previsto, las entidades pasan a "no disponible".
MAX_DELAY = timedelta(days=7)

STORAGE_VERSION = 1

FAMILIES = ("luz", "gas")
