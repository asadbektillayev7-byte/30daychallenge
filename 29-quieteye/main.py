"""QuietEye — Day 29: a hands-free, voice-free assistant.

The camera sees you, a vision model describes what it sees, a language model
answers, and your Mac speaks the answer. Open your mouth wide for a moment
(or press Space) to ask. Four stages run in their own threads, joined by small
queues that drop old work instead of falling behind.
"""

import argparse
import base64
import json
import queue
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent

# ---------------------------------------------------------------- settings
VISION_MODEL = "moondream"     # small and quick; qwen2.5vl:3b is sharper but slow
CHAT_MODEL = "qwen2.5:3b"
OLLAMA = "http://127.0.0.1:11434/api/chat"
IMAGE_SIZE = 378          # longest side of the photo sent to the vision model
MOUTH_OPEN = 0.30         # lip gap / mouth width that counts as "wide open"
HOLD = 0.8                # seconds the mouth must stay open to ask
AUTO_EVERY = 20           # seconds between automatic looks in auto mode
CHANGE = 12.0             # how much the picture must change for auto mode
HISTORY = 3               # past exchanges the assistant remembers
VOICE_RATE = 190          # words per minute for macOS `say`

VISION_PROMPT = ("Describe the person in this photo: their expression, what their "
                 "hands are doing, and any object they hold.")
SYSTEM = (
    "You are QuietEye, a friendly assistant that watches through a webcam. The user "
    "does not type or speak: they talk with their face, gestures and by showing "
    "objects. You get a description of what the camera sees. Reply in one or two "
    "short sentences, at most 30 words, that react helpfully: notice their mood, "
    "answer what a gesture seems to ask, or say something useful about an object "
    "they show. Speak to them directly as \"you\", never \"he\" or \"she\". "
    "Never mention the camera, the photo or the description.")

STAGES = ["capture", "vision", "think", "speak"]
PANEL_H = 660             # minimum window height so the text panel fits


# --------------------------------------------------------------- face cues
# MediaPipe Face Mesh landmark numbers
LIP_TOP, LIP_BOTTOM, MOUTH_LEFT, MOUTH_RIGHT = 13, 14, 78, 308


def mouth_ratio(points):
    """Lip gap divided by mouth width. ~0.05 closed, ~0.5 wide open."""
    gap = np.linalg.norm(np.subtract(points[LIP_TOP], points[LIP_BOTTOM]))
    width = np.linalg.norm(np.subtract(points[MOUTH_LEFT], points[MOUTH_RIGHT])) or 1
    return float(gap / width)


class Trigger:
    """Fires once when the mouth stays open for HOLD seconds; must close to re-arm."""

    def __init__(self, threshold=MOUTH_OPEN, hold=HOLD):
        self.threshold, self.hold = threshold, hold
        self.since, self.armed = None, True

    def update(self, ratio, t):
        if ratio is None or ratio < self.threshold:
            self.since, self.armed = None, True
            return False
        if self.since is None:
            self.since = t
        if self.armed and t - self.since >= self.hold:
            self.armed = False
            return True
        return False

    def progress(self, t):
        if self.since is None or not self.armed:
            return 0.0
        return min(1.0, (t - self.since) / self.hold)


def scene_change(a, b):
    """Mean brightness change between two small grey thumbnails, 0..255."""
    if a is None or b is None:
        return 255.0
    return float(np.mean(cv2.absdiff(a, b)))


def thumb(frame):
    return cv2.cvtColor(cv2.resize(frame, (64, 48)), cv2.COLOR_BGR2GRAY)


# ------------------------------------------------------------------ models
def to_jpeg_b64(frame, size=IMAGE_SIZE):
    h, w = frame.shape[:2]
    s = size / max(h, w)
    small = cv2.resize(frame, (int(w * s), int(h * s))) if s < 1 else frame
    ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return base64.b64encode(buf.tobytes()).decode()


def ollama_chat(model, messages, timeout=400, max_tokens=120):
    body = json.dumps({"model": model, "messages": messages, "stream": False,
                       "keep_alive": "15m",
                       "options": {"temperature": 0.5, "num_predict": max_tokens}}).encode()
    req = urllib.request.Request(OLLAMA, body, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())["message"]["content"].strip()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise RuntimeError(f"model {model} is not downloaded: ollama pull {model}")
        raise RuntimeError(f"Ollama error {e.code}")
    except TimeoutError:
        raise RuntimeError(f"{model} took too long; the first run loads it, try again")
    except OSError as e:
        if "timed out" in str(e):
            raise RuntimeError(f"{model} took too long; the first run loads it, try again")
        raise RuntimeError("Ollama is not running: open -a Ollama")


def describe(frame, model=VISION_MODEL):
    return ollama_chat(model, [{"role": "user", "content": VISION_PROMPT,
                                "images": [to_jpeg_b64(frame)]}], max_tokens=80)


def build_messages(description, history):
    msgs = [{"role": "system", "content": SYSTEM}]
    for seen, said in history:
        msgs.append({"role": "user", "content": f"Now: {seen}"})
        msgs.append({"role": "assistant", "content": said})
    msgs.append({"role": "user", "content": f"Now: {description}"})
    return msgs


def short(text, words=40):
    text = " ".join(text.replace("*", "").replace("#", "").split())
    parts = text.split()
    return " ".join(parts[:words]) + ("..." if len(parts) > words else "")


def say(text, rate=VOICE_RATE):
    if shutil.which("say"):
        subprocess.run(["say", "-r", str(rate), text], check=False)
    else:
        print(f"[speak] {text}")
        time.sleep(min(6, 0.06 * len(text)))


# ---------------------------------------------------------------- pipeline
def put_latest(q, item):
    """Put into a size-1 queue; if it is full, throw the old item away.

    Returns True if something was dropped."""
    dropped = False
    while True:
        try:
            q.put_nowait(item)
            return dropped
        except queue.Full:
            try:
                q.get_nowait()
                dropped = True
            except queue.Empty:
                pass


class Pipeline:
    """capture -> [q] -> vision -> [q] -> think -> [q] -> speak, one thread each."""

    def __init__(self, vision_fn, think_fn, speak_fn, history=HISTORY):
        self.vision_fn, self.think_fn, self.speak_fn = vision_fn, think_fn, speak_fn
        self.q = {s: queue.Queue(maxsize=1) for s in STAGES[1:]}
        self.lock = threading.Lock()
        self.state = {s: "idle" for s in STAGES}
        self.ms = {s: deque(maxlen=20) for s in STAGES}
        self.dropped = {s: 0 for s in STAGES[1:]}
        self.total = deque(maxlen=20)
        self.seen, self.said, self.error = "", "", ""
        self.history = deque(maxlen=history)
        self.jobs_done = 0
        self.running = True
        for name, fn in (("vision", self._vision), ("think", self._think), ("speak", self._speak)):
            threading.Thread(target=self._loop, args=(name, fn), daemon=True).start()

    # stage 1 runs in the caller's thread (the camera loop)
    def submit(self, frame, capture_ms=0.0):
        job = {"frame": frame, "t0": time.time() - capture_ms / 1000}
        self._time("capture", capture_ms)
        if put_latest(self.q["vision"], job):
            with self.lock:
                self.dropped["vision"] += 1

    def _time(self, stage, ms):
        with self.lock:
            self.ms[stage].append(ms)

    def _set(self, stage, value):
        with self.lock:
            self.state[stage] = value

    def _loop(self, name, fn):
        while self.running:
            try:
                job = self.q[name].get(timeout=0.2)
            except queue.Empty:
                continue
            self._set(name, "busy")
            start = time.time()
            try:
                out = fn(job)
                self._time(name, (time.time() - start) * 1000)
                self._set(name, "done")
            except Exception as e:      # one bad job must not stop the pipeline
                with self.lock:
                    self.error = str(e)
                self._set(name, "error")
                continue
            nxt = STAGES[STAGES.index(name) + 1] if name != "speak" else None
            if nxt and put_latest(self.q[nxt], out):
                with self.lock:
                    self.dropped[nxt] += 1

    def _vision(self, job):
        seen = short(self.vision_fn(job["frame"]))
        with self.lock:
            self.seen, self.error = seen, ""
        return {**job, "seen": seen, "frame": None}

    def _think(self, job):
        with self.lock:
            hist = list(self.history)
        said = short(self.think_fn(job["seen"], hist), 35)
        with self.lock:
            self.said = said
            self.history.append((job["seen"], said))
        return {**job, "said": said}

    def _speak(self, job):
        self.speak_fn(job["said"])
        with self.lock:
            self.total.append((time.time() - job["t0"]) * 1000)
            self.jobs_done += 1
        return job

    def busy(self):
        with self.lock:
            return any(v == "busy" for v in self.state.values()) or any(
                not q.empty() for q in self.q.values())

    def snapshot(self):
        with self.lock:
            return {
                "state": dict(self.state), "dropped": dict(self.dropped),
                "last": {s: (self.ms[s][-1] if self.ms[s] else None) for s in STAGES},
                "avg": {s: (sum(self.ms[s]) / len(self.ms[s]) if self.ms[s] else None) for s in STAGES},
                "total": self.total[-1] if self.total else None,
                "seen": self.seen, "said": self.said, "error": self.error,
                "done": self.jobs_done}

    def stop(self):
        self.running = False


def bottleneck(avg):
    known = {s: v for s, v in avg.items() if v}
    return max(known, key=known.get) if known else None


# ----------------------------------------------------------------- drawing
WHITE, GREY, DIM, DARK = (235, 235, 235), (140, 140, 140), (70, 70, 70), (26, 24, 22)
GREEN, AMBER, RED, BLUE = (120, 215, 120), (60, 180, 255), (90, 90, 235), (235, 170, 100)
STATE_COL = {"idle": DIM, "busy": AMBER, "done": GREEN, "error": RED}


def put(img, s, org, scale=0.5, col=WHITE, th=1):
    cv2.putText(img, s, org, cv2.FONT_HERSHEY_SIMPLEX, scale, col, th, cv2.LINE_AA)


def wrap(s, width=40):
    lines, line = [], ""
    for word in s.split():
        if len(line) + len(word) + 1 > width and line:
            lines.append(line)
            line = word
        else:
            line = (line + " " + word).strip()
    return lines + ([line] if line else [])


def panel(snap, h, mode, hint):
    p = np.full((h, 380, 3), DARK, np.uint8)
    put(p, "QuietEye", (18, 34), 0.9, WHITE, 2)
    put(p, mode, (18, 58), 0.45, GREY)
    worst = bottleneck(snap["avg"])
    y = 90
    for i, s in enumerate(STAGES):
        st = snap["state"][s]
        cv2.rectangle(p, (18, y), (362, y + 38), (40, 38, 36), -1)
        cv2.circle(p, (36, y + 19), 8, STATE_COL[st], -1)
        put(p, f"{i + 1} {s}", (54, y + 24), 0.5, WHITE)
        last, avg = snap["last"][s], snap["avg"][s]
        if last is not None:
            put(p, f"{last / 1000:5.1f}s" if last >= 1000 else f"{last:4.0f}ms", (170, y + 24), 0.45, WHITE)
            frac = min(1.0, (avg or 0) / 20000)
            cv2.rectangle(p, (240, y + 14), (240 + int(110 * frac) + 2, y + 24),
                          RED if s == worst else BLUE, -1)
        drop = snap["dropped"].get(s, 0)
        if drop:
            put(p, f"dropped {drop}", (240, y + 36), 0.35, AMBER)
        if i < 3:
            cv2.arrowedLine(p, (36, y + 38), (36, y + 50), GREY, 1, tipLength=0.4)
        y += 50
    total = snap["total"]
    put(p, f"end to end: {total / 1000:.1f}s" if total else "end to end: -", (18, y + 6), 0.5, GREEN if total else GREY)
    if worst:
        put(p, f"bottleneck: {worst}", (200, y + 6), 0.45, RED)
    y += 34
    put(p, "SEES", (18, y), 0.45, GREY)
    seen = wrap(snap["seen"] or "-", 42)
    if len(seen) > 3:
        seen = seen[:3]
        seen[-1] += "..."
    for line in seen:
        y += 20
        put(p, line, (18, y), 0.45, WHITE)
    y += 30
    put(p, "SAYS", (18, y), 0.45, GREY)
    for line in wrap(snap["said"] or "-", 34)[:4]:
        y += 24
        put(p, line, (18, y), 0.55, GREEN)
    if snap["error"]:
        for i, line in enumerate(wrap(snap["error"], 44)[:2]):
            put(p, line, (18, h - 66 + i * 16), 0.4, RED)
    put(p, hint[0], (18, h - 30), 0.4, GREY)
    put(p, hint[1], (18, h - 12), 0.4, GREY)
    return p


# ------------------------------------------------------------------- run
def make_pipeline(args):
    speak = (lambda text: print(f"[says] {text}")) if args.no_speak else say
    return Pipeline(lambda frame: describe(frame, args.vision),
                    lambda seen, hist: ollama_chat(args.model, build_messages(seen, hist)),
                    speak)


def run_camera(args):
    import mediapipe as mp

    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        raise SystemExit(f"Camera {args.camera} did not open. Allow camera access for Terminal, or try --camera 1.")
    mesh = mp.solutions.face_mesh.FaceMesh(max_num_faces=1, refine_landmarks=False,
                                           min_detection_confidence=0.5, min_tracking_confidence=0.5)
    pipe, trig = make_pipeline(args), Trigger()
    auto, last_auto, last_thumb = args.auto, 0.0, None
    flash, flash_text = 0.0, ""
    hint = ("open mouth wide = ask   SPACE ask   A auto", "M mute voice   S save   Q quit")
    print("QuietEye: warming up the models in the background...")
    threading.Thread(target=warm_up, args=(args,), daemon=True).start()
    started = time.time()
    while True:
        t_cap = time.time()
        ok, frame = cap.read()
        if not ok:
            break
        frame = cv2.resize(frame, (800, int(800 * frame.shape[0] / frame.shape[1])))
        h, w = frame.shape[:2]
        res = mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        cap_ms = (time.time() - t_cap) * 1000
        now = time.time()
        ratio, pts = None, None
        if res.multi_face_landmarks:
            lm = res.multi_face_landmarks[0].landmark
            pts = {i: (lm[i].x * w, lm[i].y * h) for i in (LIP_TOP, LIP_BOTTOM, MOUTH_LEFT, MOUTH_RIGHT, 10, 152)}
            ratio = mouth_ratio(pts)
        ask, why = False, ""
        if trig.update(ratio, now):
            ask, why = True, "mouth open"
        small = thumb(frame)
        if auto and pts and now - last_auto > AUTO_EVERY and not pipe.busy() \
                and scene_change(small, last_thumb) > CHANGE:
            ask, why = True, "auto: scene changed"
        key = cv2.waitKey(1) & 0xFF
        if key == ord(" "):
            ask, why = True, "space"
        if ask:
            pipe.submit(frame.copy(), cap_ms)
            last_auto, last_thumb = now, small
            flash, flash_text = now, f"asked ({why})"

        view = cv2.flip(frame, 1)
        if pts:
            for i in (LIP_TOP, LIP_BOTTOM, MOUTH_LEFT, MOUTH_RIGHT):
                cv2.circle(view, (int(w - pts[i][0]), int(pts[i][1])), 3, GREEN, -1)
        bar = view[h - 50:h]
        bar[:] = (bar * 0.4).astype(np.uint8)
        put(view, "mouth", (14, h - 20), 0.5, GREY)
        r = 0 if ratio is None else min(1.0, ratio / (MOUTH_OPEN * 1.6))
        cv2.rectangle(view, (80, h - 32), (380, h - 18), DIM, -1)
        cv2.rectangle(view, (80, h - 32), (80 + int(300 * r), h - 18), GREEN if (ratio or 0) >= MOUTH_OPEN else WHITE, -1)
        tx = 80 + int(300 / 1.6)
        cv2.line(view, (tx, h - 38), (tx, h - 12), AMBER, 2)
        prog = trig.progress(now)
        if prog:
            cv2.ellipse(view, (w - 50, h - 25), (16, 16), -90, 0, 360 * prog, GREEN, 4)
        if ratio is None:
            put(view, "no face", (400, h - 20), 0.5, AMBER)
        if now - flash < 1.5:
            put(view, flash_text, (20, 40), 0.9, GREEN, 2)
        mode = f"camera   auto {'on' if auto else 'off'}   voice {'off' if args.no_speak else 'on'}"
        H = max(h, PANEL_H)
        if H > h:      # widescreen camera: add space under the picture for the panel
            view = np.vstack([view, np.zeros((H - h, w, 3), np.uint8)])
        out = np.hstack([view, panel(pipe.snapshot(), H, mode, hint)])
        cv2.imshow("QuietEye", out)
        if key in (ord("q"), 27):
            break
        if key == ord("a"):
            auto = not auto
        elif key == ord("m"):
            args.no_speak = not args.no_speak
            pipe.speak_fn = (lambda text: print(f"[says] {text}")) if args.no_speak else say
        elif key == ord("s"):
            cv2.imwrite(str(HERE / "quieteye.png"), out)
            flash, flash_text = now, "saved quieteye.png"
        if args.seconds and now - started > args.seconds:
            break
    pipe.stop()
    cap.release()
    cv2.destroyAllWindows()


def warm_up(args):
    """Load both models into memory so the first question is not slow."""
    for model in (args.vision, args.model):
        try:
            ollama_chat(model, [{"role": "user", "content": "hi"}], timeout=300, max_tokens=1)
        except RuntimeError as e:
            print(f"warm-up: {e}")


def run_image(args):
    frame = cv2.imread(args.image)
    if frame is None:
        raise SystemExit(f"Could not read image {args.image}")
    pipe = make_pipeline(args)
    pipe.submit(frame, 0.0)
    start = time.time()
    while pipe.jobs_done == 0 and time.time() - start < 400:
        snap = pipe.snapshot()
        if snap["error"]:
            raise SystemExit(f"Error: {snap['error']}")
        time.sleep(0.1)
    snap = pipe.snapshot()
    print(f"SEES: {snap['seen']}")
    print(f"SAYS: {snap['said']}")
    for s in STAGES:
        ms = snap["last"][s]
        print(f"  {s:8} {'-' if ms is None else f'{ms / 1000:6.2f} s'}")
    print(f"  total    {snap['total'] / 1000:6.2f} s   bottleneck: {bottleneck(snap['avg'])}")
    pipe.stop()


# -------------------------------------------------------------------- test
def self_test():
    checks = []

    def check(name, cond):
        checks.append(bool(cond))
        print(f"  {'ok ' if cond else 'FAIL'} {name}")

    print("QuietEye self-test")
    closed = {LIP_TOP: (0, 0), LIP_BOTTOM: (0, 2), MOUTH_LEFT: (-20, 1), MOUTH_RIGHT: (20, 1)}
    wide = {LIP_TOP: (0, 0), LIP_BOTTOM: (0, 20), MOUTH_LEFT: (-18, 10), MOUTH_RIGHT: (18, 10)}
    check("mouth ratio: closed small, wide open large",
          mouth_ratio(closed) < 0.1 and mouth_ratio(wide) > MOUTH_OPEN)
    tr, fired = Trigger(), []
    for i in range(60):                       # 2 s open at 30 fps
        fired.append(tr.update(0.5, i / 30))
    check("trigger fires once after the hold, not every frame", sum(fired) == 1 and fired.index(True) >= 23)
    tr.update(0.05, 2.1)
    fired2 = [tr.update(0.5, 2.2 + i / 30) for i in range(30)]
    check("closing the mouth re-arms the trigger", sum(fired2) == 1)
    tr3 = Trigger()
    check("a quick yawn-length blip under the hold does nothing",
          not any(tr3.update(0.5, i / 30) for i in range(10)) and not tr3.update(0.05, 0.4))
    img = np.zeros((48, 64), np.uint8)
    check("scene change: same picture 0, different picture large",
          scene_change(img, img) == 0 and scene_change(img, img + 100) == 100)
    q = queue.Queue(maxsize=1)
    put_latest(q, "old")
    check("full queue drops the old item and keeps the newest", put_latest(q, "new") and q.get() == "new")
    frame = np.full((480, 640, 3), 128, np.uint8)
    b = base64.b64decode(to_jpeg_b64(frame))
    dec = cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)
    check("photo is shrunk to 378 px and sent as JPEG", b[:2] == b"\xff\xd8" and max(dec.shape[:2]) == IMAGE_SIZE)
    msgs = build_messages("smiling, holding a mug", [("frowning", "Rough day?")])
    check("prompt: system, remembered exchange, then now",
          [m["role"] for m in msgs] == ["system", "user", "assistant", "user"] and "mug" in msgs[-1]["content"])
    check("replies are cleaned and shortened", short("**Hi** there " + "word " * 60, 5) == "Hi there word word word...")

    spoken = []
    pipe = Pipeline(lambda f: "a person smiling", lambda s, h: f"Nice smile! ({len(h)})", spoken.append)
    pipe.submit(frame, 5)
    t0 = time.time()
    while pipe.jobs_done < 1 and time.time() - t0 < 3:
        time.sleep(0.01)
    snap = pipe.snapshot()
    check("pipeline: capture -> vision -> think -> speak", spoken == ["Nice smile! (0)"] and snap["seen"] == "a person smiling")
    check("every stage is timed", all(snap["last"][s] is not None for s in STAGES) and snap["total"] >= 5)
    pipe.submit(frame, 5)
    t0 = time.time()
    while pipe.jobs_done < 2 and time.time() - t0 < 3:
        time.sleep(0.01)
    check("assistant remembers the last exchange", spoken[-1] == "Nice smile! (1)")
    pipe.stop()

    slow = Pipeline(lambda f: (time.sleep(0.3), "busy desk")[1], lambda s, h: "ok", lambda t: None)
    for _ in range(6):
        slow.submit(frame)
        time.sleep(0.02)
    t0 = time.time()
    while slow.busy() and time.time() - t0 < 3:
        time.sleep(0.02)
    s2 = slow.snapshot()
    check("slow vision: extra frames are dropped, not queued forever",
          s2["dropped"]["vision"] >= 3 and s2["done"] <= 3)
    check("bottleneck is the slowest stage", bottleneck(s2["avg"]) == "vision")
    slow.stop()

    def boom(f):
        raise RuntimeError("Ollama is not running: open -a Ollama")
    bad = Pipeline(boom, lambda s, h: "x", lambda t: None)
    bad.submit(frame)
    time.sleep(0.4)
    s3 = bad.snapshot()
    check("an error is shown and the pipeline keeps running",
          s3["state"]["vision"] == "error" and "not running" in s3["error"] and bad.running)
    bad.stop()
    passed = sum(checks)
    print(f"{passed}/{len(checks)} checks passed")
    return passed == len(checks)


def main():
    ap = argparse.ArgumentParser(description="Camera sees you, AI answers, Mac speaks.")
    ap.add_argument("--image", help="run the pipeline once on a photo, no camera")
    ap.add_argument("--auto", action="store_true", help="also ask by itself when the scene changes")
    ap.add_argument("--no-speak", action="store_true", help="print replies instead of speaking")
    ap.add_argument("--vision", default=VISION_MODEL, help="Ollama vision model")
    ap.add_argument("--model", default=CHAT_MODEL, help="Ollama chat model")
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--seconds", type=float, default=0)
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()
    if args.test:
        raise SystemExit(0 if self_test() else 1)
    if args.image:
        run_image(args)
    else:
        run_camera(args)


if __name__ == "__main__":
    main()
