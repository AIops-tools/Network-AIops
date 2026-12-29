"""Aggregated device health summary.

``device_health`` opens a single NAPALM session and combines facts, interface
up/down counts, and (where supported) the hardware environment into one
high-signal status dict. Each sub-getter is tolerated independently: a getter
the driver does not implement is reported as unavailable rather than failing the
whole summary.
"""

from __future__ import annotations

from typing import Any

from network_aiops.connection import NetworkApiError, device_session
from network_aiops.governance import opt_str
from network_aiops.ops._shared import getter, s


def _interface_counts(dev: Any, driver: str) -> dict:
    data = getter(driver, "get_interfaces", dev.get_interfaces)
    if not isinstance(data, dict):
        return {
            "total": None, "up": None, "down": None, "enabled_but_down": None, "complete": False
        }
    rows = list(data.values())
    known = all(isinstance(row, dict) and isinstance(row.get("is_up"), bool) for row in rows)
    up = sum(row["is_up"] for row in rows) if known else None
    down = [r for r in rows if isinstance(r, dict) and r.get("is_up") is False]
    enabled = sum(r.get("is_enabled") is True for r in down)
    certain = known and all(isinstance(r.get("is_enabled"), bool) for r in down)
    return {
        "total": len(rows),
        "up": up,
        "down": len(down) if known else None,
        "enabled_but_down": enabled if certain or enabled else None,
        "complete": certain,
    }


def _status(rows: dict) -> bool | None:
    statuses = [(row or {}).get("status") for row in rows.values()]
    if any(status is False for status in statuses):
        return False
    return True if statuses and all(status is True for status in statuses) else None


def _environment_summary(dev: Any, driver: str) -> dict:
    env = getter(driver, "get_environment", dev.get_environment) or {}
    temps = [
        (v or {}).get("temperature")
        for v in (env.get("temperature") or {}).values()
        if (v or {}).get("temperature") is not None
    ]
    fans_ok = _status(env.get("fans") or {})
    power_ok = _status(env.get("power") or {})
    flags = [
        (v or {}).get(key) for v in (env.get("temperature") or {}).values()
        for key in ("is_alert", "is_critical")
    ]
    temp_alert = True if any(v is True for v in flags) else None
    if flags and all(v is False for v in flags):
        temp_alert = False
    mem = env.get("memory") or {}
    cpus = [(v or {}).get("%usage") for v in (env.get("cpu") or {}).values()]
    return {
        "fans_ok": fans_ok,
        "power_ok": power_ok,
        "temperature_alert": temp_alert,
        "max_temperature": max(temps) if temps else None,
        "max_cpu_usage": max([c for c in cpus if c is not None], default=None),
        "available_ram": mem.get("available_ram"),
        "used_ram": mem.get("used_ram"),
    }


def device_health(target: Any) -> dict:
    """[READ] Aggregated health: facts + interface up/down counts + environment.

    Resilient to drivers that lack ``get_environment``: that section becomes a
    note instead of failing the whole summary.
    """
    notes: list[str] = []
    with device_session(target) as dev:
        facts = getter(target.driver, "get_facts", dev.get_facts) or {}
        interfaces = _interface_counts(dev, target.driver)
        try:
            environment = _environment_summary(dev, target.driver)
        except (NetworkApiError, OSError) as exc:
            environment = None
            notes.append(s(str(exc), 200))

    if not facts:
        notes.append("Device facts unavailable.")
    if not interfaces["complete"]:
        notes.append("Incomplete interface state.")
    if environment and any(
        environment[key] is None for key in ("fans_ok", "power_ok", "temperature_alert")
    ):
        notes.append("Fan, power or temperature status unavailable.")
    issues: list[str] = []
    if interfaces["enabled_but_down"]:
        issues.append(f"{interfaces['enabled_but_down']} enabled interface(s) are down")
    if environment:
        if environment["fans_ok"] is False:
            issues.append("one or more fans are not OK")
        if environment["power_ok"] is False:
            issues.append("one or more power supplies are not OK")
        if environment["temperature_alert"]:
            issues.append("a temperature sensor is in alert/critical state")

    return {
        "name": s(target.name, 128),
        "hostname": opt_str(facts.get("hostname"), 128),
        "model": opt_str(facts.get("model"), 128),
        "os_version": opt_str(facts.get("os_version"), 200),
        "uptime_seconds": int(facts["uptime"]) if facts.get("uptime") is not None else None,
        "interfaces": interfaces,
        "environment": environment,
        "complete": not notes,
        "healthy": False if issues else (None if notes else True),
        "issues": issues,
        "notes": notes,
    }
