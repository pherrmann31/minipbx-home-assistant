"""MiniPBX integration constants."""

from datetime import timedelta

DOMAIN = "minipbx"
CONF_CA = "ca_pem"
STATUS_PATH = "/api/integrations/home-assistant"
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
