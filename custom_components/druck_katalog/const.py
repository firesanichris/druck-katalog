"""Konstanten der Druck-Katalog-Integration."""

from __future__ import annotations

DOMAIN = "druck_katalog"

CONF_URL = "url"
CONF_USERNAME = "username"
CONF_PASSWORD = "password"

CONF_LOW_STOCK_G = "low_stock_g"
CONF_SCAN_MINUTES = "scan_minutes"

DEFAULT_URL = "https://3ddruck.firesanichris.de"
DEFAULT_LOW_STOCK_G = 250
DEFAULT_SCAN_MINUTES = 5

SESSION_COOKIE = "dk_sid"
CSRF_HEADER = {"X-Requested-With": "druck-katalog"}

STATUS_EMPTY = "leer"
RESULT_OK = "erfolgreich"
