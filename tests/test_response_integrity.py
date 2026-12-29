"""A healthy verdict requires actual interface and environment observations."""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from network_aiops.ops import health


def _summary(monkeypatch, env, interfaces):
    def read():
        if isinstance(env, Exception):
            raise env
        return env

    dev = SimpleNamespace(
        get_facts=lambda: {"hostname": "lab"},
        get_interfaces=lambda: interfaces,
        get_environment=read,
    )
    monkeypatch.setattr(health, "device_session", lambda target: nullcontext(dev))
    return health.device_health(SimpleNamespace(name="lab", driver="eos"))


@pytest.mark.parametrize(
    "env", [NotImplementedError(), TimeoutError(), {}, None, {"fans": {"fan": {}}}]
)
def test_unreadable_environment_preserves_known_issues(monkeypatch, env):
    row = {"is_enabled": True, "is_up": True}
    result = _summary(monkeypatch, env, {"eth0": row})
    assert result["healthy"] is None and not result["complete"]
    assert not result["issues"] and result["notes"]
    assert result["uptime_seconds"] is None
    row["is_up"] = False
    result = _summary(monkeypatch, env, {"eth0": row})
    assert result["healthy"] is False and not result["complete"]


@pytest.mark.parametrize("interfaces", [None, {"eth0": {"is_enabled": True}}])
def test_missing_interface_evidence_is_not_down_or_healthy(monkeypatch, interfaces):
    result = _summary(monkeypatch, {}, interfaces)
    assert result["healthy"] is None and not result["issues"]
    assert result["interfaces"]["down"] is None
    assert result["environment"]["fans_ok"] is None
    assert result["environment"]["power_ok"] is None
    assert result["environment"]["temperature_alert"] is None
