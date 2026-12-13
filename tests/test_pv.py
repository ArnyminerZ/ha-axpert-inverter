"""Tests for the PV helpers (QPIGS2 parsing, totals). No Home Assistant needed."""
import importlib.util
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent / "custom_components" / "axpert_inverter"
spec = importlib.util.spec_from_file_location("pv", PKG / "pv.py")
pv = importlib.util.module_from_spec(spec)
sys.modules["pv"] = pv
spec.loader.exec_module(pv)


def test_parse_valid():
    assert pv.parse_qpigs2("001.5 245.3 0368") == {
        "pv2_input_current": 1.5,
        "pv2_input_voltage": 245.3,
        "pv2_charging_power": 368,
    }


def test_parse_ignores_extra_fields():
    assert pv.parse_qpigs2("001.5 245.3 0368 0000")["pv2_charging_power"] == 368


def test_parse_short_or_garbage():
    assert pv.parse_qpigs2("") == {}
    assert pv.parse_qpigs2("001.5 245.3") == {}
    assert pv.parse_qpigs2("NAK ?? !!") == {}


def test_total_single_mppt_is_pv1_only():
    data = {"pv_input_voltage": 100.0, "pv_input_current": 2.0}
    assert pv.pv2_power(data) == 0
    assert pv.pv_total_power(data) == 200.0


def test_total_dual_mppt_adds_pv2():
    data = {
        "pv_input_voltage": 100.0, "pv_input_current": 2.0,
        "pv2_input_voltage": 200.0, "pv2_input_current": 1.0, "pv2_charging_power": 190,
    }
    assert pv.pv_total_power(data) == 390.0
