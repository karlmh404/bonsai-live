#!/usr/bin/env python3
import math, random, select, signal, sys, termios, time, tty, shutil

THEMES = {
    "sakura": {
        "trunk": (110, 75, 58),
        "branch": (135, 95, 72),
        "leaves": [(255, 183, 197), (255, 154, 178), (242, 121, 153), (255, 214, 224)],
        "petal": (255, 200, 215),
        "sky": "dusk",
    },
    "maple": {
        "trunk": (92, 64, 51),
        "branch": (120, 82, 62),
        "leaves": [(217, 79, 48), (240, 124, 41), (186, 45, 38), (247, 178, 72)],
        "petal": (235, 105, 45),
        "sky": "dawn",
    },
    "pine": {
        "trunk": (98, 72, 54),
        "branch": (122, 92, 68),
        "leaves": [(46, 125, 75), (67, 160, 95), (34, 97, 58), (94, 186, 118)],
        "petal": (180, 225, 255),
        "sky": "night",
    },
}

SKIES = {
    "day": {
        "top": (38, 96, 168),
        "mid": (92, 162, 218),
        "bot": (186, 222, 240),
        "mtn": (58, 94, 126),
        "ground": (46, 92, 58),
        "orb_col": (255, 232, 140),
        "orb_char": "☀",
        "stars": 0.0,
        "cloud": (245, 250, 255),
    },
    "dusk": {
        "top": (28, 24, 66),
        "mid": (132, 64, 108),
        "bot": (238, 136, 92),
        "mtn": (44, 32, 62),
        "ground": (34, 56, 48),
        "orb_col": (255, 176, 112),
        "orb_char": "◉",
        "stars": 0.35,
        "cloud": (235, 165, 155),
    },
    "night": {
        "top": (8, 12, 28),
        "mid": (16, 26, 54),
        "bot": (28, 44, 78),
        "mtn": (18, 26, 44),
        "ground": (20, 42, 36),
        "orb_col": (238, 242, 255),
        "orb_char": "☾",
        "stars": 1.0,
        "cloud": (58, 76, 112),
    },
    "dawn": {
        "top": (36, 44, 88),
        "mid": (148, 104, 132),
        "bot": (246, 196, 148),
        "mtn": (56, 54, 82),
        "ground": (42, 68, 52),
        "orb_col": (255, 218, 156),
        "orb_char": "◐",
        "stars": 0.2,
        "cloud": (250, 218, 206),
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
        self.base_x = self.w / 2
        self.base_y = self.h - 6
        self.gust = 0.0
        self.stars = [
            (random.randint(0, self.w - 1), random.randint(0, max(2, int(self.h * 0.45))), random.uniform(0, 6.28), random.choice(["·", "✦", "✧"]))
            for _ in range(max(12, (self.w * self.h) // 110))
        ]
        self.clouds = [
            [random.uniform(0, self.w), random.uniform(1, max(3, self.h * 0.24)), random.uniform(7, 16), random.uniform(0.18, 0.45)]
            for _ in range(4)
        ]
        self.ridge = [
            int(self.h * 0.64 + math.sin(x * 0.045) * 4.5 + math.cos(x * 0.11 + 1.4) * 2.2 + math.sin(x * 0.23) * 1.1)
            for x in range(self.w)
        ]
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
            blended = {
                "top": lerp_rgb(a["top"], b["top"], frac),
                "mid": lerp_rgb(a["mid"], b["mid"], frac),
                "bot": lerp_rgb(a["bot"], b["bot"], frac),
                "mtn": lerp_rgb(a["mtn"], b["mtn"], frac),
                "ground": lerp_rgb(a["ground"], b["ground"], frac),
                "orb_col": lerp_rgb(a["orb_col"], b["orb_col"], frac),
                "orb_char": a["orb_char"] if frac < 0.5 else b["orb_char"],
                "stars": a["stars"] * (1 - frac) + b["stars"] * frac,
                "cloud": lerp_rgb(a["cloud"], b["cloud"], frac),
            }
            return blended, f"auto:{SKY_ORDER[i]}"
        return SKIES[self.theme["sky"]], self.theme["sky"]

    def _generate_tree(self):
        self.segments.clear()
        self.leaves.clear()
        max_depth = 6
        trunk_len = max(5, int(self.h * 0.23))

        def grow(x, y, angle, length, depth):
            if depth > max_depth or length < 1.2:
                return
            steps = max(2, int(length * 2))
            cx, cy = x, y
            for s in range(steps):
                t = s / steps
                wobble = math.sin(t * math.pi + depth) * 0.12
                nx = cx + math.sin(angle + wobble) * 0.55
                ny = cy - math.cos(angle + wobble) * 0.35
                char = "█" if depth <= 1 else ("▓" if depth == 2 else ("▒" if depth == 3 else "•"))
                color = self.theme["trunk"] if depth <= 2 else self.theme["branch"]
                self.segments.append((nx, ny, depth, max_depth, char, color))
                cx, cy = nx, ny

            if depth >= 4:
                for _ in range(random.randint(5, 9)):
                    ox = cx + random.uniform(-3.8, 3.8)
                    oy = cy + random.uniform(-1.8, 1.8)
                    ch = random.choice(["✿", "❀", "✦", "•", "·", "o"])
                    col = random.choice(self.theme["leaves"])
                    self.leaves.append((ox, oy, ch, col, random.uniform(0, 6.28), 0.35 + depth * 0.14))

            if depth < max_depth:
                spread = random.uniform(0.32, 0.58)
                grow(cx, cy, angle - spread, length * random.uniform(0.68, 0.82), depth + 1)
                grow(cx, cy, angle + spread, length * random.uniform(0.68, 0.82), depth + 1)
                if random.random() < 0.35:
                    grow(cx, cy, angle + random.uniform(-0.18, 0.18), length * 0.72, depth + 1)

        grow(self.base_x, self.base_y, random.uniform(-0.12, 0.12), trunk_len, 0)

    def _spawn_petal(self):
        if not self.leaves:
            return
        lx, ly, *_ = random.choice(self.leaves)
        self.petals.append([
            lx, ly,
            random.uniform(0.12, 0.42),
            random.uniform(0.08, 0.20),
            "❄" if self.theme_name == "pine" else random.choice(["·", "˚", "✿", "°"]),
            random.uniform(0, 6.28),
        ])

    def render_frame(self, t, grow_progress):
        sky, sky_label = self.current_sky(t)
        self.gust *= 0.94
        wind = math.sin(t * 1.1) * 0.8 + math.sin(t * 2.3) * 0.25 + self.gust

        # Base sky gradient + ground buffer
        bg_grid = [[(0, 0, 0) for _ in range(self.w)] for _ in range(self.h)]
        fg_grid = [[(" ", None) for _ in range(self.w)] for _ in range(self.h)]

        ground_y = int(self.base_y) + 3
        for y in range(self.h):
            if y >= ground_y:
                col = sky["ground"]
            else:
                ratio = y / max(1, ground_y - 1)
                if ratio < 0.55:
                    col = lerp_rgb(sky["top"], sky["mid"], ratio / 0.55)
                else:
                    col = lerp_rgb(sky["mid"], sky["bot"], (ratio - 0.55) / 0.45)
            for x in range(self.w):
                bg_grid[y][x] = col

        def put(x, y, ch, col):
            ix, iy = int(round(x)), int(round(y))
            if 0 <= ix < self.w and 0 <= iy < self.h:
                fg_grid[iy][ix] = (ch, col)

        # Stars
        if sky["stars"] > 0.05:
            for sx, sy, phase, sch in self.stars:
                if sy < self.ridge[sx] - 1:
                    twinkle = 0.5 + 0.5 * math.sin(t * 3.2 + phase)
                    if twinkle * sky["stars"] > 0.35:
                        sc = lerp_rgb(sky["mid"], (255, 252, 235), twinkle * sky["stars"])
                        put(sx, sy, sch, sc)

        # Sun / Moon
        orb_x = int(self.w * 0.8)
        orb_y = max(3, int(self.h * 0.18))
        put(orb_x, orb_y, sky["orb_char"], sky["orb_col"])

        # Drifting clouds
        for cl in self.clouds:
            cl[0] = (cl[0] + cl[3] + wind * 0.25) % (self.w + 20)
            cx, cy, cw = int(cl[0]) - 10, int(cl[1]), int(cl[2])
            for dx in range(cw):
                edge = 1.0 - abs((dx / max(1, cw - 1)) * 2 - 1)
                if edge > 0.25:
                    put(cx + dx, cy, "▄" if edge > 0.65 else "░", lerp_rgb(bg_grid[cy][cx + dx] if 0 <= cx + dx < self.w else sky["mid"], sky["cloud"], 0.72))

        # Mountain ridge
        for x in range(self.w):
            ry = self.ridge[x]
            for y in range(ry, ground_y):
                shade = 0.82 + 0.18 * ((y - ry) / max(1, ground_y - ry))
                bg_grid[y][x] = tuple(min(255, int(c * shade)) for c in sky["mtn"])
            if 0 <= ry < self.h:
                put(x, ry, "▔", lerp_rgb(sky["mtn"], sky["bot"], 0.22))

        # Moss / grass strip
        for x in range(self.w):
            if ground_y < self.h:
                put(x, ground_y, random.choice([" ", " ", " ", "▁", "‗"]), (115, 168, 112))

        # Pot
        pot_y = int(self.base_y)
        pot_w = min(26, max(16, int(self.w * 0.28)))
        px = int(self.base_x - pot_w // 2)
        pot_col, rim_col, soil_col = (145, 92, 68), (180, 120, 90), (72, 52, 42)
        for i in range(pot_w):
            put(px + i, pot_y, "▄", soil_col if 2 < i < pot_w - 3 else rim_col)
            put(px + i, pot_y + 1, "▀", rim_col)
        for i in range(2, pot_w - 2):
            put(px + i, pot_y + 2, "█", pot_col)
        for i in range(4, pot_w - 4):
            put(px + i, pot_y + 3, "▀", pot_col)

        # Tree branches
        for x, y, depth, max_d, ch, col in self.segments[:int(len(self.segments) * grow_progress)]:
            put(x + (depth / max_d) ** 2 * wind * 0.65, y, ch, col)

        # Leaves
        if grow_progress > 0.45:
            leaf_ratio = min(1.0, (grow_progress - 0.45) / 0.55)
            for lx, ly, ch, col, phase, amp in self.leaves[:int(len(self.leaves) * leaf_ratio)]:
                put(lx + wind * amp + math.sin(t * 2.2 + phase) * 0.25, ly + math.cos(t * 1.6 + phase) * 0.08, ch, col)

        # Petals / snow
        spawn_prob = 0.45 if abs(self.gust) > 0.8 else 0.22
        if grow_progress >= 1.0 and random.random() < spawn_prob and len(self.petals) < 42:
            self._spawn_petal()

        alive = []
        for p in self.petals:
            p[0] += p[2] + wind * 0.28 + math.sin(t * 2 + p[5]) * 0.14
            p[1] += p[3]
            if 0 <= p[0] < self.w and 0 <= p[1] < self.h:
                put(p[0], p[1], p[4], self.theme["petal"])
                alive.append(p)
        self.petals = alive

        # Fireflies at night/dusk
        if sky["stars"] > 0.3 and grow_progress >= 1.0:
            if len(self.fireflies) < 8 and random.random() < 0.08:
                self.fireflies.append([random.uniform(2, self.w - 3), random.uniform(ground_y - 12, ground_y - 1), random.uniform(0, 6.28)])
            alive_ff = []
            for ff in self.fireflies:
                ff[0] += math.sin(t * 1.7 + ff[2]) * 0.35
                ff[1] += math.cos(t * 1.3 + ff[2]) * 0.18
                if 0 <= ff[0] < self.w and 0 <= ff[1] < self.h:
                    glow = 0.5 + 0.5 * math.sin(t * 5.0 + ff[2])
                    put(ff[0], ff[1], "✦" if glow > 0.7 else "·", lerp_rgb((110, 140, 60), (235, 255, 130), glow))
                    alive_ff.append(ff)
            self.fireflies = alive_ff

        # HUD line
        hud = f" bonsai-live v0.2.0 | theme:{self.theme_name} | sky:{sky_label} | [t]heme [s]ky [g]ust [r]egrow [q]uit "
        hud = hud[:self.w]

        lines = []
        for y in range(self.h):
            out = []
            last_style = None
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
    theme = "sakura"
    sky = "auto"
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--sky" and i + 1 < len(args):
            sky = args[i + 1]
            i += 2
        elif args[i] in THEMES:
            theme = args[i]
            i += 1
        else:
            print(f"Usage: bonsai-live [sakura|maple|pine] [--sky auto|day|dusk|night|dawn]")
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
    start, grow_duration = time.time(), 3.5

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
                scene.gust = 2.6 if scene.gust >= 0 else -2.6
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
