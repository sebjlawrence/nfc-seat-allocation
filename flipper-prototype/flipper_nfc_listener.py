#!/usr/bin/env python3
# run '$ py flipper_nfc_listener.py --address XX:XX:XX:XX:XX:XX' after flipper zero starts showing scanning screen with nfc bt scanner app running.
# (use --list to discover your Flipper's Bluetooth address)

"""
Flipper Zero NFC Scanner — Seat Allocation
===========================================
Connects to the Flipper Zero over Bluetooth Low Energy.
When a card is scanned, prompts for a seat number and allocates it.
Scanning the same card again offers the option to sign out.
Automatically saves seat allocations to seats.txt in the same directory.

Requirements:
    pip install bleak

Usage:
    python flipper_nfc_listener.py --address XX:XX:XX:XX:XX:XX
    python flipper_nfc_listener.py --list
"""

import asyncio
import argparse
import json
import sys
import signal
import os
import queue
import threading
import msvcrt
from datetime import datetime

try:
    from bleak import BleakClient, BleakScanner
    from bleak.backends.characteristic import BleakGATTCharacteristic
except ImportError:
    print("ERROR: bleak is not installed. Run:  pip install bleak")
    sys.exit(1)

# ── Flipper Zero BLE Serial Service UUIDs ─────────────────────────────────
FLIPPER_SERIAL_SERVICE = "8fe5b3d5-2e7f-4a98-2a48-7acc60fe0000"
FLIPPER_SERIAL_TX_CHAR = "19ed82ae-ed21-4c9d-4145-228e61fe0000"  # Flipper → Phone
FLIPPER_SERIAL_RX_CHAR = "19ed82ae-ed21-4c9d-4145-228e62fe0000"  # Phone → Flipper

FLIPPER_NAME_PREFIXES = ("Flipper", "Flipper Zero")

# ── Auto output file — seats.txt next to this script ──────────────────────
SEATS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seats.txt")

# ── Globals ────────────────────────────────────────────────────────────────
rx_buffer  = ""
scan_count = 0
card_queue = queue.Queue()

seats = {
    "A1": None, "A2": None, "A3": None, "A4": None,
    "B1": None, "B2": None, "B3": None, "B4": None,
    "C1": None, "C2": None, "C3": None, "C4": None,
}


def ts() -> str:
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def save_seats():
    with open(SEATS_FILE, "w", encoding="utf-8") as f:
        f.write(f"Seat Allocation — Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write("=" * 40 + "\n\n")
        rows = sorted(set(s[0] for s in seats))
        cols = sorted(set(s[1] for s in seats))
        for row in rows:
            for col in cols:
                key = f"{row}{col}"
                occupant = seats[key] or "empty"
                f.write(f"  {key}: {occupant}\n")
        f.write("\n" + "=" * 40 + "\n")
        occupied = sum(1 for v in seats.values() if v is not None)
        f.write(f"  Occupied: {occupied} / {len(seats)}\n")


def print_seat_map():
    print("\n  Current seat allocation:")
    print("  " + "─" * 30)
    rows = sorted(set(s[0] for s in seats))
    cols = sorted(set(s[1] for s in seats))
    for row in rows:
        for col in cols:
            key = f"{row}{col}"
            occupant = seats[key] or "empty"
            print(f"    {key}: {occupant}")
    print("  " + "─" * 30)
    occupied = sum(1 for v in seats.values() if v is not None)
    print(f"  Occupied: {occupied} / {len(seats)}")
    print(f"  Saved to: {SEATS_FILE}\n")


def flush_stdin():
    """Discard any buffered keystrokes before prompting (Windows only)."""
    while msvcrt.kbhit():
        msvcrt.getwch()


def input_worker():
    while True:
        packet = card_queue.get()
        if packet is None:
            break

        uid = packet.get("uid", "?")

        # ── Check if this card is already seated ──────────────────────────
        already_seated = [s for s, u in seats.items() if u is not None and u.startswith(f"User {uid}")]

        if already_seated:
            seat = already_seated[0]
            print(f"\n  INFO : Card UID {uid} is signed in at seat {seat}")
            flush_stdin()
            sys.stdout.write(f"  Sign out of seat {seat}? (y/n): ")
            sys.stdout.flush()

            try:
                answer = input().strip().lower()
            except EOFError:
                break

            if answer == "y":
                seats[seat] = None
                print(f"  OK   : User {uid} signed out of seat {seat}")
                save_seats()
            else:
                print(f"  OK   : Kept at seat {seat}")

            print_seat_map()
            continue

        # ── New card — allocate a seat ────────────────────────────────────
        flush_stdin()
        sys.stdout.write("  Enter seat to allocate (e.g. A1, B3) or press Enter to skip: ")
        sys.stdout.flush()

        try:
            seat = input().strip().upper()
        except EOFError:
            break

        if not seat:
            print("  Skipped.")
            continue

        if seat not in seats:
            print(f"  ERROR: '{seat}' is not a valid seat. Valid seats: {', '.join(sorted(seats))}")
            continue

        if seats[seat] is not None:
            print(f"  ERROR: Seat {seat} is already occupied by {seats[seat]}")
        else:
            seats[seat] = f"User {uid} (signed in: {datetime.now().strftime('%H:%M:%S')})"
            print(f"  OK   : Seat {seat} allocated to User {uid}")
            save_seats()

        print_seat_map()


def notification_handler(characteristic: BleakGATTCharacteristic, data: bytearray):
    global rx_buffer, scan_count
    chunk = data.decode("utf-8", errors="replace")
    rx_buffer += chunk

    while "\n" in rx_buffer:
        line, rx_buffer = rx_buffer.split("\n", 1)
        line = line.strip()
        if not line:
            continue
        try:
            packet = json.loads(line)
            scan_count += 1
            uid = packet.get("uid", "?")
            print(f"\n[{ts()}] Card scanned! (#{scan_count})")
            print(f"  UID  : {uid}")
            print(f"  Type : {packet.get('type', '?')}")
            card_queue.put(packet)
        except json.JSONDecodeError:
            print(f"[{ts()}] RAW: {line}", file=sys.stderr)


async def find_flipper() -> str | None:
    print(f"[{ts()}] Scanning for Flipper Zero (10s)...")
    devices = await BleakScanner.discover(timeout=10.0)
    for d in devices:
        name = d.name or ""
        if any(name.startswith(p) for p in FLIPPER_NAME_PREFIXES):
            print(f"[{ts()}] Found: {d.name}  ({d.address})")
            return d.address
    return None


async def list_flippers():
    print(f"[{ts()}] Scanning for Flipper Zero devices (10s)...\n")
    devices = await BleakScanner.discover(timeout=10.0)
    found = [d for d in devices if d.name and any(d.name.startswith(p) for p in FLIPPER_NAME_PREFIXES)]
    if not found:
        print("No Flipper Zero devices found.")
    else:
        print(f"{'Name':<25} {'Address':<20} RSSI")
        print("─" * 55)
        for d in found:
            print(f"{d.name:<25} {d.address:<20} {d.rssi} dBm")


async def run(address: str | None):
    if not address:
        address = await find_flipper()
        if not address:
            print(f"[{ts()}] ERROR: No Flipper Zero found nearby.")
            print("        Make sure the NFC BT Scanner app is running on the Flipper.")
            return

    print(f"[{ts()}] Connecting to {address}...")

    try:
        async with BleakClient(address, timeout=15.0) as client:
            print(f"[{ts()}] Connected!")
            print(f"[{ts()}] Subscribing to NFC scan notifications...")

            await asyncio.sleep(2.0)

            await client.start_notify(FLIPPER_SERIAL_TX_CHAR, notification_handler)

            print(f"[{ts()}] Ready. Tap a card to the Flipper to allocate a seat.")
            print(f"[{ts()}] Tap the same card again to sign out.")
            print(f"[{ts()}] Allocations saved automatically to: {SEATS_FILE}")
            print(f"[{ts()}] Press Ctrl+C to stop.\n")

            while client.is_connected:
                await asyncio.sleep(0.5)

            print(f"\n[{ts()}] Disconnected from Flipper.")

    except Exception as e:
        print(f"[{ts()}] ERROR: {e}")
        if "not found" in str(e).lower() or "service" in str(e).lower():
            print("        Make sure the NFC BT Scanner app is running on the Flipper")
            print("        and that the Flipper is showing '[~] Scanning...' before connecting.")

    finally:
        card_queue.put(None)
        print(f"\n[{ts()}] Done. Total scans: {scan_count}")
        print("Final seat allocation:")
        print_seat_map()


def main():
    parser = argparse.ArgumentParser(
        description="Flipper Zero NFC Scanner — Seat Allocation"
    )
    parser.add_argument("--address", "-a", metavar="XX:XX:XX:XX:XX:XX",
                        help="Bluetooth address of your Flipper Zero")
    parser.add_argument("--list", "-l", action="store_true",
                        help="List nearby Flipper Zero devices and exit")
    args = parser.parse_args()

    if args.list:
        asyncio.run(list_flippers())
        return

    worker = threading.Thread(target=input_worker, daemon=True)
    worker.start()

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    def _stop(sig, frame):
        print(f"\n[{ts()}] Stopped. Total scans: {scan_count}")
        save_seats()
        print_seat_map()
        card_queue.put(None)
        loop.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, _stop)

    loop.run_until_complete(run(args.address))
    worker.join(timeout=2)


if __name__ == "__main__":
    main()
