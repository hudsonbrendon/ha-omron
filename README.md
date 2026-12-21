<p align="center">
  <img src="custom_components/omron/brand/logo@2x.png" alt="OMRON" height="128">
</p>

# OMRON for Home Assistant

[![Tests](https://github.com/hudsonbrendon/ha-omron/actions/workflows/tests.yml/badge.svg)](https://github.com/hudsonbrendon/ha-omron/actions/workflows/tests.yml)
[![Hassfest](https://github.com/hudsonbrendon/ha-omron/actions/workflows/hassfest.yml/badge.svg)](https://github.com/hudsonbrendon/ha-omron/actions/workflows/hassfest.yml)
[![HACS](https://github.com/hudsonbrendon/ha-omron/actions/workflows/validate.yml/badge.svg)](https://github.com/hudsonbrendon/ha-omron/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/hudsonbrendon/ha-omron?sort=semver)](https://github.com/hudsonbrendon/ha-omron/releases)
[![Downloads](https://img.shields.io/github/downloads/hudsonbrendon/ha-omron/total)](https://github.com/hudsonbrendon/ha-omron/releases)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.12.0%2B-18BCF2?logo=homeassistant&logoColor=white)](https://www.home-assistant.io/)
[![License](https://img.shields.io/github/license/hudsonbrendon/ha-omron)](LICENSE)

Fully local (Bluetooth) integration for **OMRON HEM-7156T** blood pressure monitors (-BR, -LA, -AP and -AAP
variants), built by reverse engineering the OMRON connect app. No cloud and no OMRON account.

## Features

- Pairs from Home Assistant itself (stores a Home Assistant key in the monitor).
- After every measurement the monitor advertises; Home Assistant connects within seconds, reads the stored
  readings, keeps the history and sets the monitor clock.
- Sensors: systolic pressure, diastolic pressure, pulse, mean arterial pressure, classification (AHA), last
  measurement, stored readings, readings on the monitor, monitor clock, last sync and signal.
- Binary sensors: irregular heartbeat and body movement (last measurement).
- Long-term statistics at the real measurement time (`omron:<mac>_systolic`, `_diastolic`, `_pulse`).
- An `omron_measurement` event for every new reading (with all fields), for automations.

## Installation

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=hudsonbrendon&repository=ha-omron&category=integration)
[![Add integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=omron)

1. Install through HACS (custom repository) and restart Home Assistant.
2. With the monitor off, hold the **Bluetooth** button until a **blinking "P"** shows up.
3. Home Assistant discovers the monitor; open the discovery and press **Submit** while "P" is blinking.

That's it: just measure. Readings arrive on their own when the monitor advertises after a measurement (or after
a short press on the Bluetooth button). Once paired with Home Assistant, the OMRON connect app has to pair again.

## Limitations

- A **local** Home Assistant Bluetooth adapter must be in range of the monitor: the key and the BLE bond live in
  the host's BlueZ, so ESPHome Bluetooth proxies cannot talk to it.
- Tested with the HEM-7156T-BR; the other variants share the same memory map but were not tested.

## Protocol

See [docs/PROTOCOL.md](docs/PROTOCOL.md).
