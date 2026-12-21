# OMRON HEM-7156T — protocol notes

Sources: OMRON connect `com.omronhealthcare.omronconnect` 2026.11.26, decompiled with jadx/REA; the official
device definition files from OMRON's public bucket; omblepy (`deviceSpecific/hem-7156t.py`) as an independent
cross-check. REA evidence (headless jadx, APK sha256 `bee04b74…aca53`): `OHQWlCommand.k` = createSingleAccess,
`ev_bfa13bbc…e322b1`. Legend: ✅ seen on a real device · 📄 read in the app/definitions · ❓ unconfirmed.

## Device

- ✅ Tested with a HEM-7156T-BR (`0000/065D`) on a local Home Assistant Bluetooth adapter (BlueZ).
- ✅ Pairing-mode ("P") advertisement: 16-bit service `0x1810` (Blood Pressure), manufacturer `0x020E` = `01 08 00 00 00`.
- 📄 In the app: group 1402 = `0000/057A` (HEM-7156T-AP). Variants sharing the same memory map: `047A` (-AAP),
  `057A` (-AP), `065D` (**-BR**), `067A` (-LA). The `BLEsmart_CCCCMMMM…` name carries category and model.

## Advertisement (manufacturer 0x020E, after the company id) — `OHQBleManager.a()`

| byte | content |
|---|---|
| 0 | type (the app decodes 3/8/9/10; the -BR sends 1) |
| 1 | bits 0-1 registered users · 0x04 invalid clock · 0x08 **pairing mode** · 0x10 streaming · 0x40 forced transfer |

✅ Outside pairing mode the -BR sends `01 00 NN 00 NN`; NN tracked the number of stored readings (1, then 2).

## Definitions (EEPROM memory map) — cloud, no login

`definitionfileslibrarykt/a.java`: two AES-CBC keys embedded in the app decrypt the base URL
`https://storage.googleapis.com/ohq-device-config-files-prod/6db1d0bc-f742-4779-ad67-f13dbb77fb66/`.
Files per model: `<category>/<model>/{DeviceConfig.sys, OtherInfo.json, SettingReadIndex.json,
SettingWriteIndex.json, VitalDataIndexes.json}` (1666 files, 333 models; `?prefix=` listing is open).

HEM-7156T (`connect_type=WLS3.0`, 1 user, `byteOrder=1` = little endian, bits counted from the LSB):

- Settings: read at `0x10`, write at `0x54` (0x44 bytes). JSON offsets are relative to `0x10`.
  ✅ Reads must match the `DeviceConfig.sys` blocks exactly: `0x10`/16, `0x20`/14, `0x2E`/14, `0x3C`/16
  (`0x4C..0x53` is never read). Any other read comes back as an 8-byte frame with no data and result `E3`.
  - `0x10+0`: last slot pointer (0..59) · `+4`: unsent count (`0x8000` = cleared)
  - block 3 (`+0x2C`, 16 B): 14 data bytes + 8-bit sum + `00`. Clock (ID 1001/100E) at `+52..57`
    (year−2000, month, day, hour, minute, second). Written at `0x54+0x2C`. 📄 checksum in `h0.s()` mode 0.
- Readings: 60 × 16 B starting at `0x98`:

| bytes | field (OMRON code) |
|---|---|
| 0 | systolic − 25 (0001) |
| 1 | diastolic (0002) |
| 2 | pulse (0003) |
| 3 bits 0-5 | year − 2000 |
| 4-5 (LE) | bits 0-4 hour · 5-9 day · 10-13 month · 14 irregular heartbeat (0006) · 15 body movement (0007, only without IHB) |
| 6-7 (LE) | bits 0-5 second · 6-11 minute · 12 CuffFlag (0008) · 14-15 code 000A ❓ |
| 9 | nibbles 000B / 000C ❓ (not shown by the app) |
| 10-11 (LE) | sequence number |

✅ Read one slot at a time (`0x98 + 16·i`, 16 B), like the app. A slot that was never used answers result `E4`
(no data); slots fill from 0, so the first `E4` ends the list. An erased slot is `FF`×16. Readings without a valid
clock are kept (`getNoTimeData=1`). ✅ Values matched the monitor's display (112/68, pulse 70).

## GATT (service `ecbe3980-c9a2-11e1-b1bd-0002a5d5c51b`) — `OHQBleWlpDevice`, `OHQWlCommand`

- TX (write): `db5b55e0…`, `e0b8a060…`, `0ae12b00…`, `10e1ba60…` — frames split into 16 B chunks.
- RX (notify): `49123040…`, `4d0bf320…`, `5128ce60…`, `560f1420…` — reassembled by byte 0 (length); frame XOR = 0.
- Key/unlock `b305b680-aee7-11e1-a730-0002a5d5c51b` (notify + write):
  - `02` + 16×`00` → `82 00`: enter key programming (only while "P" blinks)
  - `00` + key(16) → `80 00`: store the key (the app uses one per phone; Home Assistant generates its own)
  - `01` + key(16) → `81 00`: authenticate the session
- Frames (BCC = XOR):
  - start `08 00 00 00 00 10 00 18` → `.. 80 00 ..`
  - read `08 01 00 AH AL N 00 BCC` → `len 81 00 AH AL N data… 00 BCC`
  - write `len 01 C0 AH AL N data… 00 BCC` → `.. 81 C0 ..`
  - end `08 0F 00 00 00 00 00 07` → `.. 8F 00 .. status`
  - result in the second-to-last byte (`data_response_result_byte_offset=-2`): `00` ok, `E3` bad block, `E4` empty.

### Verified on the device (✅)

- Storing the key needs a **bonded BLE link** (without a bond, `02` answers `82 08`). It worked when pairing before
  connecting (`BleakClient(pair=True)`); calling `pair()` after connecting failed with `AuthenticationFailed`.
- After `80 00` a start/end session is required; without it the key is not kept (the next `01` answers `81 04`).
- `81 04` also shows up while the bonded link is not encrypted yet: enable RX notifications before `01` and retry.
- The bond lives in BlueZ on the local adapter, so **ESPHome proxies cannot be used** (`ESP_GATT_ERROR`). The
  integration only connects through a local adapter, bypassing Home Assistant's client wrapper, which picks the
  path by RSSI.
- After a measurement the monitor advertises for a few seconds and accepts a connection; the automatic sync
  connects about 5 s later. A short press on the Bluetooth button also opens a transfer window.
- Clock: the block 3 write at `0x80` was accepted without error (the clock was already right, so the change itself
  was not observed).

Newer devices use the OHQ stack with native AES-CCM (`libnativeOmsec.so`, service `0xFE4A`); the HEM-7156T does not.

## OMRON connect cloud (mapped, not used by the integration)

Summary: "Voltron" app → `https://vlt-mobile-api.prd.us.ohiomron.com/prd`,
`POST login {emailAddress,password,country,app:"OCM"}` → `accessToken` (raw `Authorization` header, no Bearer;
POSTs carry `Checksum: sha256(body)`), readings via `GET sync/bp?nextpaginationKey&lastSyncedTime&phoneIdentifier`.
❓ Brazil is `Enabled:false` in that app (NA region); the Asian app (Kii backend) accepts BR, but through RPCs that
were not decoded. The integration is 100% local: the cloud only provides the memory map above.
