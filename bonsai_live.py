#!/usr/bin/env python3
import math, random, select, signal, sys, termios, time, tty, shutil

THEMES = {
    "sakura": {
        "bark": (118, 82, 64),
        "bark_hi": (156, 114, 90),
        "canopy": [(244, 156, 182), (252, 186, 204), (222, 118, 154), (255, 216, 228)],
        "petal": (255, 204, 220),
        "sky": "dusk",
    },
    "maple": {
        "bark": (96, 66, 52),
        "bark_hi": (138, 96, 72),
        "canopy": [(214, 72, 42), (238, 124, 38), (168, 44, 34), (246, 178, 66)],
        "petal": (242, 124, 54),
        "sky": "dawn",
    },
    "pine": {
        "bark": (92, 68, 54),
        "bark_hi": (128, 98, 76),
        "canopy": [(32, 108, 64), (54, 146, 88), (22, 78, 48), (86, 178, 116)],
        "petal": (208, 236, 255),
        "sky": "night",
    },
}

SKIES = {
    "dusk": {
        "top": (18, 16, 44), "mid": (92, 46, 92), "low": (218, 114, 86), "horizon": (246, 176, 128),
        "far": (56, 42, 76), "near": (28, 22, 44), "water": (22, 24, 42),
        "orb": (255, 198, 136), "mist": (228, 144, 124), "stars": 0.45,
    },
    "night": {
        "top": (6, 10, 22), "mid": (13, 23, 46), "low": (24, 42, 74), "horizon": (52, 78, 114),
        "far": (20, 32, 56), "near": (11, 18, 34), "water": (9, 16, 30),
        "orb": (236, 242, 255), "mist": (64, 92, 128), "stars": 1.0,
    },
    "dawn": {
        "top": (24, 32, 68), "mid": (112, 82, 118), "low": (228, 156, 128), "horizon": (250, 214, 172),
        "far": (74, 66, 98), "near": (38, 38, 62), "water": (28, 36, 54),
        "orb": (255, 224, 166), "mist": (238, 188, 164), "stars": 0.25,
    },
    "day": {
        "top": (28, 78, 148), "mid": (78, 146, 208), "low": (156, 204, 232), "horizon": (218, 236, 244),
        "far": (84, 122, 158), "near": (46, 78, 108), "water": (34, 68, 96),
        "orb": (255, 238, 168), "mist": (204, 228, 240), "stars": 0.0,
    },
}

BRAILLE_MAP = [
    (0, 0, 0x01), (0, 1, 0x02), (0, 2, 0x04), (0, 3, 0x40),
    (1, 0, 0x08), (1, 1, 0x10), (1, 2, 0x20), (1, 3, 0x80),
]

THEME_NAMES = list(THEMES.keys())
SKY_NAMES = list(SKIES.keys())

def mix(a, b, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

def sgr(fg, bg):
    return f"\033[38;2;{fg[0]};{fg[1]};{fg[2]};48;2;{bg[0]};{bg[1]};{bg[2]}m"

RESET = "\033[0m"
HIDE = "\033[?25l"
SHOW = "\033[?25h"
ALT_ON = "\033[?1049h"
ALT_OFF = "\033[?1049l"
HOME = "\033[H"

class Scene:
    def __init__(self, w, h, theme="sakura", sky="auto"):
        self.w = max(48, w)
        self.h = max(18, h)
        self.theme_name = theme if theme in THEMES else "sakura"
        self.sky_mode = sky
        self.gust = 0.0
        self.seed = random.randint(0, 9999)
        self.stars = [
            (random.random(), random.random() * 0.48, random.uniform(0, math.tau), random.choice(["·", "✦", "˙"]))
            for _ in range(max(30, (self.w * self.h) // 55))
        ]
        self.petals = []
        self.clouds = [
            [random.uniform(-0.2, 1.2), random.uniform(0.10, 0.30), random.uniform(0.10, 0.22), random.uniform(0.004, 0.011)]
            for _ in range(5)
        ]
        self._build_terrain()
        self._build_tree()

    def _build_terrain(self):
        self.far = [
            0.56 + 0.065 * math.sin(i * 0.035 + self.seed) + 0.03 * math.cos(i * 0.09 + 1.2)
            for i in range(self.w)
        ]
        self.near = [
            0.66 + 0.042 * math.sin(i * 0.06 + 2.4) + 0.02 * math.cos(i * 0.15)
            for i in range(self.w)
        ]
        self.horizon_y = int(self.h * 0.74)

    def _build_tree(self):
        self.branches = []  # (pts, width, depth)
        self.clouds_foliage = []  # (x, y, rx, ry, phase, col)
        theme = THEMES[self.theme_name]
        bx = self.w * 0.52
        by = self.horizon_y - 3

        def curve(p0, p1, p2, steps=28):
            return [
                (
                    (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t ** 2 * p2[0],
                    (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t ** 2 * p2[1],
                )
                for t in (k / steps for k in range(steps + 1))
            ]

        # Sweeping S-curve trunk + root flare
        trunk_pts = curve((bx, by), (bx - self.w * 0.06, by - self.h * 0.18), (bx + self.w * 0.02, by - self.h * 0.34), 36)
        self.branches.append((trunk_pts, 3.2, 0))
        self.branches.append((curve((bx, by), (bx - 5.0, by + 1.2), (bx - 8.5, by + 1.8), 10), 1.4, 1))
        self.branches.append((curve((bx, by), (bx + 5.2, by + 1.2), (bx + 8.8, by + 1.8), 10), 1.4, 1))

        # Primary limbs & foliage pads (layered bonsai cushions)
        limbs = [
            (trunk_pts[18], (bx - self.w * 0.22, by - self.h * 0.34), (bx - self.w * 0.29, by - self.h * 0.42), 2.0, 1),
            (trunk_pts[25], (bx + self.w * 0.18, by - self.h * 0.38), (bx + self.w * 0.27, by - self.h * 0.45), 1.8, 1),
            (trunk_pts[-1], (bx - self.w * 0.05, by - self.h * 0.50), (bx - self.w * 0.11, by - self.h * 0.56), 1.5, 2),
            (trunk_pts[-1], (bx + self.w * 0.09, by - self.h * 0.48), (bx + self.w * 0.13, by - self.h * 0.53), 1.3, 2),
        ]
        for p0, p1, p2, w, d in limbs:
            pts = curve(p0, p1, p2, 22)
            self.branches.append((pts, w, d))
            tip_x, tip_y = pts[-1]
            for layer in range(3):
                col = theme["canopy"][(layer + random.randint(0, 1)) % len(theme["canopy"])]
                self.clouds_foliage.append((
                    tip_x + random.uniform(-2.5, 2.5),
                    tip_y - layer * 1.15,
                    random.uniform(7.5, 12.5) * (self.w / 120.0),
                    random.uniform(1.8, 2.9),
                    random.uniform(0, math.tau),
                    col,
                ))

        # Crown cushion
        top_x, top_y = trunk_pts[-1]
        for i in range(4):
            self.clouds_foliage.append((
                top_x + (i - 1.5) * 4.5,
                top_y - 2.6 - (i % 2) * 1.1,
                random.uniform(8.0, 11.5) * (self.w / 120.0),
                2.2,
                random.uniform(0, math.tau),
                theme["canopy"][i % len(theme["canopy"])],
            ))

    def current_sky(self, t):
        if self.sky_mode in SKIES:
            return SKIES[self.sky_mode], self.sky_mode
        idx = int((t / 36.0) % len(SKY_NAMES))
        nxt = (idx + 1) % len(SKY_NAMES)
        frac = (t / 36.0) - idx
        a, b = SKIES[SKY_NAMES[idx]], SKIES[SKY_NAMES[nxt]]
        out = {k: mix(a[k], b[k], frac) if isinstance(a[k], tuple) else a[k] * (1 - frac) + b[k] * frac for k in a}
        return out, f"auto:{SKY_NAMES[idx]}"

    def render(self, t, grow):
        sky, sky_label = self.current_sky(t)
        theme = THEMES[self.theme_name]
        self.gust *= 0.94
        wind = math.sin(t * 0.9) * 0.8 + math.sin(t * 2.1) * 0.25 + self.gust

        bg = [[sky["top"] for _ in range(self.w)] for _ in range(self.h)]
        fg_ch = [[" " for _ in range(self.w)] for _ in range(self.h)]
        fg_col = [[None for _ in range(self.w)] for _ in range(self.h)]
        braille = [[0 for _ in range(self.w)] for _ in range(self.h)]
        braille_col = [[None for _ in range(self.w)] for _ in range(self.h)]

        hy = self.horizon_y
        for y in range(self.h):
            if y < hy:
                p = y / max(1, hy - 1)
                col = mix(sky["top"], sky["mid"], p * 1.6) if p < 0.62 else mix(sky["mid"], sky["low"], (p - 0.62) / 0.26) if p < 0.88 else mix(sky["low"], sky["horizon"], (p - 0.88) / 0.12)
            else:
                p = (y - hy) / max(1, self.h - hy - 1)
                col = mix(sky["horizon"], sky["water"], min(1.0, p * 2.2))
            for x in range(self.w):
                bg[y][x] = col

        # Stars
        if sky["stars"] > 0.05:
            for sx_f, sy_f, ph, ch in self.stars:
                x, y = int(sx_f * self.w), int(sy_f * self.h)
                if 0 <= x < self.w and 0 <= y < hy and y < int(self.far[x] * self.h):
                    tw = (0.5 + 0.5 * math.sin(t * 2.8 + ph)) * sky["stars"]
                    if tw > 0.25:
                        fg_ch[y][x], fg_col[y][x] = ch, mix(bg[y][x], (248, 250, 255), tw)

        # Sun / Moon
        ox, oy = int(self.w * 0.82), max(3, int(self.h * 0.18))
        for dy in range(-4, 5):
            for dx in range(-8, 9):
                d2 = (dx / 8.0) ** 2 + (dy / 4.0) ** 2
                x, y = ox + dx, oy + dy
                if 0 <= x < self.w and 0 <= y < hy:
                    if d2 <= 0.35:
                        bg[y][x] = sky["orb"]
                    elif d2 <= 1.35:
                        bg[y][x] = mix(bg[y][x], sky["orb"], (1.35 - d2) * 0.32)

        # Soft drifting mist bands
        for cl in self.clouds:
            cl[0] = (cl[0] + cl[3] + wind * 0.002) % 1.35 - 0.18
            cx, cy, cw = cl[0] * self.w, cl[1] * self.h, cl[2] * self.w
            for x in range(max(0, int(cx - cw)), min(self.w, int(cx + cw))):
                y = int(cy)
                if 0 <= y < hy:
                    k = max(0.0, 1.0 - abs(x - cx) / max(1.0, cw))
                    bg[y][x] = mix(bg[y][x], sky["mist"], k * 0.26)

        # Layered mountains + mist band
        for x in range(self.w):
            fy = int(self.far[x] * self.h)
            ny = int(self.near[x] * self.h)
            for y in range(fy, hy):
                bg[y][x] = mix(sky["far"], sky["mist"], max(0.0, 0.35 - (y - fy) * 0.03))
            for y in range(ny, hy):
                bg[y][x] = sky["near"]

        # Subtle torii gate silhouette on left bank
        tx = max(6, int(self.w * 0.15))
        ty = hy - 1
        torii = (28, 20, 32)
        for dy in range(0, 8):
            if 0 <= ty - dy < self.h:
                bg[ty - dy][tx - 3] = torii
                bg[ty - dy][tx + 3] = torii
        for dx in range(-6, 7):
            if 0 <= ty - 7 < self.h:
                bg[ty - 7][tx + dx] = torii
            if 0 <= ty - 5 < self.h:
                bg[ty - 5][tx + dx] = torii

        # Water reflection ripples below horizon
        for y in range(hy + 1, self.h):
            ripple = math.sin(y * 0.9 + t * 2.2) * 3
            for x in range(self.w):
                sx = int((x + ripple) % self.w)
                src_y = max(0, hy - (y - hy))
                bg[y][x] = mix(bg[y][x], bg[src_y][sx], 0.22)

        # Ceramic bonsai pot (clean bevel + soil)
        pot_w = min(34, max(22, int(self.w * 0.24)))
        px = int(self.w * 0.52 - pot_w // 2)
        py = hy - 3
        for dx in range(pot_w):
            bg[py][px + dx] = (62, 42, 34) if 2 <= dx < pot_w - 2 else (152, 98, 72)
            bg[py + 1][px + dx] = (128, 78, 56)
            if 2 <= dx < pot_w - 2:
                bg[py + 2][px + dx] = (104, 62, 46)

        # Braille sub-pixel branches
        def plot_dot(fx, fy, col):
            gx, gy = int(fx * 2), int(fy * 4)
            cx, cy = gx // 2, gy // 4
            if 0 <= cx < self.w and 0 <= cy < self.h:
                mask = BRAILLE_MAP[gy % 4 * 2 + gx % 2] if False else None
                bx_i, by_i = gx % 2, gy % 4
                for dx_m, dy_m, bit in BRAILLE_MAP:
                    if dx_m == bx_i and dy_m == by_i:
                        braille[cy][cx] |= bit
                        braille_col[cy][cx] = col

        for pts, width, depth in self.branches:
            n = int(len(pts) * min(1.0, grow * 1.25))
            for i in range(n):
                x, y = pts[i]
                frac = i / max(1, len(pts) - 1)
                sway = (frac ** 1.6) * wind * 1.8
                r = max(0.35, width * (1.0 - frac * 0.65))
                steps = max(3, int(r * 6))
                for s in range(steps):
                    ang = (s / steps) * math.tau
                    rad = (s / steps) * r
                    col = theme["bark_hi"] if math.cos(ang) > 0.35 else theme["bark"]
                    plot_dot(x + sway + math.cos(ang) * rad, y + math.sin(ang) * rad * 0.7, col)

        # Canopy pads (dithered organic cushions)
        if grow > 0.35:
            ratio = min(1.0, (grow - 0.35) / 0.65)
            for cx, cy, rx, ry, ph, col in self.clouds_foliage[:max(1, int(len(self.clouds_foliage) * ratio))]:
                sway_x = wind * 1.8 + math.sin(t * 1.9 + ph) * 0.7
                sway_y = math.cos(t * 1.4 + ph) * 0.25
                x0, x1 = max(0, int(cx + sway_x - rx)), min(self.w, int(cx + sway_x + rx + 1))
                y0, y1 = max(0, int(cy + sway_y - ry)), min(hy, int(cy + sway_y + ry + 1))
                for y in range(y0, y1):
                    for x in range(x0, x1):
                        d = ((x - (cx + sway_x)) / rx) ** 2 + ((y - (cy + sway_y)) / ry) ** 2
                        if d <= 1.0:
                            shade = 0.72 + 0.32 * (1.0 - (y - y0) / max(1, y1 - y0))
                            c = tuple(min(255, int(v * shade)) for v in col)
                            if d < 0.55:
                                bg[y][x] = c
                            else:
                                fg_ch[y][x], fg_col[y][x] = "▄" if (x + y) % 2 == 0 else "▀", c

        # Falling petals
        if grow >= 0.85 and self.clouds_foliage and random.random() < (0.55 if abs(self.gust) > 0.8 else 0.24) and len(self.petals) < 60:
            pad = random.choice(self.clouds_foliage)
            self.petals.append([pad[0] + random.uniform(-4, 4), pad[1], random.uniform(0.08, 0.32), random.uniform(0.09, 0.22), random.uniform(0, math.tau)])

        alive = []
        for p in self.petals:
            p[0] += p[2] + wind * 0.35 + math.sin(t * 2.2 + p[4]) * 0.18
            p[1] += p[3]
            ix, iy = int(p[0]), int(p[1])
            if 0 <= ix < self.w and 0 <= iy < hy:
                fg_ch[iy][ix], fg_col[iy][ix] = "✿" if self.theme_name == "sakura" else "·", theme["petal"]
                alive.append(p)
        self.petals = alive

        # Composite frame
        out_lines = []
        for y in range(self.h):
            row, prev = [], None
            for x in range(self.w):
                b = bg[y][x]
                if braille[y][x]:
                    ch, fg = chr(0x2800 + braille[y][x]), braille_col[y][x]
                elif fg_col[y][x]:
                    ch, fg = fg_ch[y][x], fg_col[y][x]
                else:
                    ch, fg = " ", b
                style = (fg, b)
                if style != prev:
                    row.append(sgr(fg, b))
                    prev = style
                row.append(ch)
            row.append(RESET)
            out_lines.append("".join(row))

        status = f" bonsai-live v0.4.0  {self.theme_name}  {sky_label}  [t]heme [s]ky [g]ust [r]egrow [q]uit "[:self.w]
        bar = f"\033[{self.h + 1};1H\033[38;2;200;210;224;48;2;14;16;24m{status.ljust(self.w)}{RESET}"
        return HOME + "\n".join(out_lines) + bar

def main():
    theme, sky = "sakura", "auto"
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--sky" and i + 1 < len(args):
            sky, i = args[i + 1], i + 2
        elif args[i] in THEMES:
            theme, i = args[i], i + 1
        else:
            sys.exit(1)

    stop = False
    signal.signal(signal.SIGINT, lambda *_: globals().update(stop=True))
    signal.signal(signal.SIGTERM, lambda *_: globals().update(stop=True))

    sz = shutil.get_terminal_size((100, 32))
    scene = Scene(sz.columns, max(18, sz.lines - 1), theme, sky)

    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd) if sys.stdin.isatty() else None
    if old:
        tty.setcbreak(fd)

    sys.stdout.write(ALT_ON + HIDE)
    sys.stdout.flush()
    t0 = time.time()

    try:
        while not stop:
            if old and select.select([sys.stdin], [], [], 0)[0]:
                k = sys.stdin.read(1)
                if k == "q":
                    break
                if k == "t":
                    scene.theme_name = THEME_NAMES[(THEME_NAMES.index(scene.theme_name) + 1) % len(THEME_NAMES)]
                    scene._build_tree()
                    t0 = time.time()
                elif k == "s":
                    idx = SKY_NAMES.index(scene.sky_mode) if scene.sky_mode in SKY_NAMES else -1
                    scene.sky_mode = "auto" if idx == len(SKY_NAMES) - 1 else SKY_NAMES[idx + 1]
                elif k == "g":
                    scene.gust = 3.2 if scene.gust >= 0 else -3.2
                elif k == "r":
                    scene.seed = random.randint(0, 9999)
                    scene.petals.clear()
                    scene._build_terrain()
                    scene._build_tree()
                    t0 = time.time()

            now = time.time()
            nsz = shutil.get_terminal_size((100, 32))
            if (nsz.columns, max(18, nsz.lines - 1)) != (scene.w, scene.h):
                scene = Scene(nsz.columns, max(18, nsz.lines - 1), scene.theme_name, scene.sky_mode)
                t0 = now
            sys.stdout.write(scene.render(now - t0, min(1.0, (now - t0) / 2.8)))
            sys.stdout.flush()
            time.sleep(0.05)
    finally:
        if old:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
        sys.stdout.write(SHOW + RESET + ALT_OFF)
        sys.stdout.flush()

if __name__ == "__main__":
    main()
