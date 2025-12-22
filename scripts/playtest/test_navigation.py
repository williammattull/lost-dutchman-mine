#!/usr/bin/env python3
"""Playtest script to verify room navigation."""

import socket
import time
import sys


def send_and_receive(sock, command, delay=0.5):
    """Send a command and receive response."""
    if command:
        sock.send((command + "\r\n").encode())
    time.sleep(delay)

    response = b""
    sock.setblocking(False)
    try:
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            response += chunk
    except BlockingIOError:
        pass
    sock.setblocking(True)

    return response.decode("utf-8", errors="ignore")


def extract_room_name(response):
    """Extract room name from response."""
    lines = response.split("\n")
    for line in lines:
        if "[ " in line and " ]" in line:
            # Extract text between [ and ]
            start = line.find("[ ") + 2
            end = line.find(" ]")
            if start > 1 and end > start:
                return line[start:end]
    return None


def main():
    host = sys.argv[1] if len(sys.argv) > 1 else "localhost"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 4000

    print(f"Connecting to {host}:{port}...")

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((host, port))
    sock.settimeout(5)

    # Get welcome message
    response = send_and_receive(sock, "", delay=1)
    print("Connected. Logging in...")

    # Login
    response = send_and_receive(sock, "testplayer")

    # Check if we need to create account or enter password
    if "Password:" in response:
        # Send password (asterisks will be echoed)
        sock.send(b"testpass123\r\n")
        time.sleep(1)
        response = send_and_receive(sock, "", delay=0.5)

    if "new" in response.lower() or "invalid" in response.lower():
        print("Creating new test account...")
        response = send_and_receive(sock, "new")
        response = send_and_receive(sock, "testplayer")
        sock.send(b"testpass123\r\n")
        time.sleep(0.5)
        sock.send(b"testpass123\r\n")
        time.sleep(0.5)
        response = send_and_receive(sock, "TestChar")

    # Wait for game to load
    time.sleep(1)
    response = send_and_receive(sock, "", delay=0.5)

    print("\n" + "="*60)
    print("NAVIGATION TEST")
    print("="*60)

    # Test from Town Square
    print("\n--- Starting at Town Square ---")
    response = send_and_receive(sock, "look")
    room = extract_room_name(response)
    print(f"Current room: {room}")

    # Test each direction
    tests = [
        ("north", "The Dusty Nugget Saloon", "Town Square description says Saloon is north"),
        ("south", "Town Square", None),  # Go back
        ("south", "Desert Road", "Town Square description says road leads south"),
        ("north", "Town Square", None),  # Go back
        ("east", "Henderson's Mercantile", "Town Square description says Mercantile is east"),
        ("west", "Town Square", None),  # Go back
        ("west", "Murphy's Livery Stable", "Town Square description says Livery is west"),
        ("east", "Town Square", None),  # Go back
    ]

    results = []
    for direction, expected, note in tests:
        response = send_and_receive(sock, direction)
        actual = extract_room_name(response)

        status = "✓ PASS" if actual == expected else "✗ FAIL"
        results.append((direction, expected, actual, status))

        print(f"\n{direction.upper()}: {status}")
        print(f"  Expected: {expected}")
        print(f"  Actual:   {actual}")
        if note:
            print(f"  Note: {note}")

    # Summary
    print("\n" + "="*60)
    print("SUMMARY")
    print("="*60)

    passed = sum(1 for r in results if "PASS" in r[3])
    failed = sum(1 for r in results if "FAIL" in r[3])

    print(f"Passed: {passed}")
    print(f"Failed: {failed}")

    if failed > 0:
        print("\nFailed tests:")
        for direction, expected, actual, status in results:
            if "FAIL" in status:
                print(f"  {direction}: expected '{expected}', got '{actual}'")

    # Cleanup
    send_and_receive(sock, "quit")
    sock.close()

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
