"""OMRON WLS3.0 ("WLP") BLE protocol for the HEM-7156T family.

Reverse-engineered from OMRON connect 2026.11.26 (jp.co.omron.healthcare.communicationlibrary
.ohq.OHQWlCommand / OHQBleWlpDevice) and the device definition files the app downloads from
storage.googleapis.com/ohq-device-config-files-prod/<uuid>/0000/065D/ (HEM-7156T-BR). See
docs/PROTOCOL.md. Pure Python: no Home Assistant imports, so it is unit-testable.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

MANUFACTURER_ID = 0x020E  # OMRON Healthcare (526)
SERVICE = "ecbe3980-c9a2-11e1-b1bd-0002a5d5c51b"
UNLOCK = "b305b680-aee7-11e1-a730-0002a5d5c51b"
TX = (
    "db5b55e0-aee7-11e1-965e-0002a5d5c51b",
    "e0b8a060-aee7-11e1-92f4-0002a5d5c51b",
    "0ae12b00-aee8-11e1-a192-0002a5d5c51b",
    "10e1ba60-aee8-11e1-89e5-0002a5d5c51b",
)
RX = (
    "49123040-aee8-11e1-a74d-0002a5d5c51b",
    "4d0bf320-aee8-11e1-a0d9-0002a5d5c51b",
    "5128ce60-aee8-11e1-b84b-0002a5d5c51b",
    "560f1420-aee8-11e1-8184-0002a5d5c51b",
)

# category 0000 (blood pressure); all four share the same memory map (DeviceConfig.sys + *.json).
MODELS = {0x047A: "HEM-7156T-AAP", 0x057A: "HEM-7156T-AP", 0x065D: "HEM-7156T-BR", 0x067A: "HEM-7156T-LA"}

# EEPROM layout (DeviceConfig.sys [memory_map]; addresses are hex, sizes decimal).
SETTINGS_READ = 0x10
SETTINGS_WRITE = 0x54
SETTINGS_LEN = SETTINGS_WRITE - SETTINGS_READ  # 0x44
# The monitor answers result 0xE3 (no data) to reads that do not match its blocks exactly
# (DeviceConfig.sys: index 0x10/16, info 0x20 = 14 + 14 + 16). 0x4C..0x53 is never read.
SETTINGS_BLOCKS = ((0x10, 16), (0x20, 14), (0x2E, 14), (0x3C, 16))
CLOCK_BLOCK = 0x2C  # index_setting_info block 3: 14 data bytes + sum8 + 0x00
RECORDS_ADDR = 0x98
RECORD_SIZE = 16
RECORD_SLOTS = 60

START = bytes.fromhex("0800000000100018")
END = bytes.fromhex("080f000000000007")
UNLOCK_PROGRAM = b"\x02" + b"\x00" * 16  # -> 82 00 only while "P" blinks
UNLOCK_REGISTER = 0x00  # 00 + key -> 80 00
UNLOCK_AUTH = 0x01  # 01 + key -> 81 00

_NAME = re.compile(r"^BLE[sS]mart_([0-9a-fA-F]{4})([0-9a-fA-F]{4})")


class OmronError(Exception):
    """Protocol-level failure (bad key, unexpected frame, timeout)."""


class NoDataError(OmronError):
    """Read answered with a result code and no data (0xE3 bad block, 0xE4 empty slot)."""


def bcc(data: bytes) -> int:
    x = 0
    for b in data:
        x ^= b
    return x


def read_cmd(addr: int, size: int) -> bytes:
    c = bytes([8, 1, 0, addr >> 8, addr & 0xFF, size])
    return c + bytes([0, bcc(c)])


def write_cmd(addr: int, data: bytes) -> bytes:
    c = bytes([len(data) + 8, 1, 0xC0, addr >> 8, addr & 0xFF, len(data)]) + data
    return c + bytes([0, bcc(c)])


def parse_name(name: str | None) -> tuple[int, int] | None:
    """BLEsmart_CCCCMMMM... -> (category, model id), as OGSC e0.b() does."""
    m = _NAME.match(name or "")
    return (int(m[1], 16), int(m[2], 16)) if m else None


def model_name(name: str | None) -> str | None:
    ids = parse_name(name)
    if ids is None:
        return None
    return MODELS.get(ids[1], f"OMRON {ids[0]:04X}/{ids[1]:04X}")


def parse_advertisement(msd: bytes) -> dict[str, Any]:
    """Manufacturer data (company id stripped) -> flags, per OHQBleManager.a().

    The app decodes types 3/8/9/10; the HEM-7156T-BR sends type 1 (`01 08 00 00 00` while "P"
    blinks), so the shared flag bits are decoded for every type.
    """
    if len(msd) < 2:
        return {}
    kind, flags = msd[0], msd[1]
    out: dict[str, Any] = {
        "adv_type": kind,
        "users_registered": flags & 3,
        "invalid_time": bool(flags & 0x04),
        "pairing_mode": bool(flags & 0x08),
    }
    if kind in (8, 9, 10):
        out |= {"streaming": bool(flags & 0x10), "forced_transfer": bool(flags & 0x40)}
    return out


def _u16(b: bytes, off: int) -> int:
    return int.from_bytes(b[off : off + 2], "little")


@dataclass(frozen=True, slots=True)
class Measurement:
    """One record of VitalDataIndexes.json (byteOrder 1 = little endian, bits from LSB)."""

    time: datetime | None
    systolic: int  # 0001, byte0 + 25
    diastolic: int  # 0002
    pulse: int  # 0003
    irregular_heartbeat: bool  # 0006 -> OMRONVitalDataIrregularFlagKey
    body_movement: bool  # 0007 -> OMRONVitalDataMovementFlagKey
    cuff_flag: bool  # 0008 -> OMRONVitalDataCuffFlagKey
    extra: dict[str, int]  # 000A/000B/000C: present in the map, not shown by the app
    sequence: int
    raw: str

    @property
    def key(self) -> str:
        return f"{self.time.isoformat() if self.time else self.sequence}|{self.systolic}|{self.diastolic}|{self.pulse}"

    def as_dict(self) -> dict[str, Any]:
        return {
            "time": self.time.isoformat() if self.time else None,
            "systolic": self.systolic,
            "diastolic": self.diastolic,
            "pulse": self.pulse,
            "irregular_heartbeat": self.irregular_heartbeat,
            "body_movement": self.body_movement,
            "cuff_flag": self.cuff_flag,
            "extra": self.extra,
            "sequence": self.sequence,
            "raw": self.raw,
        }


def parse_record(r: bytes) -> Measurement | None:
    if len(r) != RECORD_SIZE or r in (b"\xff" * RECORD_SIZE, b"\x00" * RECORD_SIZE):
        return None
    w4, w6 = _u16(r, 4), _u16(r, 6)
    try:
        when: datetime | None = datetime(
            2000 + (r[3] & 0x3F), (w4 >> 10) & 0x0F, (w4 >> 5) & 0x1F, w4 & 0x1F, (w6 >> 6) & 0x3F, min(w6 & 0x3F, 59)
        )
    except ValueError:  # getNoTimeData=1: the device keeps readings taken before the clock was set
        when = None
    bit14, bit15 = (w4 >> 14) & 1, (w4 >> 15) & 1
    return Measurement(
        time=when,
        systolic=r[0] + 25,
        diastolic=r[1],
        pulse=r[2],
        irregular_heartbeat=bool(bit14),
        # 0007 = convert{1:0,2:1,3:0}(bit15*2 + bit14): movement only counts without IHB.
        body_movement=bool(bit15 and not bit14),
        cuff_flag=bool((w6 >> 12) & 1),
        extra={"0x000A": (w6 >> 14) & 3, "0x000B": r[9] & 0x0F, "0x000C": r[9] >> 4},
        sequence=_u16(r, 10),
        raw=r.hex(),
    )


def parse_records(data: bytes) -> list[Measurement]:
    out = [parse_record(data[i : i + RECORD_SIZE]) for i in range(0, len(data) - RECORD_SIZE + 1, RECORD_SIZE)]
    return [m for m in out if m]


def parse_settings(s: bytes) -> dict[str, Any]:
    """Settings area 0x10..0x54 (SettingReadIndex.json, offsets relative to 0x10)."""
    out: dict[str, Any] = {
        "latest_slot": s[0],  # index_1_data_pointer, low byte (OF00000011111111)
        "unsent": s[4] if s[5] & 0x80 == 0 else 0,  # 0x8000 = cleared
        "settings_raw": s.hex(),
    }
    y, mo, d, h, mi, se = s[52:58]
    try:
        out["device_time"] = datetime(2000 + y, mo, d, h, mi, min(se, 59))
    except ValueError:
        out["device_time"] = None
    return out


def clock_block(settings: bytes, now: datetime) -> bytes:
    """Block 3 rewritten with `now` (SettingWriteIndex 100E) + its 8-bit sum checksum."""
    block = bytearray(settings[CLOCK_BLOCK : CLOCK_BLOCK + 16])
    block[8:14] = bytes([now.year - 2000, now.month, now.day, now.hour, now.minute, now.second])
    block[14] = sum(block[:14]) & 0xFF
    block[15] = 0
    return bytes(block)


class OmronLink:
    """Frames over a connected bleak client: 4 TX/RX characteristics of 16 bytes each."""

    def __init__(self, client: Any, timeout: float = 3.0) -> None:
        self.client = client
        self.timeout = timeout
        self._buf: list[bytes | None] = [None] * 4
        self._frame: asyncio.Future[bytes] | None = None
        self._unlock: asyncio.Queue[bytes] = asyncio.Queue()

    def _on_rx(self, char: Any, data: bytearray) -> None:
        uuid = str(getattr(char, "uuid", char)).lower()
        if uuid not in RX:
            return
        self._buf[RX.index(uuid)] = bytes(data)
        first = self._buf[0]
        if first is None:
            return
        need = (first[0] + 15) // 16
        if any(self._buf[i] is None for i in range(need)):
            return
        frame = b"".join(self._buf[i] or b"" for i in range(need))[: first[0]]
        self._buf = [None] * 4
        if self._frame and not self._frame.done():
            if bcc(frame):
                self._frame.set_exception(OmronError(f"bad checksum {frame.hex()}"))
            else:
                self._frame.set_result(frame)

    async def _unlock_write(self, payload: bytes) -> bytes:
        while not self._unlock.empty():
            self._unlock.get_nowait()
        await self.client.write_gatt_char(UNLOCK, payload, response=True)
        try:
            return await asyncio.wait_for(self._unlock.get(), 5)
        except TimeoutError as err:
            raise OmronError("no answer on the unlock characteristic") from err

    async def open_unlock(self) -> None:
        await self.client.start_notify(UNLOCK, lambda _c, d: self._unlock.put_nowait(bytes(d)))

    async def program_key(self, key: bytes, attempts: int = 10) -> None:
        """Pairing mode only: enter key programming (02) and store our 16-byte key (00)."""
        await self.open_unlock()
        await self.client.start_notify(RX[0], self._on_rx)  # makes the device ask for bonding
        answer = b""
        for _ in range(attempts):
            answer = await self._unlock_write(UNLOCK_PROGRAM)
            if answer[:2] == b"\x82\x00":
                break
            await asyncio.sleep(1)
        else:
            raise OmronError(f"device not in pairing mode (answer {answer.hex()})")
        answer = await self._unlock_write(bytes([UNLOCK_REGISTER]) + key)
        if answer[:2] != b"\x80\x00":
            raise OmronError(f"key not accepted ({answer.hex()})")
        # A START/END session afterwards is what makes the monitor keep the key
        # (omblepy does the same; without it the next auth answers 81 04).
        for uuid in RX[1:]:
            await self.client.start_notify(uuid, self._on_rx)
        await self.command(START)
        await self.command(END)

    async def authenticate(self, key: bytes, attempts: int = 8) -> None:
        # 81 04 also comes back while the bonded link is still being encrypted: retry.
        answer = b""
        for _ in range(attempts):
            answer = await self._unlock_write(bytes([UNLOCK_AUTH]) + key)
            if answer[:2] == b"\x81\x00":
                return
            await asyncio.sleep(1)
        raise OmronError(f"key rejected ({answer.hex()}); pair again")

    async def command(self, cmd: bytes, retries: int = 4) -> bytes:
        loop = asyncio.get_running_loop()
        for _ in range(retries):
            self._buf = [None] * 4
            self._frame = loop.create_future()
            for i in range(0, len(cmd), 16):
                await self.client.write_gatt_char(TX[i // 16], cmd[i : i + 16], response=True)
            try:
                return await asyncio.wait_for(self._frame, self.timeout)
            except TimeoutError:
                continue
        raise OmronError(f"no answer to {cmd.hex()}")

    async def read(self, addr: int, size: int, block: int = 0x10) -> bytes:
        out = bytearray()
        while size:
            n = min(size, block)
            frame = await self.command(read_cmd(addr, n))
            if frame[1:3] != b"\x81\x00" or frame[3:5] != bytes([addr >> 8, addr & 0xFF]):
                raise OmronError(f"bad read answer at {addr:#x} ({frame.hex()})")
            if frame[0] < 8 + n:
                raise NoDataError(f"no data at {addr:#x} (result {frame[-2]:#x})")
            out += frame[6 : 6 + n]
            addr += n
            size -= n
        return bytes(out)

    async def write(self, addr: int, data: bytes) -> None:
        frame = await self.command(write_cmd(addr, data))
        if frame[1:3] != b"\x81\xc0":
            raise OmronError(f"bad write answer {frame.hex()}")

    async def sync(self, key: bytes, now: datetime | None) -> tuple[dict[str, Any], list[Measurement]]:
        """Authenticate, read settings + all 60 slots, optionally set the clock, end the session."""
        await self.open_unlock()
        for uuid in RX:  # RX notify first: makes the monitor request link encryption
            await self.client.start_notify(uuid, self._on_rx)
        await self.authenticate(key)
        frame = await self.command(START)
        if frame[1:3] != b"\x80\x00":
            raise OmronError(f"bad start answer {frame.hex()}")
        try:
            settings = bytearray(SETTINGS_LEN)
            for addr, size in SETTINGS_BLOCKS:
                settings[addr - SETTINGS_READ : addr - SETTINGS_READ + size] = await self.read(addr, size)
            settings = bytes(settings)
            # One slot per read, like the app. Slots fill from 0; the first empty one
            # (result 0xE4) ends the list. ponytail: assumes no gaps; a full ring never hits E4.
            raw = bytearray()
            for slot in range(RECORD_SLOTS):
                try:
                    raw += await self.read(RECORDS_ADDR + slot * RECORD_SIZE, RECORD_SIZE)
                except NoDataError:
                    break
            records = parse_records(bytes(raw))
            info = parse_settings(settings)
            if now is not None:
                try:
                    await self.write(SETTINGS_WRITE + CLOCK_BLOCK, clock_block(settings, now))
                    info["time_set"] = now
                except OmronError as err:  # keep the readings even if the clock write is refused
                    info["clock_error"] = str(err)
        finally:
            frame = await self.command(END)  # always close, or the monitor stays busy
        if frame[1:3] != b"\x8f\x00" or frame[6]:
            raise OmronError(f"device reported error at end ({frame.hex()})")
        return info, records
