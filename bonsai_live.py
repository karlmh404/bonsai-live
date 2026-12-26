#!/usr/bin/env python3
import math, random, select, signal, sys, termios, time, tty, shutil

THEMES = {
    "sakura": {
        "trunk": (96, 62, 48),
        "branch": (126, 84, 64),
        "leaves": [(255, 178, 196), (255, 145, 172), (236, 110, 146), (255, 212, 224)],
        "petal": (255, 196, 214),
        "sky": "dusk",
    },
    "maple": {
        "trunk": (84, 56, 44),
        "branch": (116, 74, 54),
        "leaves": [(218, 72, 42), (242, 122, 36), (178, 42, 34), (248, 182, 68)],
        "petal": (238, 108, 42),
        "sky": "dawn",
    },
    "pine": {
        "trunk": (82, 58, 44),
        "branch": (108, 78, 58),
        "leaves": [(34, 112, 64), (56, 148, 86), (24, 84, 48), (88, 178, 112)],
        "petal": (195, 232, 255),
        "sky": "night",
    },
}

SKIES = {
    "day": {
        "top": (32, 86, 158), "mid": (86, 156, 216), "bot": (192, 226, 242),
        "mtn_far": (98, 134, 168), "mtn_near": (52, 86, 116), "ground": (42, 88, 54),
        "orb_col": (255, 234, 145), "orb_char": "☀", "stars": 0.0, "cloud": (246, 251, 255),
    },
    "dusk": {
        "top": (22, 18, 56), "mid": (128, 58, 104), "bot": (242, 132, 86),
        "mtn_far": (78, 54, 92), "mtn_near": (38, 28, 54), "ground": (28, 48, 44),
        "orb_col": (255, 178, 108), "orb_char": "◉", "stars": 0.35, "cloud": (242, 168, 154),
    },
    "night": {
        "top": (6, 10, 24), "mid": (14, 24, 50), "bot": (26, 42, 76),
        "mtn_far": (24, 36, 62), "mtn_near": (14, 22, 38), "ground": (18, 38, 34),
        "orb_col": (238, 244, 255), "orb_char": "☾", "stars": 1.0, "cloud": (54, 74, 112),
    },
    "dawn": {
        "top": (30, 38, 82), "mid": (144, 98, 128), "bot": (248, 194, 144),
        "mtn_far": (92, 78, 112), "mtn_near": (48, 46, 72), "ground": (36, 62, 48),
        "orb_col": (255, 218, 154), "orb_char": "◐", "stars": 0.2, "cloud": (252, 220, 206),
    },
}

THEME_ORDER = list(THEMES.keys())
SKY_ORDER = list(SKIES.keys())

def lerp(a, b, t):
    return int(a + (b - a) * t)

def lerp_rgb(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return (lerp(c1[0], c2[0], t), lerp(c1[1], c2[1], t), lerp(c1[2], c2[2], t))

def fg_bg(fg, bg):
    return f"\033[38;2;{fg[0]};{fg[1]};{fg[2]};48;2;{bg[0]};{bg[1]};{bg[2]}m"

RESET = "\033[0m"
HIDE_CURSOR = "\033[?25l"
SHOW_CURSOR = "\033[?25h"
ALT_SCREEN_ON = "\033[?1049h"
ALT_SCREEN_OFF = "\033[?1049l"
CLEAR_HOME = "\033[H"

class BonsaiScene:
    def __init__(self, width, height, theme_name="sakura", sky_mode="auto"):
        self.w, self.h = max(40, width), max(16, height)
        self.theme_name = theme_name if theme_name in THEMES else "sakura"
        self.sky_mode = sky_mode
        self.theme = THEMES[self.theme_name]
        self.segments, self.leaves, self.petals, self.fireflies = [], [], [], []
        self.base_x = self.w * 0.48
        self.base_y = self.h - 6
        self.gust = 0.0
        self.stars = [
            (random.randint(0, self.w - 1), random.randint(0, max(2, int(self.h * 0.48))), random.uniform(0, 6.28), random.choice(["·", "✦", "✧", "."]))
            for _ in range(max(24, (self.w * self.h) // 65))
        ]
        self.clouds = [
            [random.uniform(0, self.w + 24), random.uniform(1, max(3, self.h * 0.26)), random.uniform(10, 22), random.uniform(0.14, 0.36), layer]
            for layer in (0, 1)
            for _ in range(3)
        ]
        self.ridge_far = [
            int(self.h * 0.58 + math.sin(x * 0.032 + 0.7) * 5.0 + math.cos(x * 0.085) * 2.4)
            for x in range(self.w)
        ]
        self.ridge_near = [
            int(self.h * 0.69 + math.sin(x * 0.055 + 2.1) * 3.4 + math.cos(x * 0.14) * 1.6)
            for x in range(self.w)
        ]
        self.ground_moss = [random.choice([" ", " ", "▁", "‗", "草" if False else "·"]) for _ in range(self.w)]
        self._generate_tree()

    def set_theme(self, name):
        self.theme_name = name
        self.theme = THEMES[name]
        self._generate_tree()

    def current_sky(self, t):
        if self.sky_mode in SKIES:
            return SKIES[self.sky_mode], self.sky_mode
        if self.sky_mode == "auto":
            cycle = (t / 40.0) % len(SKY_ORDER)
            i = int(cycle)
            frac = cycle - i
            a, b = SKIES[SKY_ORDER[i]], SKIES[SKY_ORDER[(i + 1) % len(SKY_ORDER)]]
            return {
                k: (a[k] if frac < 0.5 else b[k]) if k == "orb_char"
                else (a[k] * (1 - frac) + b[k] * frac) if k == "stars"
                else lerp_rgb(a[k], b[k], frac)
                for k in a
            }, f"auto:{SKY_ORDER[i]}"
        return SKIES[self.theme["sky"]], self.theme["sky"]

    def _generate_tree(self):
        self.segments.clear()
        self.leaves.clear()
        max_depth = 6
        trunk_len = max(7, int(self.h * 0.30))

        def grow(x, y, angle, length, depth):
            if depth > max_depth or length < 1.2:
                return
            steps = max(3, int(length * 2.2))
            cx, cy = x, y
            for s in range(steps):
                t = s / steps
                wobble = math.sin(t * math.pi + depth * 0.7) * 0.16
                nx = cx + math.sin(angle + wobble) * 0.52
                ny = cy - math.cos(angle + wobble) * 0.34
                thick = max(0, 2 - depth // 2)
                char = "█" if depth == 0 else ("▓" if depth <= 2 else ("▒" if depth <= 4 else "•"))
                color = self.theme["trunk"] if depth <= 2 else self.theme["branch"]
                self.segments.append((nx, ny, depth, max_depth, char, color, thick))
                cx, cy = nx, ny

            if depth >= 3:
                count = random.randint(9, 15) if depth >= 4 else random.randint(4, 7)
                for _ in range(count):
                    ang = random.uniform(0, math.tau)
                    rad_x = random.uniform(0.6, 5.2)
                    rad_y = random.uniform(0.3, 2.3)
                    ox = cx + math.cos(ang) * rad_x
                    oy = cy + math.sin(ang) * rad_y
                    ch = random.choice(["✿", "❀", "✦", "●", "◍", "•", "*"])
                    col = random.choice(self.theme["leaves"])
                    self.leaves.append((ox, oy, ch, col, random.uniform(0, math.tau), 0.35 + depth * 0.15))

            if depth < max_depth:
                spread = random.uniform(0.34, 0.62)
                grow(cx, cy, angle - spread, length * random.uniform(0.68, 0.82), depth + 1)
                grow(cx, cy, angle + spread, length * random.uniform(0.68, 0.82), depth + 1)
                if random.random() < 0.45:
                    grow(cx, cy, angle + random.uniform(-0.22, 0.22), length * 0.74, depth + 1)

        grow(self.base_x, self.base_y, random.uniform(-0.14, 0.14), trunk_len, 0)

    def _spawn_petal(self):
        if not self.leaves:
            return
        lx, ly, *_ = random.choice(self.leaves)
        self.petals.append([
            lx, ly,
            random.uniform(0.10, 0.38),
            random.uniform(0.07, 0.18),
            "❄" if self.theme_name == "pine" else random.choice(["·", "˚", "✿", "°"]),
            random.uniform(0, math.tau),
            False,
        ])

    def render_frame(self, t, grow_progress):
        sky, sky_label = self.current_sky(t)
        self.gust *= 0.94
        wind = math.sin(t * 1.1) * 0.8 + math.sin(t * 2.3) * 0.25 + self.gust

        bg_grid = [[(0, 0, 0) for _ in range(self.w)] for _ in range(self.h)]
        fg_grid = [[(" ", None) for _ in range(self.w)] for _ in range(self.h)]

        ground_y = min(self.h - 2, int(self.base_y) + 3)
        for y in range(self.h):
            if y >= ground_y:
                depth_t = (y - ground_y) / max(1, self.h - ground_y)
                col = lerp_rgb(sky["ground"], tuple(max(0, c - 18) for c in sky["ground"]), depth_t)
            else:
                ratio = y / max(1, ground_y - 1)
                col = lerp_rgb(sky["top"], sky["mid"], ratio / 0.55) if ratio < 0.55 else lerp_rgb(sky["mid"], sky["bot"], (ratio - 0.55) / 0.45)
            for x in range(self.w):
                bg_grid[y][x] = col

        def put(x, y, ch, col):
            ix, iy = int(round(x)), int(round(y))
            if 0 <= ix < self.w and 0 <= iy < self.h:
                fg_grid[iy][ix] = (ch, col)

        # Stars
        if sky["stars"] > 0.05:
            for sx, sy, phase, sch in self.stars:
                if sy < self.ridge_far[sx] - 1:
                    twinkle = 0.5 + 0.5 * math.sin(t * 3.2 + phase)
                    if twinkle * sky["stars"] > 0.28:
                        put(sx, sy, sch, lerp_rgb(sky["mid"], (255, 252, 238), twinkle * sky["stars"]))

        # Sun / Moon with soft halo
        orb_x, orb_y = int(self.w * 0.84), max(3, int(self.h * 0.17))
        for dy in range(-1, 2):
            for dx in range(-2, 3):
                if dx * dx + dy * dy <= 3:
                    ix, iy = orb_x + dx, orb_y + dy
                    if 0 <= ix < self.w and 0 <= iy < self.h:
                        bg_grid[iy][ix] = lerp_rgb(bg_grid[iy][ix], sky["orb_col"], 0.28)
        put(orb_x, orb_y, sky["orb_char"], sky["orb_col"])

        # Clouds (two parallax layers)
        for cl in self.clouds:
            speed = cl[3] * (0.6 if cl[4] == 0 else 1.25)
            cl[0] = (cl[0] + speed + wind * 0.2) % (self.w + 28)
            cx, cy, cw = int(cl[0]) - 14, int(cl[1]), int(cl[2])
            alpha = 0.42 if cl[4] == 0 else 0.78
            for dx in range(cw):
                edge = 1.0 - abs((dx / max(1, cw - 1)) * 2 - 1)
                if edge > 0.22:
                    ix = cx + dx
                    if 0 <= ix < self.w and 0 <= cy < self.h:
                        put(ix, cy, "▄" if edge > 0.6 else "░", lerp_rgb(bg_grid[cy][ix], sky["cloud"], alpha))

        # Far & near mountain ridges
        for x in range(self.w):
            rf = self.ridge_far[x]
            for y in range(rf, ground_y):
                bg_grid[y][x] = lerp_rgb(sky["mtn_far"], sky["bot"], 0.16 * (1 - (y - rf) / max(1, ground_y - rf)))
            rn = self.ridge_near[x]
            for y in range(rn, ground_y):
                bg_grid[y][x] = lerp_rgb(sky["mtn_near"], sky["ground"], 0.12 * ((y - rn) / max(1, ground_y - rn)))
            if 0 <= rn < self.h:
                put(x, rn, "▔", lerp_rgb(sky["mtn_near"], sky["bot"], 0.2))

        # Stone lantern on the left
        lx = max(4, int(self.w * 0.16))
        ly = ground_y - 1
        lantern_col = (128, 132, 140)
        for dy in range(0, 5):
            put(lx, ly - dy, "█" if dy in (0, 4) else "│", lantern_col)
        put(lx - 1, ly - 4, "▄", lantern_col)
        put(lx + 1, ly - 4, "▄", lantern_col)
        put(lx, ly - 3, "✦", (255, 224, 130) if sky["stars"] > 0.25 else (195, 200, 208))

        # Ground moss
        for x in range(self.w):
            if ground_y < self.h:
                put(x, ground_y, self.ground_moss[x], (108, 166, 106))

        # Ceramic bonsai pot (solid soil, no gaps)
        pot_y = int(self.base_y)
        pot_w = min(32, max(20, int(self.w * 0.30)))
        px = int(self.base_x - pot_w // 2)
        pot_col, rim_col, soil_col = (138, 86, 62), (178, 118, 88), (64, 44, 34)
        for i in range(pot_w):
            put(px + i, pot_y, "▄", soil_col if 2 <= i <= pot_w - 3 else rim_col)
            put(px + i, pot_y + 1, "▀", rim_col)
        for i in range(2, pot_w - 2):
            put(px + i, pot_y + 2, "█", pot_col)
        for i in range(4, pot_w - 4):
            put(px + i, pot_y + 3, "▀", pot_col)

        # Tree trunk & branches
        for x, y, depth, max_d, ch, col, thick in self.segments[:int(len(self.segments) * grow_progress)]:
            sway = (depth / max_d) ** 2 * wind * 0.65
            put(x + sway, y, ch, col)
            if thick >= 1 and depth <= 1:
                put(x + sway + 0.7, y, "▓", col)

        # Canopy leaves
        if grow_progress > 0.35:
            leaf_ratio = min(1.0, (grow_progress - 0.35) / 0.65)
            for lx_p, ly_p, ch, col, phase, amp in self.leaves[:int(len(self.leaves) * leaf_ratio)]:
                put(lx_p + wind * amp + math.sin(t * 2.2 + phase) * 0.25, ly_p + math.cos(t * 1.6 + phase) * 0.08, ch, col)

        # Falling petals / snow (settle briefly on ground)
        spawn_prob = 0.5 if abs(self.gust) > 0.8 else 0.26
        if grow_progress >= 1.0 and random.random() < spawn_prob and len(self.petals) < 55:
            self._spawn_petal()

        alive = []
        for p in self.petals:
            if not p[6]:
                p[0] += p[2] + wind * 0.28 + math.sin(t * 2 + p[5]) * 0.14
                p[1] += p[3]
                if p[1] >= ground_y:
                    p[1] = ground_y
                    p[6] = t + random.uniform(1.5, 4.0)
            if 0 <= p[0] < self.w and 0 <= p[1] < self.h:
                put(p[0], p[1], p[4], self.theme["petal"])
                if not p[6] or t < p[6]:
                    alive.append(p)
        self.petals = alive

        # Fireflies
        if sky["stars"] > 0.25 and grow_progress >= 0.8:
            if len(self.fireflies) < 12 and random.random() < 0.12:
                self.fireflies.append([random.uniform(2, self.w - 3), random.uniform(max(2, ground_y - 14), ground_y - 1), random.uniform(0, math.tau)])
            alive_ff = []
            for ff in self.fireflies:
                ff[0] += math.sin(t * 1.7 + ff[2]) * 0.35
                ff[1] += math.cos(t * 1.3 + ff[2]) * 0.18
                if 0 <= ff[0] < self.w and 0 <= ff[1] < self.h:
                    glow = 0.5 + 0.5 * math.sin(t * 5.0 + ff[2])
                    put(ff[0], ff[1], "✦" if glow > 0.7 else "·", lerp_rgb((110, 140, 60), (235, 255, 130), glow))
                    alive_ff.append(ff)
            self.fireflies = alive_ff

        hud = f" bonsai-live v0.3.0 | theme:{self.theme_name} | sky:{sky_label} | [t]heme [s]ky [g]ust [r]egrow [q]uit "[:self.w]

        lines = []
        for y in range(self.h):
            out, last_style = [], None
            for x in range(self.w):
                bg = bg_grid[y][x]
                ch, fg = fg_grid[y][x]
                style = (fg if fg else bg, bg)
                if style != last_style:
                    out.append(fg_bg(fg if fg else bg, bg))
                    last_style = style
                out.append(ch)
            out.append(RESET)
            lines.append("".join(out))

        hud_line = f"\033[{self.h + 1};1H\033[48;2;18;20;28;38;2;215;222;232m{hud.ljust(self.w)}{RESET}"
        return CLEAR_HOME + "\n".join(lines) + hud_line

def read_key():
    if select.select([sys.stdin], [], [], 0)[0]:
        return sys.stdin.read(1)
    return None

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
            print("Usage: bonsai-live [sakura|maple|pine] [--sky auto|day|dusk|night|dawn]")
            sys.exit(1)

    running = True
    def stop(*_):
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    size = shutil.get_terminal_size((80, 24))
    scene = BonsaiScene(size.columns, max(16, size.lines - 1), theme, sky)

    fd = sys.stdin.fileno()
    old_term = termios.tcgetattr(fd) if sys.stdin.isatty() else None
    if old_term:
        tty.setcbreak(fd)

    sys.stdout.write(ALT_SCREEN_ON + HIDE_CURSOR)
    sys.stdout.flush()
    start, grow_duration = time.time(), 3.2

    try:
        while running:
            key = read_key() if old_term else None
            if key == "q":
                break
            elif key == "t":
                scene.set_theme(THEME_ORDER[(THEME_ORDER.index(scene.theme_name) + 1) % len(THEME_ORDER)])
                start = time.time()
            elif key == "s":
                idx = SKY_ORDER.index(scene.sky_mode) if scene.sky_mode in SKY_ORDER else -1
                scene.sky_mode = "auto" if idx == len(SKY_ORDER) - 1 else SKY_ORDER[idx + 1]
            elif key == "g":
                scene.gust = 2.8 if scene.gust >= 0 else -2.8
            elif key == "r":
                scene._generate_tree()
                scene.petals.clear()
                start = time.time()

            now = time.time()
            t = now - start
            progress = min(1.0, t / grow_duration)

            new_size = shutil.get_terminal_size((80, 24))
            if new_size.columns != scene.w or max(16, new_size.lines - 1) != scene.h:
                scene = BonsaiScene(new_size.columns, max(16, new_size.lines - 1), scene.theme_name, scene.sky_mode)
                start = now
                t = progress = 0.0

            sys.stdout.write(scene.render_frame(t, progress))
            sys.stdout.flush()
            time.sleep(0.05)
    finally:
        if old_term:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_term)
        sys.stdout.write(SHOW_CURSOR + RESET + ALT_SCREEN_OFF)
        sys.stdout.flush()

if __name__ == "__main__":
    main()
