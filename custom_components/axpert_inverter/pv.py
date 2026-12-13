"""Pure helpers for PV data (no Home Assistant / USB dependencies)."""
from __future__ import annotations

from typing import Any


def parse_qpigs2(raw: str) -> dict[str, Any]:
    """Parse a QPIGS2 response (second MPPT tracker): "GGG.G HH.H IIII".

    Returns {} when the response is too short or not numeric. Extra trailing
    fields (some firmwares append more) are ignored.
    """
    parts = raw.split() if raw else []
    if len(parts) < 3:
        return {}
    try:
        return {
            "pv2_input_current": float(parts[0]),
            "pv2_input_voltage": float(parts[1]),
            "pv2_charging_power": int(parts[2]),
        }
    except ValueError:
        return {}


def pv1_power(data: dict) -> float:
    """PV1 power estimated as V * A (used by the calculated grid/loss sensors)."""
    return float(data.get("pv_input_voltage", 0)) * float(data.get("pv_input_current", 0))


def pv2_power(data: dict) -> float:
    """PV2 power; 0 when the inverter has no second MPPT."""
    if "pv2_charging_power" in data:
        return float(data["pv2_charging_power"])
    return float(data.get("pv2_input_voltage", 0)) * float(data.get("pv2_input_current", 0))


def pv_total_power(data: dict) -> float:
    """Total PV power (PV1 + PV2) used by the calculated power-balance sensors."""
    return pv1_power(data) + pv2_power(data)
