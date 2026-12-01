"""Protocol tests (run without Home Assistant)."""

import importlib.util
from pathlib import Path
import sys

import pytest

_spec = importlib.util.spec_from_file_location(
    "bg_parser",
    Path(__file__).parents[1] / "custom_components/intact_battery_guard/parser.py",
)
parser = importlib.util.module_from_spec(_spec)
sys.modules["bg_parser"] = parser  # required for dataclass + __future__.annotations
_spec.loader.exec_module(parser)

KEY = bytes(range(16))  # dummy key, NOT the real one


def _notification(temp_sign=0, temp=23, status=1, soc=42, mv=1199, rise=0, drop=2):
    plain = bytearray(16)
    plain[0:3] = b"\xd1\x55\x07"
    plain[3] = temp_sign
    plain[4] = temp
    plain[5] = status
    plain[6] = soc
    plain[7:9] = mv.to_bytes(2, "big")
    plain[9:11] = rise.to_bytes(2, "big")
    plain[11:13] = drop.to_bytes(2, "big")
    return parser.encrypt_block(KEY, bytes(plain))


def test_parse_normal():
    data = parser.parse_notification(KEY, _notification())
    assert data == parser.BatteryGuardData(11.99, 42, 23, 1, 0, 2)
    assert data.charging is False


def test_parse_charging_and_negative_temp():
    data = parser.parse_notification(
        KEY, _notification(temp_sign=1, temp=5, status=2, mv=1401, rise=7)
    )
    assert data.temperature == -5
    assert data.voltage == 14.01
    assert data.voltage_rises == 7
    assert data.charging is True


def test_wrong_key_returns_none():
    assert parser.parse_notification(bytes(16), _notification()) is None


@pytest.mark.parametrize("length", [0, 15, 17, 32])
def test_wrong_length_returns_none(length):
    assert parser.parse_notification(KEY, bytes(length)) is None


def test_handshake_has_six_writes_with_battery_type():
    plain = parser.handshake_plaintext(0x02)
    assert len(plain) == 6
    assert plain[1][:4] == b"\xd1\x55\x08\x02"
    assert plain[2][8] == 0x1E
    assert plain[3][7:9] == b"\xca\x94"
    assert plain[5][:3] == b"\xd1\x55\x07"
    enc = parser.build_handshake(KEY, 0x02)
    assert [parser.decrypt_block(KEY, e) for e in enc] == plain


def test_unsupported_battery_type():
    with pytest.raises(ValueError):
        parser.handshake_plaintext(0x03)


def test_parse_key():
    assert parser.parse_key("00 01:02" + "03" * 13) == bytes([0, 1, 2] + [3] * 13)
    with pytest.raises(ValueError):
        parser.parse_key("abcd")
    with pytest.raises(ValueError):
        parser.parse_key("zz" * 16)
