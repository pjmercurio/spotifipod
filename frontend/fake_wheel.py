"""Drive the iPod app without touching it: sends the same UDP packets as the
click wheel (button, state, wheel position) to the app on port 9090.

  python3 fake_wheel.py down 3 select wait 2 back up 1 play
Steps: down N / up N (scroll), select, back (menu), play, next, prev, wait S.
"""
import socket
import sys
import time

ADDR = ("127.0.0.1", 9090)
BUTTONS = {"select": 7, "back": 11, "play": 10, "next": 8, "prev": 9}
WHEEL = 29
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)


def send(button, state, position):
    sock.sendto(bytes([button & 0xFF, state & 0xFF, position & 0xFF]), ADDR)
    time.sleep(0.12)


def scroll(steps):
    """Positive = clockwise (down the list)."""
    pos = 20
    send(WHEEL, 1, pos)
    for _ in range(abs(steps)):
        pos += 2 if steps > 0 else -2
        send(WHEEL, 1, pos)
    send(WHEEL, 0, pos)


def press(name):
    send(BUTTONS[name], 1, 0xFF)
    send(BUTTONS[name], 0, 0xFF)


def run(args):
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("down", "up"):
            n = int(args[i + 1])
            scroll(n if a == "down" else -n)
            i += 2
        elif a == "wait":
            time.sleep(float(args[i + 1]))
            i += 2
        else:
            press(a)
            time.sleep(0.4)
            i += 1


if __name__ == "__main__":
    run(sys.argv[1:])
