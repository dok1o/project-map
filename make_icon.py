"""Draw the app icon: a bright core with orbits and project stars. Writes web/galaxy.ico and web/galaxy.png."""
import math
import struct
import zlib
from pathlib import Path

TILT, WHITE = math.radians(-24), (240, 246, 248)
# half width, half height, light; then stars: orbit, angle, size, colour
ORBITS = [(.40, .155, .95), (.27, .085, .6)]
STARS = [(0, 200, .052, (95, 214, 200)), (0, 338, .046, (255, 141, 187)), (0, 75, .04, (245, 196, 81)), (1, 20, .026, WHITE)]


def pixel(x, y, n):
    small = n <= 32
    r, qx, qy = .23, abs(x - .5) - .27, abs(y - .5) - .27
    edge = math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - r
    haze = math.exp(-((x - .5) ** 2 + (y - .5) ** 2) * 14)
    c = [8 + 34 * haze, 11 + 46 * haze, 14 + 54 * haze]
    dx, dy = x - .5, y - .5
    u, v = dx * math.cos(TILT) - dy * math.sin(TILT), dx * math.sin(TILT) + dy * math.cos(TILT)

    def over(color, d, light=1.0):  # d is the distance to the shape's edge, negative inside
        k = max(0, min(1, .5 - d * n)) * light
        for i in range(3):
            c[i] += (color[i] - c[i]) * k

    def glow(color, d, size, light):
        k = math.exp(-max(d, 0) / size) * light
        for i in range(3):
            c[i] = min(255, c[i] + color[i] * k)

    for a, b, light in ORBITS[:1] if small else ORBITS:
        f, g = (u / a) ** 2 + (v / b) ** 2 - 1, 2 * math.hypot(u / a ** 2, v / b ** 2) or 1
        over(WHITE, abs(f / g) - (.02 if small else .0085), light * (.45 + .55 * (v > 0)))
    core = math.hypot(dx, dy)
    glow(WHITE, core - .1, .05, .5)
    over(WHITE, core - (.125 if small else .105))
    for o, deg, size, color in STARS[:2] if small else STARS:
        a, b, _ = ORBITS[o]
        d = math.hypot(u - a * math.cos(math.radians(deg)), v - b * math.sin(math.radians(deg)))
        glow(color, d - size, .03, .45)
        over(color, d - size * (1.8 if small else 1))
    return bytes(round(max(0, min(255, i))) for i in c) + bytes([round(255 * max(0, min(1, .5 - edge * n)))])


def png(n):
    raw = b"".join(bytes(1) + b"".join(pixel((x + .5) / n, (y + .5) / n, n) for x in range(n)) for y in range(n))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    head = bytes([137, 80, 78, 71, 13, 10, 26, 10]) + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0))
    return head + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


if __name__ == "__main__":
    web, sizes = Path(__file__).parent / "web", [16, 20, 24, 32, 40, 48, 64, 128, 256]
    images, head, at = [png(n) for n in sizes], struct.pack("<HHH", 0, 1, len(sizes)), 6 + 16 * len(sizes)
    for n, data in zip(sizes, images):
        head += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(data), at)
        at += len(data)
    (web / "galaxy.ico").write_bytes(head + b"".join(images))
    (web / "galaxy.png").write_bytes(images[-1])
