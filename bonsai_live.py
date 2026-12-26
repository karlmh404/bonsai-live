#!/usr/bin/env python3
import math, random, signal, sys, time, shutil

THEMES = {
    "sakura": {
        "trunk": (110, 75, 58),
        "branch": (135, 95, 72),
        "leaves": [(255, 183, 197), (255, 154, 178), (242, 121, 153), (255, 214, 224)],
        "petal": (255, 200, 215),
    },
    "maple": {
        "trunk": (92, 64, 51),
        "branch": (120, 82, 62),
        "leaves": [(217, 79, 48), (240, 124, 41), (186, 45, 38), (247, 178, 72)],
        "petal": (235, 105, 45),
    },
    "pine": {
        "trunk": (98, 72, 54),
        "branch": (122, 92, 68),
        "leaves": [(46, 125, 75), (67, 160, 95), (34, 97, 58), (94, 186, 118)],
        "petal": (70, 145, 85),
    },
}

def rgb(r, g, b):
    return f"\033[38;2;{r};{g};{b}m"

RESET = "\033[0m"
HIDE_CURSOR = "\033[?25l"
SHOW_CURSOR = "\033[?25h"
ALT_SCREEN_ON = "\033[?1049h"
ALT_SCREEN_OFF = "\033[?1049l"
CLEAR_HOME = "\033[H"

class Bonsai:
    def __init__(self, width, height, theme_name="sakura"):
        self.w, self.h = width, height
        self.theme = THEMES.get(theme_name, THEMES["sakura"])
        self.segments, self.leaves, self.petals = [], [], []
        self.base_x, self.base_y = width / 2, height - 6
        self._generate_tree()

    def _generate_tree(self):
        self.segments.clear()
        self.leaves.clear()
        max_depth = 6
        trunk_len = max(5, int(self.h * 0.24))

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
            random.uniform(0.15, 0.45),
            random.uniform(0.08, 0.22),
            random.choice(["·", "˚", "✿", "°"]),
            random.uniform(0, 6.28),
        ])

    def render_frame(self, t, grow_progress):
        grid = [[(" ", None) for _ in range(self.w)] for _ in range(self.h)]
        wind = math.sin(t * 1.1) * 0.8 + math.sin(t * 2.3) * 0.25

        pot_y = int(self.base_y)
        pot_w = min(26, max(16, int(self.w * 0.28)))
        px = int(self.base_x - pot_w // 2)
        pot_col, rim_col, soil_col = (145, 92, 68), (180, 120, 90), (72, 52, 42)

        def put(x, y, ch, col):
            ix, iy = int(round(x)), int(round(y))
            if 0 <= ix < self.w and 0 <= iy < self.h:
                grid[iy][ix] = (ch, col)

        for i in range(pot_w):
            put(px + i, pot_y, "▄", soil_col if 2 < i < pot_w - 3 else rim_col)
            put(px + i, pot_y + 1, "▀", rim_col)
        for i in range(2, pot_w - 2):
            put(px + i, pot_y + 2, "█", pot_col)
        for i in range(4, pot_w - 4):
            put(px + i, pot_y + 3, "▀", pot_col)

        for x, y, depth, max_d, ch, col in self.segments[:int(len(self.segments) * grow_progress)]:
            put(x + (depth / max_d) ** 2 * wind * 0.65, y, ch, col)

        if grow_progress > 0.45:
            leaf_ratio = min(1.0, (grow_progress - 0.45) / 0.55)
            for lx, ly, ch, col, phase, amp in self.leaves[:int(len(self.leaves) * leaf_ratio)]:
                put(lx + wind * amp + math.sin(t * 2.2 + phase) * 0.25, ly + math.cos(t * 1.6 + phase) * 0.08, ch, col)

        if grow_progress >= 1.0 and random.random() < 0.22 and len(self.petals) < 28:
            self._spawn_petal()

        alive = []
        for p in self.petals:
            p[0] += p[2] + wind * 0.18 + math.sin(t * 2 + p[5]) * 0.12
            p[1] += p[3]
            if 0 <= p[0] < self.w and 0 <= p[1] < self.h:
                put(p[0], p[1], p[4], self.theme["petal"])
                alive.append(p)
        self.petals = alive

        lines = []
        for row in grid:
            out, last_col = [], None
            for ch, col in row:
                if col != last_col:
                    out.append(rgb(*col) if col else RESET)
                    last_col = col
                out.append(ch)
            out.append(RESET)
            lines.append("".join(out))
        return CLEAR_HOME + "\n".join(lines)

def main():
    theme = sys.argv[1] if len(sys.argv) > 1 else "sakura"
    if theme not in THEMES:
        print(f"Themes: {', '.join(THEMES.keys())}")
        sys.exit(1)

    running = True
    def stop(*_):
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    size = shutil.get_terminal_size((80, 24))
    bonsai = Bonsai(size.columns, size.lines - 1, theme)

    sys.stdout.write(ALT_SCREEN_ON + HIDE_CURSOR)
    sys.stdout.flush()
    start, grow_duration = time.time(), 3.5

    try:
        while running:
            now = time.time()
            t = now - start
            progress = min(1.0, t / grow_duration)
            new_size = shutil.get_terminal_size((80, 24))
            if new_size.columns != bonsai.w or new_size.lines - 1 != bonsai.h:
                bonsai = Bonsai(new_size.columns, new_size.lines - 1, theme)
                start = now
                t = progress = 0.0
            sys.stdout.write(bonsai.render_frame(t, progress))
            sys.stdout.flush()
            time.sleep(0.05)
    finally:
        sys.stdout.write(SHOW_CURSOR + RESET + ALT_SCREEN_OFF)
        sys.stdout.flush()

if __name__ == "__main__":
    main()
