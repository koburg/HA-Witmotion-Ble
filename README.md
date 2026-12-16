---
title: WitMotion BLE for Home Assistant
---

## Status

This repository is a work in progress. It does not yet contain an installable integration. Discovery and operation have not been verified against a WT9011DCL-BT50.

## Goal

Build a Home Assistant Marketplace custom integration for WitMotion Bluetooth Low Energy sensors, initially targeting the WT9011DCL-BT50. The integration should discover compatible devices and use Home Assistant's existing Bluetooth adapters or connectable Bluetooth proxies.

## Research

- [WitMotion's BLE 5.0 SDK](https://github.com/WITMOTION/WitBluetooth_BWT901BLE5_0) contains a Python example for a BLE 5.0 sensor. Its example uses an active GATT connection and notifications for acceleration, angular velocity and angles; compatibility with the WT9011DCL-BT50 must be verified on a device.
- [Home Assistant Bluetooth integration development](https://contributors.home-assistant.io/core/integrations/bluetooth/#best-practices) describes using its shared scanners and connection management instead of starting another scanner.
- [Marketplace custom integrations](https://contributors.home-assistant.io/marketplace/guides/integrations/) describes repository structure, metadata and validation requirements. Inclusion in the public catalog requires a separate review.

## Outstanding work

Implement and test discovery, connection/reconnection, parsing, Home Assistant entities, configuration flow and Marketplace packaging. Validate supported advertising identifiers, packet formats and measurements with actual hardware before claiming model support.
