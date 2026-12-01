"""Protocol of the intAct Battery Guard (BM6-compatible).

Pure Python without any Home Assistant dependency so it can be tested on its own.
Protocol knowledge from https://github.com/Waldmensch1/BatteryGuard (MIT).
"""

from __future__ import annotations

from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

SERVICE_UUID = "0000fff0-0000-1000-8000-00805f9b34fb"
WRITE_UUID = "0000fff3-0000-1000-8000-00805f9b34fb"
NOTIFY_UUID = "0000fff4-0000-1000-8000-00805f9b34fb"

_IV = bytes(16)
_HEADER = b"\xd1\x55"

# The device answers every handshake write with an acknowledgement frame
# (header d1 55, other command byte) that arrives interleaved with, and
# sometimes before, the first measurement frames. Only frames with command
# byte 0x07 and a sign byte of 0/1 are measurements. The reference firmware
# also drops the first notifications because of implausible values (61 °C).
CMD_MEASUREMENT = 0x07
SKIP_MEASUREMENTS = 1

# Battery types for which the reference firmware sends the 6-write handshake.
BATTERY_TYPES: dict[int, str] = {
    0x01: "lead_acid",
    0x02: "agm",
    0x05: "lithium",
}

STATUS_NORMAL = 0x01
STATUS_CHARGING = 0x02


@dataclass(frozen=True, slots=True)
class BatteryGuardData:
    """Decoded measurements of one notification."""

    voltage: float
    soc: int
    temperature: int
    status: int
    voltage_rises: int
    voltage_drops: int

    @property
    def charging(self) -> bool:
        """True if the device detects charging voltage (above roughly 13.3 V)."""
        return self.status == STATUS_CHARGING


def parse_key(key_hex: str) -> bytes:
    """Build the AES key from a hex string (32 characters)."""
    cleaned = key_hex.replace(" ", "").replace(":", "").replace("0x", "")
    key = bytes.fromhex(cleaned)
    if len(key) != 16:
        raise ValueError("AES-128 key must be 16 bytes (32 hex characters)")
    return key


def _cipher(key: bytes) -> Cipher:
    return Cipher(algorithms.AES(key), modes.CBC(_IV))


def encrypt_block(key: bytes, block: bytes) -> bytes:
    """Encrypt one 16-byte block (CBC, zero IV)."""
    enc = _cipher(key).encryptor()
    return enc.update(block) + enc.finalize()


def decrypt_block(key: bytes, block: bytes) -> bytes:
    """Decrypt one 16-byte block (CBC, zero IV)."""
    dec = _cipher(key).decryptor()
    return dec.update(block) + dec.finalize()


def _frame(command: int, *payload: int) -> bytes:
    raw = bytearray(16)
    raw[0:2] = _HEADER
    raw[2] = command
    for offset, value in enumerate(payload, start=3):
        raw[offset] = value
    return bytes(raw)


def handshake_plaintext(battery_type: int) -> list[bytes]:
    """The six plaintext commands of the handshake."""
    if battery_type not in BATTERY_TYPES:
        raise ValueError(f"Battery type 0x{battery_type:02X} is not supported")
    return [
        _frame(0x01),  # session init
        _frame(0x08, battery_type),  # battery type
        bytes.fromhex("d155050000000000" "1e00000000000000"),  # config 0x1E
        bytes.fromhex("d1550500000000ca" "9400000000000000"),  # config 0xCA94
        _frame(0x03),  # pre-finalization
        _frame(0x07),  # finalization
    ]


def build_handshake(key: bytes, battery_type: int) -> list[bytes]:
    """Encrypted handshake writes for characteristic 0xFFF3."""
    return [encrypt_block(key, cmd) for cmd in handshake_plaintext(battery_type)]


def has_valid_header(plain: bytes) -> bool:
    """True if the decrypted frame starts with the protocol header."""
    return plain[0:2] == _HEADER


def parse_measurement(plain: bytes) -> BatteryGuardData | None:
    """Decode a decrypted frame; None unless it is a measurement frame."""
    if len(plain) != 16 or not has_valid_header(plain):
        return None
    if plain[2] != CMD_MEASUREMENT or plain[3] not in (0, 1):
        return None  # acknowledgement of a handshake write, not a measurement

    temperature = -plain[4] if plain[3] == 1 else plain[4]
    return BatteryGuardData(
        voltage=int.from_bytes(plain[7:9], "big") / 100,
        soc=plain[6],
        temperature=temperature,
        status=plain[5],
        voltage_rises=int.from_bytes(plain[9:11], "big"),
        voltage_drops=int.from_bytes(plain[11:13], "big"),
    )


def parse_notification(key: bytes, data: bytes) -> BatteryGuardData | None:
    """Decrypt a notification (0xFFF4); None unless it is a measurement frame."""
    if len(data) != 16:
        return None
    return parse_measurement(decrypt_block(key, bytes(data)))
