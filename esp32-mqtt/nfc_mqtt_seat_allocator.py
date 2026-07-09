#!/usr/bin/env python3
"""
NFC Seat Allocator — MQTT Presence version
===========================================
Subscribes to HiveMQ and automatically allocates/frees seats
based on checkin/checkout events from ESP32 NFC readers.

Requirements:
    pip install paho-mqtt

Usage:
    python nfc_mqtt_seat_allocator.py

Note:
    Copy config.example.py to config.py and fill in your own broker
    details before running. config.py is gitignored so credentials
    never get committed.
"""

import json
import sys
import os
from datetime import datetime

try:
    import paho.mqtt.client as mqtt
except ImportError:
    print("ERROR: paho-mqtt is not installed. Run:  pip install paho-mqtt")
    sys.exit(1)

try:
    from config import MQTT_HOST, MQTT_PORT, MQTT_USER, MQTT_PASS, MQTT_TOPIC
except ImportError:
    print("ERROR: config.py not found. Copy config.example.py to config.py "
          "and fill in your broker details.")
    sys.exit(1)

# ── Auto output file ───────────────────────────────────
SEATS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seats.txt")

# ── Seat map ───────────────────────────────────────────
seats = {
    "1":  None, "2":  None, "3":  None, "4":  None,
    "5":  None, "6":  None, "7":  None, "8":  None,
    "9":  None, "10": None, "11": None, "12": None,
}

event_count = 0


def ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


def save_seats():
    with open(SEATS_FILE, "w", encoding="utf-8") as f:
        f.write(f"Seat Allocation — Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write("=" * 40 + "\n\n")
        for seat in sorted(seats, key=lambda x: int(x)):
            occupant = seats[seat] or "empty"
            f.write(f"  Seat {seat}: {occupant}\n")
        f.write("\n" + "=" * 40 + "\n")
        occupied = sum(1 for v in seats.values() if v is not None)
        f.write(f"  Occupied: {occupied} / {len(seats)}\n")


def print_seat_map():
    print("\n  Current seat allocation:")
    print("  " + "─" * 30)
    for seat in sorted(seats, key=lambda x: int(x)):
        occupant = seats[seat] or "empty"
        print(f"    Seat {seat}: {occupant}")
    print("  " + "─" * 30)
    occupied = sum(1 for v in seats.values() if v is not None)
    print(f"  Occupied: {occupied} / {len(seats)}")
    print(f"  Saved to: {SEATS_FILE}\n")


def handle_checkin(seat, uid):
    if seat not in seats:
        print(f"  WARNING: Unknown seat '{seat}' — add it to the seats dictionary")
        return

    if seats[seat] is not None:
        print(f"  WARNING: Seat {seat} already occupied by {seats[seat]}")
        return

    seats[seat] = f"User {uid} (checked in: {ts()})"
    print(f"  ✓ Seat {seat} checked in — User {uid}")
    save_seats()
    print_seat_map()


def handle_checkout(seat, uid):
    if seat not in seats:
        print(f"  WARNING: Unknown seat '{seat}'")
        return

    if seats[seat] is None:
        print(f"  WARNING: Seat {seat} was already empty")
        return

    seats[seat] = None
    print(f"  ✓ Seat {seat} checked out — User {uid}")
    save_seats()
    print_seat_map()


def on_connect(client, userdata, flags, rc, properties=None):
    if rc == 0:
        print(f"[{ts()}] Connected to HiveMQ broker")
        client.subscribe(MQTT_TOPIC)
        print(f"[{ts()}] Subscribed to topic: {MQTT_TOPIC}")
        print(f"[{ts()}] Waiting for NFC events...\n")
    else:
        print(f"[{ts()}] Connection failed, rc={rc}")


def on_message(client, userdata, msg):
    global event_count
    try:
        packet = json.loads(msg.payload.decode())
        event_count += 1

        seat  = packet.get("seat", "?")
        uid   = packet.get("uid", "?")
        event = packet.get("event", "?")

        print(f"[{ts()}] Event #{event_count} — Seat {seat} — {event.upper()} — UID {uid}")

        if event == "checkin":
            handle_checkin(seat, uid)
        elif event == "checkout":
            handle_checkout(seat, uid)
        else:
            print(f"  Unknown event type: {event}")

    except json.JSONDecodeError as e:
        print(f"[{ts()}] JSON parse error: {e}")


def on_disconnect(client, userdata, rc, properties=None):
    print(f"\n[{ts()}] Disconnected from broker (rc={rc})")


def main():
    print("NFC Seat Allocator — MQTT Presence version")
    print("=" * 45)
    print(f"Broker : {MQTT_HOST}")
    print(f"Topic  : {MQTT_TOPIC}")
    print(f"Seats  : {len(seats)}")
    print(f"Output : {SEATS_FILE}")
    print("=" * 45 + "\n")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.username_pw_set(MQTT_USER, MQTT_PASS)
    client.tls_set()  # HiveMQ requires TLS
    client.on_connect    = on_connect
    client.on_message    = on_message
    client.on_disconnect = on_disconnect

    print(f"[{ts()}] Connecting to {MQTT_HOST}:{MQTT_PORT}...")
    client.connect(MQTT_HOST, MQTT_PORT, keepalive=60)

    try:
        client.loop_forever()
    except KeyboardInterrupt:
        print(f"\n[{ts()}] Stopped. Total events: {event_count}")
        print("Final seat allocation:")
        print_seat_map()
        client.disconnect()


if __name__ == "__main__":
    main()
