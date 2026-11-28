"""HitRate — Day 26: simulate a CPU memory cache. Watch hits, misses, and evictions.

Memory addresses stream into a small cache. Each address is split into tag | index | offset,
lands in a set, and becomes a HIT (already there) or a MISS (fetched from slow RAM, maybe
evicting an old block). Change the cache shape, the replacement policy, and the access
pattern, and watch the hit rate change.

Run:  .venv/bin/python main.py             (animated window)
      .venv/bin/python main.py --compare   (table of hit rates for every pattern and shape)
      .venv/bin/python main.py --test      (check the cache logic)
"""

import argparse
import math
import os
import random
import sys
from collections import OrderedDict, deque

HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------- settings you can change ----------------
CACHE_BYTES = 256                 # total cache size (small so you can see every slot)
BLOCK_SIZES = [8, 16, 32]         # bytes per block (a.k.a. cache line)
WAYS = [1, 2, 4, "full"]          # 1 = direct-mapped, full = fully associative
POLICIES = ["LRU", "FIFO", "Random"]
ADDR_BITS = 12                    # addresses shown as 12 bits (0x000..0xFFF)
HIT_TIME, MISS_PENALTY = 1, 100   # cycles, for AMAT
WIDTH, HEIGHT = 1200, 760
SPEEDS = [1, 2, 5, 10, 20, 60]    # accesses per second

BG = (14, 15, 19)
PANEL = (24, 26, 32)
EDGE = (48, 52, 62)
TEXT = (232, 234, 238)
DIM = (120, 126, 138)
HIT = (110, 220, 140)
MISS = (240, 96, 90)
EVICT = (250, 170, 70)
TAG_C = (120, 170, 255)
IDX_C = (250, 200, 90)
OFF_C = (200, 140, 255)


# ---------------- the cache (tested) ----------------
def split(addr, block, sets):
    """address -> (tag, index, offset) and the bit widths."""
    ob = int(math.log2(block))
    ib = int(math.log2(sets))
    offset = addr & (block - 1)
    index = (addr >> ob) & (sets - 1)
    tag = addr >> (ob + ib)
    return tag, index, offset, ob, ib


class Cache:
    def __init__(self, size=CACHE_BYTES, block=16, ways=2, policy="LRU", seed=1):
        lines = size // block
        self.ways = lines if ways == "full" else ways
        self.sets = lines // self.ways
        self.block, self.size, self.policy = block, size, policy
        self.rng = random.Random(seed)
        self.lines = [[None] * self.ways for _ in range(self.sets)]   # each: dict(tag, used, born)
        self.clock = 0
        self.hits = self.misses = self.evictions = 0
        self.kinds = {"compulsory": 0, "capacity": 0, "conflict": 0}
        self.seen = set()                                  # blocks ever loaded (for compulsory)
        self.shadow = OrderedDict()                        # fully associative LRU twin (for conflict)

    def access(self, addr):
        self.clock += 1
        tag, index, offset, _, _ = split(addr, self.block, self.sets)
        block_id = addr // self.block
        # what a fully associative LRU cache of the same size would do
        shadow_hit = block_id in self.shadow
        if shadow_hit:
            self.shadow.move_to_end(block_id)
        else:
            self.shadow[block_id] = True
            if len(self.shadow) > self.sets * self.ways:
                self.shadow.popitem(last=False)

        row = self.lines[index]
        for way, line in enumerate(row):
            if line and line["tag"] == tag:
                line["used"] = self.clock
                self.hits += 1
                self.seen.add(block_id)
                return {"hit": True, "set": index, "way": way, "tag": tag, "offset": offset, "evicted": None}

        self.misses += 1
        if block_id not in self.seen:
            kind = "compulsory"          # first time ever: nothing could have helped
        elif shadow_hit:
            kind = "conflict"            # a fully associative cache would have kept it
        else:
            kind = "capacity"            # the cache is simply too small
        self.kinds[kind] += 1
        self.seen.add(block_id)

        empty = [w for w, line in enumerate(row) if line is None]
        evicted = None
        if empty:
            way = empty[0]
        else:
            if self.policy == "LRU":
                way = min(range(self.ways), key=lambda w: row[w]["used"])
            elif self.policy == "FIFO":
                way = min(range(self.ways), key=lambda w: row[w]["born"])
            else:
                way = self.rng.randrange(self.ways)
            evicted = row[way]["tag"]
            self.evictions += 1
        row[way] = {"tag": tag, "used": self.clock, "born": self.clock}
        return {"hit": False, "set": index, "way": way, "tag": tag, "offset": offset,
                "evicted": evicted, "kind": kind}

    def hit_rate(self):
        total = self.hits + self.misses
        return self.hits / total if total else 0.0

    def amat(self):
        """Average memory access time in cycles: hit time + miss rate x miss penalty."""
        return HIT_TIME + (1 - self.hit_rate()) * MISS_PENALTY


# ---------------- access patterns (tested) ----------------
INT = 4   # bytes per int


def pattern(name, rng=None):
    rng = rng or random.Random(7)
    if name == "sequential":                     # walk an int array once
        return [i * INT for i in range(256)]
    if name == "loop":                           # scan a small array 5 times (it fits in the cache)
        return [i * INT for _ in range(5) for i in range(48)]
    if name == "conflict":                       # 3 blocks that all land in the same set, again and again
        return [a for _ in range(10) for a in (0x000, 0x100, 0x200)]
    if name == "matrix rows":                    # 16x16 int matrix, row by row (how C stores it)
        return [(r * 16 + c) * INT for r in range(16) for c in range(16)]
    if name == "matrix cols":                    # same matrix, column by column
        return [(r * 16 + c) * INT for c in range(16) for r in range(16)]
    if name == "random":                         # jumping around 2 KB
        return [rng.randrange(0, 2048, INT) for _ in range(256)]
    raise ValueError(name)


PATTERNS = ["sequential", "loop", "conflict", "matrix rows", "matrix cols", "random"]
PATTERN_NOTES = {
    "sequential": "Neighbors share a block: 1 miss brings in the next few ints (spatial locality).",
    "loop": "The array fits, so after the first pass everything hits (temporal locality).",
    "conflict": "All 3 blocks map to one set. Direct-mapped and 2-way thrash; 4-way fixes it.",
    "matrix rows": "Row order walks memory in a straight line: friendly to the cache.",
    "matrix cols": "Column order jumps 64 bytes each step: almost every access misses.",
    "random": "No pattern, no locality: the cache can only help by luck.",
}


def run_all(name, block, ways, policy):
    c = Cache(block=block, ways=ways, policy=policy)
    for a in pattern(name):
        c.access(a)
    return c


# ---------------- terminal compare ----------------
def compare():
    print(f"Hit rate for a {CACHE_BYTES}-byte cache, {BLOCK_SIZES[1]}-byte blocks, LRU\n")
    head = f"{'pattern':<14}" + "".join(f"{('direct' if w == 1 else str(w) + '-way' if w != 'full' else 'fully'):>10}" for w in WAYS)
    print(head)
    print("-" * len(head))
    for name in PATTERNS:
        row = f"{name:<14}"
        for w in WAYS:
            row += f"{run_all(name, BLOCK_SIZES[1], w, 'LRU').hit_rate() * 100:>9.0f}%"
        print(row)
    print(f"\nBlock size effect (2-way, LRU)\n{'pattern':<14}" + "".join(f"{str(b) + ' B':>10}" for b in BLOCK_SIZES))
    for name in PATTERNS:
        print(f"{name:<14}" + "".join(f"{run_all(name, b, 2, 'LRU').hit_rate() * 100:>9.0f}%" for b in BLOCK_SIZES))


# ---------------- animated window ----------------
def run_window(seconds=0):
    import time
    import pygame

    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("HitRate — Day 26")
    clock = pygame.time.Clock()
    big = pygame.font.SysFont("helveticaneue,arial", 54, bold=True)
    mid = pygame.font.SysFont("helveticaneue,arial", 20, bold=True)
    mono = pygame.font.SysFont("menlo,consolas,monospace", 14)
    tiny = pygame.font.SysFont("menlo,consolas,monospace", 12)

    st = {"p": 0, "b": 1, "w": 1, "pol": 0, "speed": 2}

    def reset():
        st["cache"] = Cache(block=BLOCK_SIZES[st["b"]], ways=WAYS[st["w"]], policy=POLICIES[st["pol"]])
        st["stream"] = pattern(PATTERNS[st["p"]])
        st["i"] = 0
        st["last"] = None
        st["log"] = deque(maxlen=24)
        st["rates"] = []
        st["flash"] = 0.0

    reset()
    playing = True
    acc = 0.0
    started = time.time()

    def step():
        c = st["cache"]
        if st["i"] >= len(st["stream"]):
            return
        addr = st["stream"][st["i"]]
        st["i"] += 1
        r = c.access(addr)
        r["addr"] = addr
        st["last"] = r
        st["log"].appendleft(r)
        st["rates"].append(c.hit_rate())
        st["flash"] = 1.0

    running = True
    while running:
        dt = clock.tick(60) / 1000
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.KEYDOWN:
                k = e.key
                if k in (pygame.K_q, pygame.K_ESCAPE):
                    running = False
                elif k == pygame.K_SPACE:
                    playing = not playing
                elif k == pygame.K_RIGHT:
                    playing = False
                    step()
                elif k in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS):
                    st["speed"] = min(len(SPEEDS) - 1, st["speed"] + 1)
                elif k in (pygame.K_MINUS, pygame.K_KP_MINUS):
                    st["speed"] = max(0, st["speed"] - 1)
                elif pygame.K_1 <= k <= pygame.K_6:
                    st["p"] = k - pygame.K_1
                    reset()
                elif k == pygame.K_a:
                    st["w"] = (st["w"] + 1) % len(WAYS)
                    reset()
                elif k == pygame.K_b:
                    st["b"] = (st["b"] + 1) % len(BLOCK_SIZES)
                    reset()
                elif k == pygame.K_p:
                    st["pol"] = (st["pol"] + 1) % len(POLICIES)
                    reset()
                elif k == pygame.K_r:
                    reset()
                elif k == pygame.K_s:
                    pygame.image.save(screen, os.path.join(HERE, "hitrate.png"))
        if playing:
            acc += dt * SPEEDS[st["speed"]]
            while acc >= 1:
                acc -= 1
                step()
        st["flash"] = max(0.0, st["flash"] - dt * 3)

        c, last = st["cache"], st["last"]
        screen.fill(BG)
        # ---- header ----
        screen.blit(mid.render("HitRate", True, TEXT), (24, 18))
        ways_txt = "direct-mapped" if c.ways == 1 else ("fully associative" if c.sets == 1 else f"{c.ways}-way")
        cfg = f"{c.size} B cache · {c.block} B blocks · {c.sets} sets × {c.ways} ways ({ways_txt}) · {c.policy}"
        screen.blit(mono.render(cfg, True, DIM), (120, 23))
        pname = PATTERNS[st["p"]]
        screen.blit(mono.render(f"pattern {st['p'] + 1}: {pname}   {st['i']}/{len(st['stream'])}", True, TEXT), (24, 52))
        screen.blit(tiny.render(PATTERN_NOTES[pname], True, DIM), (24, 72))

        # ---- address breakdown ----
        _, _, _, ob, ib = split(0, c.block, c.sets)
        tb = ADDR_BITS - ob - ib
        bx, by = 24, 102
        pygame.draw.rect(screen, PANEL, (bx, by, 360, 118), border_radius=10)
        screen.blit(tiny.render("CURRENT ADDRESS", True, DIM), (bx + 14, by + 10))
        if last:
            bits = format(last["addr"], f"0{ADDR_BITS}b")
            x = bx + 14
            for i, ch in enumerate(bits):
                col = TAG_C if i < tb else IDX_C if i < tb + ib else OFF_C
                img = mid.render(ch, True, col)
                screen.blit(img, (x, by + 30))
                x += 22 if i not in (tb - 1, tb + ib - 1) else 32
            screen.blit(mono.render(f"0x{last['addr']:03X}", True, TEXT), (bx + 14, by + 62))
            parts = [(f"tag {last['tag']:X}", TAG_C), (f"set {last['set']}", IDX_C), (f"offset {last['offset']}", OFF_C)]
            x = bx + 90
            for t, col in parts:
                screen.blit(mono.render(t, True, col), (x, by + 62))
                x += 90
            if last["hit"]:
                verdict, col = "HIT", HIT
            elif last["evicted"] is not None:
                verdict, col = f"MISS ({last['kind']}) · evicted tag {last['evicted']:X}", EVICT
            else:
                verdict, col = f"MISS ({last['kind']})", MISS
            screen.blit(mid.render(verdict, True, col), (bx + 14, by + 86))
        x = bx + 150
        for t, col in ((f"tag {tb}", TAG_C), (f"set {ib}", IDX_C), (f"offset {ob} bits", OFF_C)):
            img = tiny.render(t, True, col)
            screen.blit(img, (x, by + 10))
            x += img.get_width() + 12

        # ---- recent accesses ----
        lx, ly = 24, 236
        pygame.draw.rect(screen, PANEL, (lx, ly, 360, HEIGHT - ly - 50), border_radius=10)
        screen.blit(tiny.render("RECENT ACCESSES", True, DIM), (lx + 14, ly + 10))
        for n, r in enumerate(st["log"]):
            col = HIT if r["hit"] else (EVICT if r["evicted"] is not None else MISS)
            txt = f"0x{r['addr']:03X}  set {r['set']:<2} {'HIT ' if r['hit'] else 'MISS'}"
            if not r["hit"]:
                txt += f" {r['kind'][:4]}"
            screen.blit(mono.render(txt, True, col), (lx + 14, ly + 32 + n * 18))
            if ly + 32 + n * 18 > HEIGHT - 90:
                break

        # ---- cache table ----
        gx, gy = 404, 102
        gw = 470
        gh = HEIGHT - gy - 50
        pygame.draw.rect(screen, PANEL, (gx, gy, gw, gh), border_radius=10)
        screen.blit(tiny.render("CACHE  (each box = one block: tag, age)", True, DIM), (gx + 14, gy + 10))
        rows = c.sets
        cols = c.ways
        cell_h = min(40, (gh - 44) // rows)
        cell_w = min(110, (gw - 70) // cols)
        for s in range(rows):
            y = gy + 32 + s * cell_h
            screen.blit(tiny.render(f"set {s}", True, IDX_C if last and last["set"] == s else DIM), (gx + 12, y + cell_h // 2 - 7))
            for w in range(cols):
                x = gx + 62 + w * cell_w
                line = c.lines[s][w]
                rect = pygame.Rect(x, y + 1, cell_w - 4, cell_h - 3)
                fill = (32, 35, 42) if line else (20, 22, 27)
                if last and last["set"] == s and last["way"] == w and st["flash"] > 0:
                    base = HIT if last["hit"] else (EVICT if last["evicted"] is not None else MISS)
                    f = st["flash"]
                    fill = tuple(int(fill[i] * (1 - f) + base[i] * f * 0.6) for i in range(3))
                pygame.draw.rect(screen, fill, rect, border_radius=5)
                pygame.draw.rect(screen, EDGE, rect, 1, border_radius=5)
                if line:
                    if cell_h >= 16:
                        screen.blit(tiny.render(f"{line['tag']:X}", True, TAG_C), (x + 6, y + (cell_h - 14) // 2))
                    age = c.clock - line["used"]
                    bar = max(2, int((cell_w - 40) * max(0.0, 1 - age / 30)))
                    pygame.draw.rect(screen, (70, 80, 96), (x + 34, y + cell_h // 2 - 2, bar, 4), border_radius=2)

        # ---- stats ----
        sx, sy = 894, 102
        sw = WIDTH - sx - 24
        pygame.draw.rect(screen, PANEL, (sx, sy, sw, gh), border_radius=10)
        screen.blit(tiny.render("HIT RATE", True, DIM), (sx + 16, sy + 12))
        rate = c.hit_rate()
        screen.blit(big.render(f"{rate * 100:.0f}%", True, HIT if rate >= 0.7 else EVICT if rate >= 0.4 else MISS), (sx + 14, sy + 28))
        lines = [(f"hits        {c.hits}", HIT), (f"misses      {c.misses}", MISS),
                 (f"evictions   {c.evictions}", EVICT), (f"AMAT        {c.amat():.1f} cycles", TEXT)]
        for n, (t, col) in enumerate(lines):
            screen.blit(mono.render(t, True, col), (sx + 16, sy + 100 + n * 22))
        screen.blit(tiny.render("MISS TYPES", True, DIM), (sx + 16, sy + 200))
        total = max(1, c.misses)
        for n, (k, col) in enumerate((("compulsory", DIM), ("capacity", MISS), ("conflict", EVICT))):
            y = sy + 220 + n * 26
            screen.blit(tiny.render(f"{k:<11}{c.kinds[k]:>4}", True, TEXT), (sx + 16, y))
            pygame.draw.rect(screen, (40, 43, 52), (sx + 150, y + 3, sw - 170, 8), border_radius=4)
            pygame.draw.rect(screen, col, (sx + 150, y + 3, int((sw - 170) * c.kinds[k] / total), 8), border_radius=4)
        # hit rate graph
        screen.blit(tiny.render("HIT RATE OVER TIME", True, DIM), (sx + 16, sy + 310))
        gx2, gy2, gw2, gh2 = sx + 16, sy + 330, sw - 32, 120
        pygame.draw.rect(screen, (18, 20, 25), (gx2, gy2, gw2, gh2), border_radius=6)
        rs = st["rates"]
        if len(rs) > 1:
            pts = [(gx2 + i * gw2 / (len(st["stream"]) - 1), gy2 + gh2 - r * gh2) for i, r in enumerate(rs)]
            pygame.draw.lines(screen, HIT, False, pts, 2)
        screen.blit(tiny.render("1 hit costs 1 cycle, 1 miss ~100", True, DIM), (sx + 16, sy + 462))
        if st["i"] >= len(st["stream"]):
            screen.blit(mid.render("done — press 1-6, A, B, P", True, TEXT), (sx + 16, sy + 490))

        help_text = ("Space play/pause   → step   +/− speed   1-6 pattern   A ways   B block   P policy   "
                     f"R reset   S save   Q quit      {SPEEDS[st['speed']]}/s")
        screen.blit(tiny.render(help_text, True, DIM), (24, HEIGHT - 32))
        pygame.display.flip()
        if seconds and time.time() - started > seconds:
            running = False
    pygame.quit()


# ---------------- self test ----------------
def self_test():
    checks = []

    def check(name, ok):
        checks.append(bool(ok))
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")

    print("HitRate self-test")
    tag, index, offset, ob, ib = split(0x1A7, 16, 8)
    check("0x1A7 with 16 B blocks and 8 sets -> tag 3, set 2, offset 7 (4+3 bits)",
          (tag, index, offset, ob, ib) == (3, 2, 7, 4, 3))
    c = Cache(block=16, ways=2)
    check("256 B, 16 B blocks, 2-way -> 8 sets x 2 ways", (c.sets, c.ways) == (8, 2))
    check("fully associative -> 1 set x 16 ways", (Cache(block=16, ways="full").sets, Cache(block=16, ways="full").ways) == (1, 16))
    r1, r2 = c.access(0x40), c.access(0x44)
    check("first access misses (compulsory), its neighbor in the same block hits",
          not r1["hit"] and r1["kind"] == "compulsory" and r2["hit"])
    check("sequential ints with 16 B blocks -> 75% hits (1 miss per 4 ints)",
          abs(run_all("sequential", 16, 2, "LRU").hit_rate() - 0.75) < 1e-9)
    check("bigger 32 B blocks -> 87.5% hits on sequential", abs(run_all("sequential", 32, 2, "LRU").hit_rate() - 0.875) < 1e-9)
    loop = run_all("loop", 16, 2, "LRU")
    check("loop over a fitting array: only the 12 first-pass misses", loop.misses == 12)
    d = run_all("conflict", 16, 1, "LRU")
    check("conflict pattern, direct-mapped: 0% hits, misses are conflict misses",
          d.hits == 0 and d.kinds["conflict"] > 0 and d.evictions > 0)
    check("conflict pattern, 2-way LRU still thrashes (3 blocks > 2 ways)", run_all("conflict", 16, 2, "LRU").hits == 0)
    check("conflict pattern, 4-way: 27 of 30 hit", run_all("conflict", 16, 4, "LRU").hits == 27)
    rows, cols = run_all("matrix rows", 16, 2, "LRU"), run_all("matrix cols", 16, 2, "LRU")
    check("matrix: row order beats column order", rows.hit_rate() > cols.hit_rate() + 0.3)
    f = Cache(block=16, ways=2, policy="FIFO")
    for a in (0x000, 0x080, 0x000, 0x100):       # same set; 0x000 is oldest but recently used
        last = f.access(a)
    l2 = Cache(block=16, ways=2, policy="LRU")
    for a in (0x000, 0x080, 0x000, 0x100):
        last2 = l2.access(a)
    check("FIFO evicts the oldest (tag 0); LRU evicts the least recently used (tag 1)",
          last["evicted"] == 0 and last2["evicted"] == 1)
    check("AMAT = 1 + miss rate x 100 (75% hits -> 26 cycles)",
          abs(run_all("sequential", 16, 2, "LRU").amat() - 26) < 1e-9)
    total = run_all("random", 16, 2, "LRU")
    check("every miss gets exactly one type", sum(total.kinds.values()) == total.misses)

    passed = sum(checks)
    print(f"\n{passed}/{len(checks)} checks passed")
    return passed == len(checks)


def main():
    p = argparse.ArgumentParser(description="HitRate — CPU cache simulator")
    p.add_argument("--compare", action="store_true", help="print hit rates for all patterns and shapes")
    p.add_argument("--seconds", type=float, default=0, help="close the window after N seconds")
    p.add_argument("--test", action="store_true", help="run the checks and exit")
    a = p.parse_args()
    if a.test:
        sys.exit(0 if self_test() else 1)
    if a.compare:
        compare()
        return
    run_window(a.seconds)


if __name__ == "__main__":
    main()
