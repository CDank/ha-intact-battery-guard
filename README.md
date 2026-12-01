# intAct Battery Guard for Home Assistant

Custom integration for the intAct Battery Guard (BM6-compatible) over Bluetooth LE.
It uses the Home Assistant Bluetooth stack, so local adapters and ESPHome Bluetooth proxies
with `active: true` both work. For every connection Home Assistant picks the proxy with the
best signal and a free slot. No custom ESP32 firmware is needed.

## Installation via HACS

1. HACS → three-dot menu → **Custom repositories**
2. Repository URL `https://github.com/CDank/ha-intact-battery-guard`, category **Integration**
3. Download "intAct Battery Guard" and restart Home Assistant
4. Settings → Devices & services: the device is discovered automatically ("Battery Guard xx:xx").
   Alternatively choose "Add integration" and set it up manually.

HACS notifies you about updates whenever a new GitHub release is published.

Manual installation also works: copy `custom_components/intact_battery_guard` to
`<config>/custom_components/`.

## Setup

- **AES key** (32 hex characters): it is embedded in the vendor app and not part of this repository.
  For the BM6 / Battery Guard it is documented in the write-up
  [Reverse engineering the BM6](https://www.tarball.ca/posts/reverse-engineering-the-bm6-ble-battery-monitor/).
  When you add further devices, the key of the first one is suggested.
- **Battery type:** lead acid, AGM or lithium.
- Key and battery type can be changed later: three-dot menu of the entry → **Reconfigure**.

## Requirements

- An adapter or ESPHome proxy with active connections within range of the device.
  Shelly devices and BK72xx boards do not work because they can only receive advertisements.
- Close the vendor app and any other connection. The device most likely accepts only one GATT connection.

## Entities

Voltage, state of charge (SOC), temperature, "Charging" (voltage above roughly 13.3 V), and the
diagnostic counters for voltage rises and voltage drops.

## Behavior

Each poll connects, runs the handshake (6 writes), discards notifications 1 to 5, evaluates the
first valid one and disconnects. This takes about 8 s. The default interval is 60 s and can be
changed under "Configure". Between polls the proxy slot stays free.

The icon is shown from Home Assistant 2026.3 on (local brand images).

## Known limitations

- Only battery types with the 6-write handshake are supported. For the "intelligent/manual" types
  the reference firmware also sends only 6 writes, although its README mentions 7.
- No permanent connection, so no per-second values.

## Development

```bash
pip install cryptography pytest
python -m pytest tests
```

## License and credits

MIT, see `LICENSE`. The protocol is based on the analysis in
[Waldmensch1/BatteryGuard](https://github.com/Waldmensch1/BatteryGuard) (MIT) and
[tarball.ca](https://www.tarball.ca/posts/reverse-engineering-the-bm6-ble-battery-monitor/).
Not a product of intAct. Names and trademarks belong to their respective owners.
