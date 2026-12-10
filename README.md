# NFC Seat Allocation System

A real-time NFC seat-detection system, built from a single-device prototype up to a
scalable multi-seat setup with a live web dashboard. NFC cards are scanned at each
seat, and check-in / check-out events flow over the network to a central allocator
and dashboard that update a venue seat map in real time.

**Result:** two networked seat nodes on a framework built to add more, with under 1 second from a card tap to the dashboard updating.

<p align="center">
  <img src="images/seat_unit.jpg" alt="Seat unit: a PN532 NFC reader in the lid of a card housing, wired to an ESP32" width="300">
  <img src="images/flipper_prototype.jpg" alt="Flipper Zero proof of concept running the NFC scanner app next to the Python Bluetooth listener" width="400">
</p>

This was a team project in which I led the technical development. The repository
contains the core of the system across its phases; a couple of later experiments
(an iPhone-tag OLED greeting unit, and integration into a separate study-space app)
are described below but not all included here.

## How it works

```
NFC card  →  reader (Flipper Zero or ESP32 + PN532)  →  network  →  allocator + dashboard
```

A card tap is read by a scanner, which publishes a small JSON event
(`{"seat": "1", "uid": "...", "event": "checkin"}`). A Python allocator and a web
dashboard both subscribe to those events and update the seat map live.

## Repository contents

### `esp32-mqtt/` — the scalable version
The main system. One ESP32 + PN532 NFC reader per seat publishes check-in/checkout
events over WiFi to a HiveMQ MQTT broker.

- **`nfc_mqtt_seat_allocator.py`** — Python service that subscribes to the broker,
  allocates and frees seats as cards are tapped, and writes the current map to
  `seats.txt`.
- **`seat_dashboard.html`** — a browser dashboard that connects to the broker over
  WebSocket and shows a live, colour-coded seat grid with an event log and occupancy
  stats.
- **`config.example.py`** — template for your broker credentials (see setup below).

### `flipper-prototype/` — the original proof-of-concept
The first version, built on a Flipper Zero before scaling up to networked ESP32s.

- **`flipper_nfc_listener.py`** — connects to the Flipper Zero over Bluetooth LE,
  receives scanned card data, and allocates seats from the terminal.
- **`nfc_bt_scanner.fap`** — the compiled Flipper application.

## Setup (ESP32 / MQTT version)

1. Install the Python dependency:
   ```bash
   pip install paho-mqtt
   ```
2. Set up your broker credentials:
   ```bash
   cd esp32-mqtt
   cp config.example.py config.py
   ```
   Then edit `config.py` with your own HiveMQ host, username, and password.
   `config.py` is gitignored, so your credentials are never committed.
3. Run the allocator:
   ```bash
   python nfc_mqtt_seat_allocator.py
   ```
4. Open `seat_dashboard.html` in a browser. Fill in the same broker details at the
   top of the file's script section (marked with `YOUR_...` placeholders), then click
   **Connect**.

## Setup (Flipper prototype)

```bash
pip install bleak
cd flipper-prototype
python flipper_nfc_listener.py --list          # find your Flipper's Bluetooth address
python flipper_nfc_listener.py --address XX:XX:XX:XX:XX:XX
```

## Engineering notes

The interesting part of this project was getting a reliable end-to-end pipeline
working across very different layers. A few of the problems solved along the way:

- **Firmware / BLE:** finding the Flipper's real serial-service UUIDs from the
  firmware source, and fixing Bluetooth-before-NFC start-up ordering to avoid
  deadlocks.
- **Async handling:** the terminal prompt originally blocked the async BLE callback;
  this was fixed by moving user input onto a separate worker thread with a queue.
- **Networking:** university WiFi (WPA2-Enterprise) isn't supported by the ESP32, so
  a phone hotspot was used for the networked version.
- **Hardware I2C:** getting the PN532 readers onto I2C reliably (DIP-switch config and
  driver quirks).

## Tech used

C / Arduino C++ (ESP32 firmware), MicroPython (early display experiments), Python
(BLE listener, MQTT allocator), HTML / JavaScript (dashboard), MQTT via HiveMQ,
Web Bluetooth, and the ESP32 + PN532 hardware stack.

## Note on scope

This repository focuses on the core scanning, allocation, and dashboard code. Two
further experiments were part of the wider project: an iPhone NFC-tag greeting unit
using a Heltec ESP32 with an OLED display, and integration of the live seat feed into
a separate React/TypeScript study-space app. Those are described here for context but
are not all included in this repository.
