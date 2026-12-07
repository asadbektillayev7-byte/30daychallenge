"""PodDeck — Day 30: one home screen for all 30 days.

Finds every project in the repo, shows it as a tile with its status, launches
it in its own Terminal window with its own environment, runs every self-test,
and watches the machine (CPU, memory, Ollama) while you work.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path(os.environ.get("PODDECK_REPO", HERE.parent))   # the 30daychallenge folder
STATE_FILE = HERE / ".poddeck.json"
LAUNCH_DIR = HERE / ".launch"
OLLAMA_TAGS = "http://127.0.0.1:11434/api/tags"
TEST_TIMEOUT = 180

# Tags for filtering. Needs: cam = camera, mic = microphone, ai = Ollama.
TAGS = {
    1: "camera", 2: "camera", 3: "camera audio", 4: "camera", 5: "camera audio",
    6: "audio", 7: "audio", 8: "ai", 9: "audio ai", 10: "ai tools", 11: "audio ai",
    12: "camera ai", 13: "ai tools", 14: "hardware ai", 15: "audio", 16: "audio",
    17: "hardware", 18: "camera ai", 19: "hardware", 20: "tools camera audio",
    21: "hardware audio", 22: "hardware ai", 23: "camera", 24: "hardware ai tools",
    25: "hardware ai tools", 26: "hardware", 27: "camera", 28: "audio ai",
    29: "camera ai", 30: "tools",
}
NEEDS = {
    1: "cam", 2: "cam", 3: "cam", 4: "cam", 5: "cam", 6: "mic", 8: "ai", 9: "mic",
    10: "ai", 11: "ai", 12: "cam", 13: "ai", 14: "ai", 15: "mic", 16: "mic",
    18: "cam", 20: "cam mic", 22: "ai", 23: "cam", 24: "ai", 25: "ai", 27: "cam",
    28: "ai", 29: "cam ai",
}
FILTERS = ["all", "camera", "audio", "ai", "hardware", "tools"]


# --------------------------------------------------------------- discovery
ROW = re.compile(r"^\|\s*(\d+)\s*[—-]\s*([^|]+?)\s*\|\s*\[([^\]]+)\]\([^)]*\)\s*\|\s*([^|]+?)\s*\|")


def read_catalog(readme_text):
    """Root README table rows -> {day: (name, folder, description)}."""
    out = {}
    for line in readme_text.splitlines():
        m = ROW.match(line)
        if m:
            out[int(m.group(1))] = (m.group(2), m.group(3), m.group(4))
    return out


def flags_in(code):
    return {f for f in ("--test", "--demo", "--no-ai") if f'"{f}"' in code}


def discover(repo=REPO):
    """Every NN-name folder with a main.py, enriched from the root README."""
    readme = repo / "README.md"
    catalog = read_catalog(readme.read_text()) if readme.exists() else {}
    projects = []
    for folder in sorted(repo.iterdir()):
        m = re.match(r"^(\d\d)-(.+)$", folder.name)
        main = folder / "main.py"
        if not (m and folder.is_dir() and main.exists()):
            continue
        day = int(m.group(1))
        name, _, desc = catalog.get(day, (m.group(2).replace("-", " ").title(), folder.name, ""))
        code = main.read_text(errors="ignore")
        projects.append({
            "day": day, "name": name, "folder": folder.name, "path": str(folder),
            "desc": desc, "flags": sorted(flags_in(code)),
            "lines": code.count("\n"),
            "tags": TAGS.get(day, "").split(), "needs": NEEDS.get(day, "").split(),
            "venv": (folder / ".venv" / "bin" / "python").exists(),
            "req": (folder / "requirements.txt").exists(),
            "readme": (folder / "README.md").exists(),
        })
    return projects


def shipped_days(repo=REPO):
    try:
        out = subprocess.run(["git", "-C", str(repo), "log", "--format=%s"],
                             capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return set()
    return {int(m.group(1)) for m in re.finditer(r"^Day (\d+):", out, re.M)}


# ------------------------------------------------------------------ tests
RESULT = re.compile(r"(\d+)\s*/\s*(\d+)\s+checks passed")


def parse_result(output, code):
    """Self-test output -> ('pass' | 'fail', 'N/M' or exit text)."""
    m = None
    for m in RESULT.finditer(output):
        pass
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        return ("pass" if a == b and code == 0 else "fail"), f"{a}/{b}"
    return ("pass" if code == 0 else "fail"), ("ok" if code == 0 else f"exit {code}")


def run_test(project, timeout=TEST_TIMEOUT):
    if "--test" not in project["flags"]:
        return {"status": "none", "score": "no test", "tail": [], "secs": 0, "when": time.time()}
    if not project["venv"]:
        return {"status": "fail", "score": "no .venv", "tail": ["Run setup first (U)."], "secs": 0,
                "when": time.time()}
    env = {**os.environ, "SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy", "MPLBACKEND": "Agg"}
    start = time.time()
    try:
        p = subprocess.run([str(Path(project["path"]) / ".venv/bin/python"), "main.py", "--test"],
                           cwd=project["path"], capture_output=True, text=True, timeout=timeout, env=env)
        out, code = p.stdout + p.stderr, p.returncode
    except subprocess.TimeoutExpired:
        out, code = f"timed out after {timeout}s", -1
    status, score = parse_result(out, code)
    lines = [ln for ln in out.splitlines() if ln.strip()]
    return {"status": status, "score": score, "tail": lines[-8:], "secs": round(time.time() - start, 1),
            "when": time.time()}


def load_state(path=STATE_FILE):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return {}


def save_state(state, path=STATE_FILE):
    try:
        Path(path).write_text(json.dumps(state, indent=1))
    except OSError:
        pass


# ----------------------------------------------------------------- launch
def command_for(project, action):
    """The one-line shell command PodDeck runs for an action."""
    cd = f"cd {project['path']}"
    py = ".venv/bin/python main.py"
    if action == "setup":
        if project["req"]:
            return f"{cd} && uv venv --python 3.12 && uv pip install -r requirements.txt && {py} --test"
        return f"{cd} && echo 'No requirements.txt: follow the setup line in README.md' && open README.md"
    if action == "demo" and "--demo" in project["flags"]:
        return f"{cd} && {py} --demo"
    if action == "test":
        return f"{cd} && {py} --test"
    return f"{cd} && {py}"


def open_in_terminal(command, tag, launch_dir=LAUNCH_DIR, dry=False):
    """Write a double-clickable .command file and open it: a new Terminal window.

    This needs no special macOS permission, unlike scripting Terminal."""
    launch_dir.mkdir(exist_ok=True)
    script = launch_dir / f"{tag}.command"
    script.write_text(f"#!/bin/zsh\n# made by PodDeck\n{command}\necho\necho '[PodDeck] finished. You can close this window.'\n")
    script.chmod(0o755)
    if not dry:
        subprocess.Popen(["open", str(script)])
    return script


# ---------------------------------------------------------------- monitor
class Monitor:
    """CPU, memory and Ollama status, refreshed in a background thread."""

    def __init__(self):
        self.cpu = self.mem = 0.0
        self.mem_gb = (0.0, 0.0)
        self.ollama, self.models = False, []
        self.running = True
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        try:
            import psutil
        except ImportError:
            psutil = None
        while self.running:
            if psutil:
                self.cpu = psutil.cpu_percent(interval=1.0)
                vm = psutil.virtual_memory()
                self.mem, self.mem_gb = vm.percent, (vm.used / 1e9, vm.total / 1e9)
            try:
                with urllib.request.urlopen(OLLAMA_TAGS, timeout=1.5) as r:
                    self.models = [m["name"] for m in json.loads(r.read())["models"]]
                    self.ollama = True
            except (OSError, ValueError, KeyError):
                self.ollama, self.models = False, []
            time.sleep(2)


# ------------------------------------------------------------------- deck
class Deck:
    """Everything the window shows, without any drawing; easy to test."""

    def __init__(self, projects, state=None, shipped=None, state_path=STATE_FILE):
        self.all, self.state = projects, state if state is not None else {}
        self.state_path = state_path
        self.shipped = shipped or set()
        self.filter, self.sel = "all", 0
        self.queue, self.testing, self.message = [], None, ""
        self.lock = threading.Lock()

    @property
    def shown(self):
        if self.filter == "all":
            return self.all
        return [p for p in self.all if self.filter in p["tags"]]

    def selected(self):
        s = self.shown
        return s[min(self.sel, len(s) - 1)] if s else None

    def set_filter(self, name):
        self.filter, self.sel = name, 0

    def move(self, dx, dy, cols):
        n = len(self.shown)
        if not n:
            return
        i = self.sel + dx + dy * cols
        self.sel = max(0, min(n - 1, i))

    def result(self, project):
        return self.state.get(project["folder"])

    def summary(self):
        res = [self.result(p) for p in self.all]
        passing = sum(1 for r in res if r and r["status"] == "pass")
        failing = sum(1 for r in res if r and r["status"] == "fail")
        with_tests = sum(1 for p in self.all if "--test" in p["flags"])
        return {"projects": len(self.all), "shipped": len(self.shipped | {p["day"] for p in self.all}),
                "lines": sum(p["lines"] for p in self.all), "with_tests": with_tests,
                "passing": passing, "failing": failing,
                "ready": sum(p["venv"] for p in self.all)}

    def queue_tests(self, projects):
        with self.lock:
            for p in projects:
                if "--test" in p["flags"] and p["folder"] not in self.queue:
                    self.queue.append(p["folder"])
        threading.Thread(target=self.work, daemon=True).start()

    def work(self, runner=run_test):
        while True:
            with self.lock:
                if self.testing or not self.queue:
                    return
                folder = self.queue.pop(0)
                self.testing = folder
            project = next(p for p in self.all if p["folder"] == folder)
            res = runner(project)
            with self.lock:
                self.state[folder] = res
                self.testing = None
                self.message = f"{project['name']}: {res['score']} in {res['secs']}s"
            if self.state_path:
                save_state(self.state, self.state_path)


# ----------------------------------------------------------------- window
BG, TILE, TILE_HI, WHITE, GREY, DIM = (14, 16, 20), (30, 33, 40), (44, 49, 60), (236, 236, 236), (140, 145, 155), (75, 80, 90)
GREEN, RED, AMBER, BLUE, TEAL = (110, 215, 140), (235, 95, 95), (250, 190, 80), (110, 165, 250), (90, 200, 200)
TAG_COL = {"camera": BLUE, "audio": AMBER, "ai": (200, 140, 250), "hardware": TEAL, "tools": GREY}


def run_window(args):
    import pygame

    pygame.init()
    W, H = 1240, 780
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("PodDeck — 30 days, one home screen")
    font = lambda s, b=False: pygame.font.SysFont("menlo", s, bold=b)
    f_title, f_name, f_small, f_tiny = font(26, True), font(15, True), font(13), font(11)
    deck = Deck(discover(), load_state(), shipped_days())
    mon = Monitor()
    cols, tw, th, gx, gy, top = 6, 190, 70, 10, 8, 124
    tiles = []
    clock, t0, last_click = pygame.time.Clock(), time.time(), 0.0
    deck.message = "Arrows or mouse to pick. ENTER run, D demo, T test, A test all, U setup, R readme."

    def act(action):
        p = deck.selected()
        if not p:
            return
        if action == "test":
            deck.queue_tests([p])
            deck.message = f"Testing {p['name']}..."
            return
        if action == "readme":
            subprocess.Popen(["open", str(Path(p["path"]) / "README.md")])
            return
        if action == "folder":
            subprocess.Popen(["open", p["path"]])
            return
        if action != "setup" and not p["venv"]:
            deck.message = f"{p['name']} has no .venv yet. Press U to set it up."
            return
        open_in_terminal(command_for(p, action), f"{p['folder']}-{action}")
        deck.message = f"Opened {p['name']} ({action}) in a new Terminal window."

    running = True
    while running:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN:
                k = ev.key
                if k in (pygame.K_q, pygame.K_ESCAPE):
                    running = False
                elif k == pygame.K_RIGHT:
                    deck.move(1, 0, cols)
                elif k == pygame.K_LEFT:
                    deck.move(-1, 0, cols)
                elif k == pygame.K_DOWN:
                    deck.move(0, 1, cols)
                elif k == pygame.K_UP:
                    deck.move(0, -1, cols)
                elif k in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    act("run")
                elif k == pygame.K_d:
                    act("demo")
                elif k == pygame.K_t:
                    act("test")
                elif k == pygame.K_a:
                    deck.queue_tests(deck.shown)
                    deck.message = f"Testing {sum('--test' in p['flags'] for p in deck.shown)} projects, one by one..."
                elif k == pygame.K_u:
                    act("setup")
                elif k == pygame.K_r:
                    act("readme")
                elif k == pygame.K_f:
                    act("folder")
                elif k == pygame.K_TAB:
                    i = (FILTERS.index(deck.filter) + 1) % len(FILTERS)
                    deck.set_filter(FILTERS[i])
                elif pygame.K_0 <= k <= pygame.K_5:
                    deck.set_filter(FILTERS[k - pygame.K_0])
                elif k == pygame.K_s:
                    pygame.image.save(screen, str(HERE / "poddeck.png"))
                    deck.message = "Saved poddeck.png"
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                for i, rect in tiles:
                    if rect.collidepoint(ev.pos):
                        double = deck.sel == i and time.time() - last_click < 0.4
                        deck.sel, last_click = i, time.time()
                        if double:
                            act("run")
            elif ev.type == pygame.MOUSEWHEEL:
                deck.move(0, -ev.y, cols)
        if args.seconds and time.time() - t0 > args.seconds:
            running = False

        # ---- header
        screen.fill(BG)
        sm = deck.summary()
        screen.blit(f_title.render("PodDeck", True, WHITE), (24, 18))
        screen.blit(f_small.render("30 days of builds, one home screen", True, GREY), (160, 28))
        prog = min(1, sm["shipped"] / 30)
        pygame.draw.rect(screen, DIM, (24, 60, 360, 10), border_radius=5)
        pygame.draw.rect(screen, GREEN, (24, 60, int(360 * prog), 10), border_radius=5)
        screen.blit(f_small.render(f"{sm['shipped']}/30 days shipped   {sm['lines']:,} lines of Python", True, WHITE), (24, 76))
        tests = f"tests {sm['passing']} pass"
        if sm["failing"]:
            tests += f", {sm['failing']} fail"
        tests += f" of {sm['with_tests']}"
        screen.blit(f_small.render(tests, True, RED if sm["failing"] else GREEN), (24, 96))

        # machine monitor
        mx = 760
        for i, (label, val, col) in enumerate((("CPU", mon.cpu, BLUE), ("RAM", mon.mem, AMBER))):
            y = 22 + i * 24
            screen.blit(f_small.render(label, True, GREY), (mx, y))
            pygame.draw.rect(screen, DIM, (mx + 44, y + 4, 200, 10), border_radius=5)
            pygame.draw.rect(screen, RED if val > 85 else col, (mx + 44, y + 4, int(2 * val), 10), border_radius=5)
            extra = f"{val:3.0f}%" + (f"  {mon.mem_gb[0]:.1f}/{mon.mem_gb[1]:.0f} GB" if label == "RAM" else "")
            screen.blit(f_small.render(extra, True, WHITE), (mx + 252, y))
        oll = f"Ollama {'on' if mon.ollama else 'off'}" + (f" · {len(mon.models)} models" if mon.ollama else "  (open -a Ollama)")
        screen.blit(f_small.render(oll, True, GREEN if mon.ollama else GREY), (mx, 70))
        if mon.ollama and mon.models:
            names = ", ".join(m[:-7] if m.endswith(":latest") else m for m in mon.models)
            screen.blit(f_tiny.render(names[:36] + ("…" if len(names) > 36 else ""), True, GREY), (mx + 190, 73))

        # filter chips
        x = 420
        for i, name in enumerate(FILTERS):
            label = f"{i} {name}"
            wdt = f_small.size(label)[0] + 18
            on = deck.filter == name
            pygame.draw.rect(screen, TAG_COL.get(name, WHITE) if on else TILE, (x, 88, wdt, 22), border_radius=11)
            screen.blit(f_small.render(label, True, BG if on else GREY), (x + 9, 91))
            x += wdt + 6

        # ---- tiles
        tiles.clear()
        shown = deck.shown
        sel = deck.selected()
        rows_visible = 5
        first_row = max(0, deck.sel // cols - rows_visible + 1)
        for i, p in enumerate(shown):
            r, c = divmod(i, cols)
            if r < first_row or r >= first_row + rows_visible:
                continue
            rect = pygame.Rect(24 + c * (tw + gx), top + 6 + (r - first_row) * (th + gy), tw, th)
            tiles.append((i, rect))
            is_sel = p is sel
            pygame.draw.rect(screen, TILE_HI if is_sel else TILE, rect, border_radius=10)
            if is_sel:
                pygame.draw.rect(screen, WHITE, rect, 2, border_radius=10)
            screen.blit(f_tiny.render(f"DAY {p['day']:02d}", True, GREY), (rect.x + 10, rect.y + 7))
            name = p["name"] if f_name.size(p["name"])[0] <= tw - 20 else p["name"][:15] + "…"
            screen.blit(f_name.render(name, True, WHITE), (rect.x + 10, rect.y + 22))
            tx = rect.x + 14
            for tag in p["tags"][:3]:
                pygame.draw.circle(screen, TAG_COL[tag], (tx, rect.y + 55), 4)
                tx += 12
            res = deck.result(p)
            if deck.testing == p["folder"]:
                txt, col = "testing" + "." * (int(time.time() * 3) % 4), AMBER
            elif p["folder"] in deck.queue:
                txt, col = "queued", GREY
            elif res:
                txt, col = res["score"], GREEN if res["status"] == "pass" else (GREY if res["status"] == "none" else RED)
            else:
                txt, col = ("ready" if p["venv"] else "needs setup"), (GREY if p["venv"] else AMBER)
            screen.blit(f_tiny.render(txt, True, col), (rect.right - 10 - f_tiny.size(txt)[0], rect.y + 48))
            needs = " ".join(p["needs"])
            if needs:
                screen.blit(f_tiny.render(needs, True, DIM), (rect.right - 10 - f_tiny.size(needs)[0], rect.y + 7))

        # ---- detail panel
        py0 = top + 6 + rows_visible * (th + gy) + 6
        pygame.draw.rect(screen, TILE, (24, py0, W - 48, H - py0 - 44), border_radius=10)
        if sel:
            screen.blit(f_title.render(f"Day {sel['day']} · {sel['name']}", True, WHITE), (40, py0 + 12))
            screen.blit(f_small.render(sel["desc"][:110], True, GREY), (40, py0 + 50))
            tags = "  ".join(sel["tags"]) + (f"   needs: {', '.join(sel['needs'])}" if sel["needs"] else "")
            screen.blit(f_small.render(tags, True, TEAL), (40, py0 + 72))
            y = py0 + 100
            actions = [("ENTER", "run"), ("D", "demo"), ("T", "test"), ("U", "setup")]
            for key, action in actions:
                if action == "demo" and "--demo" not in sel["flags"]:
                    continue
                if action == "test" and "--test" not in sel["flags"]:
                    continue
                screen.blit(f_small.render(f"{key:>5}", True, AMBER), (40, y))
                screen.blit(f_small.render(command_for(sel, action).replace(str(REPO) + "/", "")[:78], True, WHITE), (100, y))
                y += 20
            res = deck.result(sel)
            if res and res["tail"]:
                when = time.strftime("%b %d %H:%M", time.localtime(res["when"]))
                screen.blit(f_small.render(f"last test: {res['score']} · {res['secs']}s · {when}", True,
                                           GREEN if res["status"] == "pass" else RED), (720, py0 + 100))
                for j, line in enumerate(res["tail"][-6:]):
                    screen.blit(f_tiny.render(line[:70], True, GREY), (720, py0 + 122 + j * 15))
        screen.blit(f_small.render(deck.message[:120], True, AMBER), (24, H - 36))
        screen.blit(f_tiny.render("arrows/click pick · ENTER run · D demo · T test · A test all · U setup · R readme · F folder · TAB/0-5 filter · S save · Q quit",
                                  True, GREY), (24, H - 16))
        pygame.display.flip()
        clock.tick(30)
    mon.running = False
    pygame.quit()


# ---------------------------------------------------------------- terminal
def print_list(check=False):
    projects = discover()
    state = load_state()
    deck = Deck(projects, state, shipped_days())
    if check:
        print(f"Running {sum('--test' in p['flags'] for p in projects)} self-tests, one by one...\n")
    for p in projects:
        if check and "--test" in p["flags"]:
            state[p["folder"]] = run_test(p)
            save_state(state)
        r = state.get(p["folder"])
        score = r["score"] if r else ("ready" if p["venv"] else "needs setup")
        mark = {"pass": "✓", "fail": "✗"}.get(r["status"] if r else "", "·")
        print(f" {mark} Day {p['day']:02d}  {p['name']:<22} {score:<12} {p['desc'][:60]}")
    sm = deck.summary()
    print(f"\n{sm['shipped']}/30 days shipped · {sm['lines']:,} lines · tests {sm['passing']} pass, "
          f"{sm['failing']} fail of {sm['with_tests']}")
    return sm


# -------------------------------------------------------------------- test
def self_test():
    import tempfile

    checks = []

    def check(name, cond):
        checks.append(bool(cond))
        print(f"  {'ok ' if cond else 'FAIL'} {name}")

    print("PodDeck self-test")
    readme = ("| Day | Folder | What |\n| --- | --- | --- |\n"
              "| 07 — KeyboardOscilloscope | [07-keyboardoscilloscope](07-keyboardoscilloscope/) | Keyboard tones |\n"
              "| 28 — DitDah | [28-ditdah](28-ditdah/) | Spacebar Morse key |\n")
    cat = read_catalog(readme)
    check("reads project names from the README table",
          cat[28] == ("DitDah", "28-ditdah", "Spacebar Morse key") and 7 in cat)
    check("finds --test and --demo in code", flags_in('p.add_argument("--test")\np.add_argument("--demo")') == {"--test", "--demo"})

    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        (repo / "README.md").write_text(readme)
        for name, code in (("07-keyboardoscilloscope", "print('hi')\n"),
                           ("28-ditdah", 'import sys\nif "--test" in sys.argv: print("15/15 checks passed")\n')):
            (repo / name).mkdir()
            (repo / name / "main.py").write_text(code)
        (repo / "notes").mkdir()
        (repo / "00-setup").mkdir()
        projects = discover(repo)
        check("discovers only NN-name folders that have main.py", [p["day"] for p in projects] == [7, 28])
        dd = projects[1]
        check("project gets name, tags, needs, and flags",
              dd["name"] == "DitDah" and "audio" in dd["tags"] and dd["needs"] == ["ai"] and dd["flags"] == ["--test"])
        check("missing .venv is noticed", dd["venv"] is False and run_test(dd)["score"] == "no .venv")
        venv_bin = repo / "28-ditdah" / ".venv" / "bin"
        venv_bin.mkdir(parents=True)
        (venv_bin / "python").symlink_to(sys.executable)
        dd["venv"] = True
        res = run_test(dd)
        check("runs a project's self-test with its own python", res["status"] == "pass" and res["score"] == "15/15")
        script = open_in_terminal(command_for(dd, "demo"), "x", repo / ".launch", dry=True)
        check("launch file is an executable zsh script", script.read_text().startswith("#!/bin/zsh")
              and os.access(script, os.X_OK) and f"cd {dd['path']}" in script.read_text())
        save_state({"a": {"status": "pass"}}, repo / "s.json")
        check("test results are saved and loaded", load_state(repo / "s.json")["a"]["status"] == "pass"
              and load_state(repo / "missing.json") == {})

    check("parses 'N/M checks passed'", parse_result("x\n14/14 checks passed\n", 0) == ("pass", "14/14")
          and parse_result("13/14 checks passed", 1) == ("fail", "13/14")
          and parse_result("Traceback", 1) == ("fail", "exit 1"))
    p = {"path": "/r/28-ditdah", "flags": ["--demo", "--test"], "req": True}
    check("commands: run, demo, test, setup",
          command_for(p, "run").endswith(".venv/bin/python main.py")
          and command_for(p, "demo").endswith("--demo")
          and "uv pip install -r requirements.txt" in command_for(p, "setup")
          and command_for({**p, "flags": []}, "demo").endswith("main.py"))

    fake = [{"day": d, "name": f"P{d}", "folder": f"{d:02d}-p", "path": "", "desc": "", "flags": ["--test"],
             "lines": 100, "tags": TAGS[d].split(), "needs": [], "venv": True, "req": True}
            for d in (1, 6, 8, 17, 26)]
    deck = Deck(fake, {}, {1, 6, 8, 17, 26, 29}, state_path=None)
    deck.set_filter("camera")
    check("filter by tag", [p["day"] for p in deck.shown] == [1])
    deck.set_filter("all")
    deck.move(1, 0, 3)
    deck.move(0, 1, 3)
    check("arrow keys move on the grid and stop at the end", deck.sel == 4)
    deck.queue = [p["folder"] for p in fake]
    deck.work(runner=lambda pr: {"status": "fail" if pr["day"] == 8 else "pass", "score": "1/1", "tail": [],
                                 "secs": 0, "when": 0})
    sm = deck.summary()
    check("test-all runs every project and counts results",
          sm["passing"] == 4 and sm["failing"] == 1 and sm["shipped"] == 6 and sm["lines"] == 500)
    passed = sum(checks)
    print(f"{passed}/{len(checks)} checks passed")
    return passed == len(checks)


def main():
    ap = argparse.ArgumentParser(description="One home screen for all 30 days.")
    ap.add_argument("--list", action="store_true", help="print every project and its status")
    ap.add_argument("--check-all", action="store_true", help="run every project's self-test in Terminal")
    ap.add_argument("--seconds", type=float, default=0)
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()
    if args.test:
        raise SystemExit(0 if self_test() else 1)
    if args.list or args.check_all:
        sm = print_list(check=args.check_all)
        raise SystemExit(1 if args.check_all and sm["failing"] else 0)
    run_window(args)


if __name__ == "__main__":
    main()
