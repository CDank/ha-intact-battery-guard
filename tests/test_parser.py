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


# Real frames captured from a device (plaintext, see debug log)
REAL_MEASUREMENT = bytes.fromhex("d1 55 07 00 19 01 00 04 aa 00 00 00 00 02 00 00")
REAL_ACKS = [
    "d1 55 01 01 08 00 01 00 00 00 00 00 00 00 00 00",  # answer to write #1
    "d1 55 08 00 00 00 00 00 00 00 00 00 00 00 00 00",  # answer to write #2
    "d1 55 05 00 1e 00 00 00 00 00 00 00 00 00 00 00",  # answer to write #3
    "d1 55 03 ff 00 00 00 00 00 00 00 00 00 00 00 00",  # answer to write #5
    "d1 55 07 ff 00 00 00 00 00 00 00 00 00 00 00 00",  # answer to write #6
    "ff fe fe 00 00 81 00 00 00 00 00 00 00 00 00 00",  # unknown, no protocol header
]


def test_real_measurement_frame():
    data = parser.parse_measurement(REAL_MEASUREMENT)
    assert data.voltage == 11.94
    assert data.temperature == 25
    assert data.status == 1
    assert data.soc == 0


@pytest.mark.parametrize("hexstr", REAL_ACKS)
def test_acks_are_not_measurements(hexstr):
    frame = bytes.fromhex(hexstr)
    assert len(frame) == 16
    assert parser.parse_measurement(frame) is None


def test_ack_encrypted_roundtrip_is_ignored():
    ack = parser.encrypt_block(KEY, bytes.fromhex("d15503ff000000000000000000000000"))
    assert parser.parse_notification(KEY, ack) is None
