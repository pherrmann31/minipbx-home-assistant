"""Verify the installable subtree, manifest and translation coverage."""

import json
from pathlib import Path

import yaml

from custom_components.minipbx.api import CALL_ERRORS
from custom_components.minipbx.const import (
    COUNT_FIELDS,
    DETAIL_COUNT_FIELDS,
    DOMAIN,
    EXTENSION_STATES,
)

ROOT = Path(__file__).resolve().parents[1]
INTEGRATION = ROOT / "custom_components" / DOMAIN


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_hacs_and_ha_metadata():
    assert list((ROOT / "custom_components").iterdir()) == [INTEGRATION]
    manifest = load_json(INTEGRATION / "manifest.json")
    hacs = load_json(ROOT / "hacs.json")
    assert manifest.keys() >= {
        "domain",
        "documentation",
        "issue_tracker",
        "codeowners",
        "name",
        "version",
    }
    assert manifest["domain"] == DOMAIN
    assert manifest["name"] == hacs["name"]
    assert hacs["homeassistant"] == "2026.10.4"
    assert manifest["config_flow"]
    assert manifest["iot_class"] == "local_polling"
    for filename in ("icon.png", "icon@2x.png"):
        assert (
            (INTEGRATION / "brand" / filename)
            .read_bytes()
            .startswith(b"\x89PNG\r\n\x1a\n")
        )


def test_translation_coverage():
    en = load_json(INTEGRATION / "translations/en.json")
    de = load_json(INTEGRATION / "translations/de.json")
    assert en == load_json(INTEGRATION / "strings.json")
    for language in (en, de):
        assert language["config"]["step"].keys() == {
            "user",
            "reconfigure",
            "reauth_confirm",
        }
        assert language["config"]["error"].keys() == en["config"]["error"].keys()
        assert language["exceptions"].keys() >= language["config"]["error"].keys()
        assert language["exceptions"].keys() >= set(CALL_ERRORS.values()) | {
            "call_entry_unavailable",
            "call_key_missing",
            "call_uncertain",
        }
        sensors = language["entity"]["sensor"]
        assert sensors.keys() == {
            *COUNT_FIELDS,
            *DETAIL_COUNT_FIELDS,
            "extension",
            "queue_waiting_calls",
        }
        assert sensors["extension"]["state"].keys() == set(EXTENSION_STATES)
        assert "{number}" in sensors["extension"]["name"]
        service = language["services"]["start_call"]
        assert service["fields"].keys() == {"config_entry", "target_extension"}

    fields = yaml.safe_load(
        (INTEGRATION / "services.yaml").read_text(encoding="utf-8")
    )["start_call"]["fields"]
    assert fields["config_entry"]["selector"] == {
        "config_entry": {"integration": DOMAIN}
    }
    assert fields["target_extension"]["selector"]["entity"]["filter"] == {
        "domain": "sensor",
        "integration": DOMAIN,
        "device_class": "enum",
    }
