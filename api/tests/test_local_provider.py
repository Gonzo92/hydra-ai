"""Tests for the optional local (own-hardware) provider file."""
from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("HYDRA_SECRET_KEY", "x" * 44)
os.environ.setdefault("HYDRA_API_KEY", "test")
os.environ.setdefault("DATABASE_URL", "postgresql://x:x@localhost:5432/x")

import pytest  # noqa: E402

from app import reporting  # noqa: E402
from app.config import settings  # noqa: E402
from app.registry import Registry  # noqa: E402
from app.reporting import _availability  # noqa: E402

CLOUD = """\
providers:
  - id: cloud
    name: Cloud
    status: FREE_VERIFIED
    base_url: https://example.test/v1
    auth: none
    requires_payment_method: false
    commercial_use: allowed
    zero_cost_guaranteed: true
    models:
      - id: cloud-model
        capabilities: [auto]
        pricing_input_per_1m: 0
        pricing_output_per_1m: 0
"""

LOCAL_ON = """\
enabled: true
provider:
  id: local
  name: Local PC
  base_url: http://192.168.1.50:11434/v1
  model: qwen2.5:7b
  context: 32768
  capabilities: [auto, fast]
  stream: true
"""


def _write(tmp_path, name: str, text: str):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def _registry(tmp_path, local_text: str | None):
    cloud = _write(tmp_path, "providers.yaml", CLOUD)
    local = tmp_path / "local.yaml"
    if local_text is not None:
        local.write_text(local_text, encoding="utf-8")
    reg = Registry(path=cloud, local_path=local)
    reg.load()
    return reg


def test_settings_expose_local_registry_path():
    assert hasattr(settings, "local_registry_path")
    assert "local.yaml" in str(settings.local_registry_path)


def test_missing_local_file_keeps_cloud_only(tmp_path):
    reg = _registry(tmp_path, None)
    assert [p.id for p in reg.providers] == ["cloud"]


def test_disabled_local_file_keeps_cloud_only(tmp_path):
    reg = _registry(tmp_path, "enabled: false\nprovider:\n  base_url: http://x/v1\n  model: m\n")
    assert [p.id for p in reg.providers] == ["cloud"]


def test_enabled_local_provider_is_routable_without_cloud_rules(tmp_path):
    reg = _registry(tmp_path, LOCAL_ON)
    assert [p.id for p in reg.providers] == ["cloud", "local"]
    local = reg.by_id("local")
    assert local is not None and local.is_local
    assert local.status == "LOCAL"
    assert local.requires_payment_method is False
    assert local.account is None
    model = local.models[0]
    assert model.id == "qwen2.5:7b"
    ok, reason = reg.eligibility(local, model)
    assert ok is True and reason == "ok"
    assert reg.effective_cost(local, model) == (True, "local_own_hardware")
    assert _availability(local, {}, True, True) == "up"


def test_malformed_yaml_does_not_break_load(tmp_path):
    with pytest.warns(UserWarning):
        reg = _registry(tmp_path, "enabled: true\nprovider: [unclosed\n")
    assert [p.id for p in reg.providers] == ["cloud"]


def test_enabled_without_base_url_is_ignored_with_warning(tmp_path):
    with pytest.warns(UserWarning):
        reg = _registry(tmp_path, "enabled: true\nprovider:\n  model: qwen\n")
    assert [p.id for p in reg.providers] == ["cloud"]


def test_invalid_base_url_is_ignored_with_warning(tmp_path):
    text = LOCAL_ON.replace("http://192.168.1.50:11434/v1", "192.168.1.50:11434")
    with pytest.warns(UserWarning):
        reg = _registry(tmp_path, text)
    assert [p.id for p in reg.providers] == ["cloud"]


def test_base_url_without_v1_is_ignored_with_warning(tmp_path):
    text = LOCAL_ON.replace("http://192.168.1.50:11434/v1", "http://192.168.1.50:11434")
    with pytest.warns(UserWarning):
        reg = _registry(tmp_path, text)
    assert [p.id for p in reg.providers] == ["cloud"]


@pytest.mark.parametrize(
    "text",
    [
        'enabled: true\nprovider: "oops"\n',
        "enabled: true\nprovider: 5\n",
        "enabled: true\nprovider: [1, 2]\n",
        "- enabled: true\n- provider: nope\n",
    ],
)
def test_structurally_bad_local_file_never_crashes(tmp_path, text):
    with pytest.warns(UserWarning):
        reg = _registry(tmp_path, text)
    assert [p.id for p in reg.providers] == ["cloud"]


@pytest.mark.parametrize("value", ['"false"', '"False"', '"0"', '"no"'])
def test_quoted_false_does_not_enable_local_provider(tmp_path, value):
    reg = _registry(tmp_path, LOCAL_ON.replace("enabled: true", f"enabled: {value}"))
    assert [p.id for p in reg.providers] == ["cloud"]


def test_unknown_enabled_value_warns_and_is_treated_as_true(tmp_path):
    with pytest.warns(UserWarning, match="interpreted as true"):
        reg = _registry(tmp_path, LOCAL_ON.replace("enabled: true", 'enabled: "maybe"'))
    assert [p.id for p in reg.providers] == ["cloud", "local"]


def test_local_history_stays_out_of_cloud_totals(monkeypatch):
    class FakeDB:
        def __init__(self):
            self.queries: list[str] = []

        def fetch_one(self, sql, params=()):
            self.queries.append(sql)
            return {}

    fake = FakeDB()
    monkeypatch.setattr(reporting, "db", fake)
    totals, local = reporting._usage_totals()
    assert totals == {} and local == {}
    assert len(fake.queries) == 2
    cloud_sql, local_sql = fake.queries
    assert "is_local = false" in cloud_sql
    assert "is_local = true" in local_sql
    assert "synthetic = false" in local_sql
    # Local history is keyed by the row flag, not by today's provider list.
    assert "provider" not in local_sql.lower()


def test_schema_marks_local_rows_persistently():
    schema = Path(__file__).resolve().parents[1] / "app" / "schema.sql"
    text = schema.read_text(encoding="utf-8")
    assert "is_local boolean NOT NULL DEFAULT false" in text
    assert "ALTER TABLE request_log ADD COLUMN IF NOT EXISTS is_local" in text


def test_local_id_collision_does_not_shadow_cloud(tmp_path):
    text = LOCAL_ON.replace("id: local", "id: cloud")
    with pytest.warns(UserWarning):
        reg = _registry(tmp_path, text)
    assert [p.id for p in reg.providers] == ["cloud"]
    assert reg.by_id("cloud").status == "FREE_VERIFIED"
