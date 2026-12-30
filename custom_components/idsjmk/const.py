"""Constants for the IDSJMK integration."""

DOMAIN = "idsjmk"

CONF_LINE = "line"
CONF_DIRECTION = "direction"
CONF_STOP_ID = "stop_id"
CONF_STOP_NAME = "stop_name"

API_URL = "https://www.idsjmk.cz/api/traffic-state/line/{line}"

DEFAULT_SCAN_INTERVAL_SECONDS = 60
REQUEST_TIMEOUT_SECONDS = 15
