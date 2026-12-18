"""Constantes de Radar Granizo Mendoza."""

from datetime import timedelta

DOMAIN = "radar_granizo"
VERSION = "0.1.5"

WEB_URL = "https://www2.contingencias.mendoza.gov.ar/radar/web/"
ATTRIBUTION = (
    "Datos: Dirección de Contingencias Climáticas, Gobierno de Mendoza. Integración no oficial."
)

CONF_RADIUS = "radius"
CONF_PROBABILITY = "probability"
DEFAULT_RADIUS, MIN_RADIUS, MAX_RADIUS = 30, 5, 150
DEFAULT_PROBABILITY, MIN_PROBABILITY, MAX_PROBABILITY = 50, 50, 90

# El radar publica cada 2 minutos: no tiene sentido consultar más seguido.
SCAN_INTERVAL = timedelta(minutes=2)
# Sin imágenes nuevas durante este tiempo, no se puede afirmar que no hay peligro.
STALE_AFTER = timedelta(minutes=20)
# Los avisos se sostienen este tiempo para que no parpadeen entre imágenes.
HOLD = timedelta(minutes=10)
HISTORY = timedelta(minutes=60)
CLUTTER_EVERY = timedelta(hours=12)
CLUTTER_SAMPLES = 40
