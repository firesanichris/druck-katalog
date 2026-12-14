"""Konstanten der Druck-Katalog-Integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "druck_katalog"

CONF_URL = "url"
CONF_USERNAME = "username"
CONF_PASSWORD = "password"

CONF_LOW_STOCK_G = "low_stock_g"
CONF_SCAN_MINUTES = "scan_minutes"
# Strompreis und Verbrauch an den Katalog senden (alles freiwillig)
CONF_PRICE_ENTITY = "price_entity"
CONF_POWER_ENTITY = "power_entity"
CONF_STATUS_ENTITIES = "status_entities"
CONF_THRESHOLD_W = "threshold_w"
CONF_BASE_LOAD_W = "base_load_w"

DEFAULT_URL = "https://3ddruck.firesanichris.de"
DEFAULT_LOW_STOCK_G = 250
DEFAULT_SCAN_MINUTES = 5
DEFAULT_THRESHOLD_W = 40
HISTORY_DAYS = 10
RECALC_INTERVAL = timedelta(hours=1)

SESSION_COOKIE = "dk_sid"
CSRF_HEADER = {"X-Requested-With": "druck-katalog"}

STATUS_EMPTY = "leer"
RESULT_OK = "erfolgreich"
