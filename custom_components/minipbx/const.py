"""MiniPBX integration constants."""

from datetime import timedelta

DOMAIN = "minipbx"
CONF_CA = "ca_pem"
CONF_CALL_TOKEN = "call_token"
STATUS_PATH = "/api/integrations/home-assistant"
DETAILS_PATH = f"{STATUS_PATH}/details"
CALLS_PATH = f"{STATUS_PATH}/calls"
UPDATE_INTERVAL = timedelta(seconds=30)
COUNT_FIELDS = (
    "active_calls",
    "waiting_calls",
    "extensions_registered",
    "extensions_total",
    "telekom_registered",
    "telekom_total",
)
EXTENSION_STATES = ("available", "registered", "offline")
DETAIL_COUNT_FIELDS = ("active_channels", "calls_processed_since_start")
