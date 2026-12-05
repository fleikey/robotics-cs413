"""Record the TRIK camera stream on the laptop.

Saves every JPEG frame exactly as the robot sends it, and the laptop time at
which each frame arrived. Needs only the Python standard library.

Usage:
    python3 record_stream.py <robot IP> [run name]

Start it first, then start flow_test.js on the robot: it waits for the stream.
It stops by itself when the robot switches the stream off (or press Ctrl+C).

Output, in the folder <run name>/:
    frames/000000.jpg, 000001.jpg, ...
    frames.csv    frame number, arrival time (s, laptop clock), size in bytes
"""

import sys
import time
import urllib.request
from pathlib import Path

PORT = 8080           # mjpg-streamer's port on the robot
WAIT_FOR_STREAM = 60  # s, how long to keep trying to connect


def jpeg_size(jpg):
    """Width and height of a JPEG, read from its header."""
    i = 2
    while i + 9 < len(jpg):
        if jpg[i] != 0xFF:
            i += 1
            continue
        marker = jpg[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):  # start-of-frame markers
            height = jpg[i + 5] * 256 + jpg[i + 6]
            width = jpg[i + 7] * 256 + jpg[i + 8]
            return width, height
        i += 2 + jpg[i + 2] * 256 + jpg[i + 3]
    return None


def connect(url):
    """Try to open the stream until the robot has started it."""
    deadline = time.time() + WAIT_FOR_STREAM
    while True:
        try:
            return urllib.request.urlopen(url, timeout=5)
        except OSError as error:
            if time.time() > deadline:
                sys.exit(f"No stream at {url} after {WAIT_FOR_STREAM} s: {error}")
            print("waiting for the stream...")
            time.sleep(1)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    ip = sys.argv[1]
    name = sys.argv[2] if len(sys.argv) > 2 else time.strftime("run_%Y-%m-%d_%H%M%S")
    url = f"http://{ip}:{PORT}/?action=stream"

    out = Path(name)
    (out / "frames").mkdir(parents=True)

    stream = connect(url)
    print(f"connected to {url}, saving to {out}/")

    times = []
    size = None
    buffer = b""
    with open(out / "frames.csv", "w") as csv:
        csv.write("frame,t_laptop_s,bytes\n")
        try:
            while True:
                chunk = stream.read1(65536)  # returns as soon as any data is there
                if not chunk:
                    break
                t = time.time()
                buffer += chunk
                # A JPEG starts with FF D8 and ends with FF D9.
                while True:
                    start = buffer.find(b"\xff\xd8")
                    end = buffer.find(b"\xff\xd9", start + 2) if start >= 0 else -1
                    if end < 0:
                        break
                    jpg = buffer[start:end + 2]
                    buffer = buffer[end + 2:]
                    (out / "frames" / f"{len(times):06d}.jpg").write_bytes(jpg)
                    csv.write(f"{len(times)},{t:.4f},{len(jpg)}\n")
                    if size is None:
                        size = jpeg_size(jpg)
                    times.append(t)
        except KeyboardInterrupt:
            print("stopped by Ctrl+C")
        except OSError as error:
            print(f"stream ended: {error}")

    # Summary: the numbers for the frame-rate check.
    n = len(times)
    print(f"{n} frames, image size {size}")
    if n > 1:
        gaps = sorted(times[i + 1] - times[i] for i in range(n - 1))
        duration = times[-1] - times[0]
        print(f"duration {duration:.1f} s, mean rate {(n - 1) / duration:.1f} fps")
        print(f"gap between frames: median {1000 * gaps[len(gaps) // 2]:.0f} ms, "
              f"longest {1000 * gaps[-1]:.0f} ms")


if __name__ == "__main__":
    main()
