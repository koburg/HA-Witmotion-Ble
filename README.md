---
title: WitMotion BLE for Home Assistant
---

## Status

This is an experimental custom integration. It has not yet been tested with a physical WT9011DCL-BT50, and compatibility with other models is not guaranteed. Please report your sensor's model and Bluetooth advertising name if discovery or readings do not work.

## Features

- Bluetooth discovery for devices advertising names beginning with `WT9` or `BWT9`. Renamed sensors may not match.
- Uses Home Assistant's Bluetooth integration, including connectable Bluetooth proxies. A continuous connection is required; Bluetooth Classic and passive-only proxies are not supported.
- Acceleration X/Y/Z in m/s², angular velocity X/Y/Z in °/s, and angles X/Y/Z in degrees, from the BLE 5.0 streaming frame. Entity updates are limited to approximately once per second.
- Battery percentage, estimated from battery voltage using the [WT9011DCL-BT50 voltage thresholds](https://github.com/ben-wes/pd-witsensor). It is requested every five minutes and becomes unavailable if no valid response arrives for 15 minutes; the sensor may not answer while streaming.
- Reads the sensor's output mode before publishing measurements. Only mode 0 (acceleration, angular velocity and angles) is supported; other modes remain unavailable to avoid incorrect readings. Set the mode in the WitMotion application if necessary.
- Automatic reconnection and unavailable states when the sensor stops sending data.

## Installation

Requires Home Assistant 2026.12 or newer and a working, connectable Bluetooth adapter or proxy. Disconnect other applications from the sensor before setup.

1. In Home Assistant's Marketplace, add `https://github.com/koburg/HA-Witmotion-Ble` as a custom repository in the integration category and install it. This repository is not in the public Marketplace catalog.
2. Switch on the sensor near a connectable Bluetooth adapter. Under **Settings > Devices & services**, accept the discovered WitMotion device, or choose **Add integration > WitMotion BLE** and select it.
3. If the device is not found, check its Bluetooth advertising name and adapter/proxy connection capability. See [Bluetooth troubleshooting](https://www.home-assistant.io/integrations/bluetooth/#troubleshooting).

## Protocol and limitations

The decoder implements the streaming format illustrated by [WitMotion's BLE 5.0 SDK](https://github.com/WITMOTION/WitBluetooth_BWT901BLE5_0), independently of the SDK. It does not configure or calibrate sensors, request magnetic data, or support every WitMotion protocol. Actual battery reporting, device compatibility and measurement accuracy require hardware verification.

## Development

Install the test dependencies from `requirements_test.txt` in a Python 3.14 virtual environment and run `pytest`. For Home Assistant's packaging requirements, see [publishing custom integrations](https://contributors.home-assistant.io/marketplace/guides/integrations/).
