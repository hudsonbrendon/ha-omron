"""Protocol checks that need no device (run with plain pytest)."""

import importlib.util
import pathlib
import sys
from datetime import datetime

_spec = importlib.util.spec_from_file_location(
    "omron_protocol", pathlib.Path(__file__).parents[1] / "custom_components/omron/protocol.py"
)
p = importlib.util.module_from_spec(_spec)
sys.modules["omron_protocol"] = p
_spec.loader.exec_module(p)


def _record(sys_, dia, pulse, t: datetime, ihb=0, mov=0, seq=7) -> bytes:
    w4 = (t.month << 10) | (t.day << 5) | t.hour | (ihb << 14) | (mov << 15)
    w6 = (t.minute << 6) | t.second
    return bytes([sys_ - 25, dia, pulse, t.year - 2000]) + w4.to_bytes(2, "little") + w6.to_bytes(2, "little") + b"\x00\x00" + seq.to_bytes(2, "little") + b"\x00" * 4


def test_record_roundtrip_and_omblepy_bit_layout():
    t = datetime(2026, 12, 21, 10, 30, 15)
    r = _record(128, 84, 71, t, ihb=1)
    m = p.parse_record(r)
    assert (m.time, m.systolic, m.diastolic, m.pulse, m.irregular_heartbeat, m.body_movement, m.sequence) == (
        t, 128, 84, 71, True, False, 7,
    )
    # omblepy hem-7156t.py reads the same bytes as one little-endian int with MSB-first bit indexes.
    big = int.from_bytes(r, "little")
    bits = lambda a, b: (big >> (128 - (b + 1))) & ((1 << (b - a + 1)) - 1)  # noqa: E731
    assert bits(120, 127) + 25 == 128 and bits(112, 119) == 84 and bits(104, 111) == 71
    assert (bits(82, 85), bits(86, 90), bits(91, 95), bits(68, 73), bits(74, 79)) == (12, 21, 10, 30, 15)
    assert bits(81, 81) == 1 and bits(80, 80) == 0


def test_movement_only_without_ihb_and_empty_slots():
    t = datetime(2026, 1, 2, 3, 4, 5)
    assert p.parse_record(_record(120, 80, 60, t, mov=1)).body_movement is True
    assert p.parse_record(_record(120, 80, 60, t, ihb=1, mov=1)).body_movement is False
    assert p.parse_record(b"\xff" * 16) is None
    assert len(p.parse_records(_record(120, 80, 60, t) + b"\xff" * 16 * 59)) == 1


def test_frames():
    assert p.read_cmd(0x98, 0x10) == bytes.fromhex("08010000981000") + bytes([p.bcc(bytes.fromhex("080100009810"))])
    assert p.bcc(p.START) == 0 and p.bcc(p.END) == 0 and p.bcc(p.write_cmd(0x80, b"\x01" * 16)) == 0
    assert p.write_cmd(0x80, b"\xaa")[:6] == bytes([9, 1, 0xC0, 0, 0x80, 1])


def test_clock_block_checksum_and_settings():
    s = bytearray(range(p.SETTINGS_LEN))
    now = datetime(2026, 12, 21, 22, 5, 9)
    blk = p.clock_block(bytes(s), now)
    assert blk[8:14] == bytes([26, 12, 21, 22, 5, 9]) and blk[14] == sum(blk[:14]) & 0xFF and blk[15] == 0
    s[p.CLOCK_BLOCK : p.CLOCK_BLOCK + 16] = blk
    assert p.parse_settings(bytes(s))["device_time"] == now


def test_name_and_advertisement():
    assert p.parse_name("BLEsmart_0000065D28FFB2E4ABCD") == (0, 0x065D)
    assert p.model_name("BLEsmart_0000065D28FFB2E4ABCD") == "HEM-7156T-BR"
    assert p.model_name("Something") is None
    adv = p.parse_advertisement(bytes([8, 0x08 | 0x04 | 1]) + b"\x00" * 8)
    assert adv["pairing_mode"] and adv["invalid_time"] and adv["users_registered"] == 1


def test_real_pairing_advertisement():
    # real advertisement seen while "P" blinked
    adv = p.parse_advertisement(bytes.fromhex("0108000000"))
    assert adv["adv_type"] == 1 and adv["pairing_mode"] and not adv["invalid_time"]
