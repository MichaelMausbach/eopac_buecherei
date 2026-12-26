"""Konstanten für die eOPAC Bücherei Integration."""
from datetime import timedelta

DOMAIN = "eopac_buecherei"

CONF_LIBRARY = "library"          # z.B. "niederbrechen" (aus der URL)
CONF_USERNAME = "username"        # Leser-/Ausweisnummer
CONF_PASSWORD = "password"
CONF_DISPLAY_NAME = "display_name"  # optionaler Anzeigename, z.B. "Michael"

DEFAULT_SCAN_INTERVAL = timedelta(hours=6)
DEFAULT_DUE_SOON_DAYS = 3

BASE_URL = "https://eopac.net"

# Status-Klassen wie sie das Portal selbst vergibt (siehe Medienstatus-Legende
# im Leserkonto):
#   grün       -> entliehen, nicht fällig
#   gelb       -> entliehen + für einen weiteren Leser vorgemerkt
#   rot        -> fällig (überfällig)
#   rot/gelb   -> fällig + für einen weiteren Leser vorgemerkt
STATUS_MAP = {
    "item-status-green": "entliehen",
    "item-status-yellow": "entliehen_vorgemerkt",
    "item-status-red": "faellig",
    "item-status-redyellow": "faellig_vorgemerkt",
}

RESERVATION_STATUS_MAP = {
    "item-status-green": "abholbereit",
    "item-status-yellow": "vorgemerkt",
}

GERMAN_MONTHS = {
    "jan": 1, "feb": 2, "mär": 3, "maer": 3, "mrz": 3, "apr": 4, "mai": 5,
    "jun": 6, "jul": 7, "aug": 8, "sep": 9, "okt": 10, "nov": 11, "dez": 12,
}
