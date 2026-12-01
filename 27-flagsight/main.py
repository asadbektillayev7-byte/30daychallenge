"""FlagSight — Day 27: read flag semaphore from your arms with a webcam.

The camera finds your shoulders and wrists (MediaPipe Pose). Each arm points
in one of 8 directions; the pair of directions is a semaphore letter. Hold a
pose to type it.
"""

import argparse
import math
import time
from collections import Counter, deque
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent

# ---------------------------------------------------------------- settings
HOLD = 0.6            # seconds a pose must stay still to be typed
SMOOTH = 7            # frames used to vote on the current symbol
MIN_VIS = 0.5         # MediaPipe visibility needed for shoulder and wrist
MIN_ARM = 0.6         # arm length / shoulder width; shorter = arm bent, ignored
MAX_OFF = 30          # degrees an arm may be off a direction's center
PRACTICE_WORDS = ["HI", "SOS", "CAT", "ORCA", "HELLO", "PYTHON", "FLAG", "DAY"]

# ------------------------------------------------------ directions and table
# Directions as an OBSERVER facing the signaller sees them.
# 0 = down, counting toward the observer's left (the signaller's right side).
DIRS = ["S", "SW", "W", "NW", "N", "NE", "E", "SE"]

CIRCLES = [  # (fixed arm, other arm positions in order, symbols)
    ("S",  ["SW", "W", "NW", "N", "NE", "E", "SE"], "ABCDEFG"),
    ("SW", ["W", "NW", "N", "NE", "E", "SE"], "HIKLMN"),
    ("W",  ["NW", "N", "NE", "E", "SE"], "OPQRS"),
    ("NW", ["N", "NE", "E", "SE"], ["T", "U", "Y", "CANCEL"]),
    ("N",  ["NE", "E", "SE"], ["NUM", "J", "V"]),
    ("NE", ["E", "SE"], "WX"),
    ("E",  ["SE"], "Z"),
]
TABLE = {frozenset(["S"]): "REST"}
for fixed, others, symbols in CIRCLES:
    for other, sym in zip(others, symbols):
        TABLE[frozenset([fixed, other])] = sym
POSE_OF = {sym: tuple(sorted(k, key=DIRS.index)) * (2 if len(k) == 1 else 1)
           for k, sym in TABLE.items()}
DIGITS = dict(zip("ABCDEFGHIK", "1234567890"))
SPECIAL = {"REST": "rest / space", "NUM": "numbers", "CANCEL": "delete",
           "J": "J / letters"}


def angle_of(dx, dy):
    """Image vector (x right, y down) -> degrees from down toward observer-left."""
    return math.degrees(math.atan2(-dx, dy)) % 360


def vec_of(angle):
    a = math.radians(angle)
    return -math.sin(a), math.cos(a)


def direction(angle):
    """Angle -> (direction name, degrees off its center)."""
    i = int((angle + 22.5) // 45) % 8
    off = abs((angle - i * 45 + 180) % 360 - 180)
    return DIRS[i], off


def classify(dir_a, dir_b):
    if dir_a is None or dir_b is None:
        return None
    return TABLE.get(frozenset([dir_a, dir_b]))


def mirror_dir(d):
    return {"SW": "SE", "SE": "SW", "W": "E", "E": "W", "NW": "NE",
            "NE": "NW"}.get(d, d)


# -------------------------------------------------------------------- arms
def arms_from_points(pts, vis=None):
    """pts: {name: (x, y)} in observer pixels with r/l shoulder & wrist.

    Returns two arm dicts (signaller's right, left): angle, dir, off, ok."""
    sw = math.dist(pts["r_shoulder"], pts["l_shoulder"]) or 1
    arms = []
    for side in ("r", "l"):
        sx, sy = pts[f"{side}_shoulder"]
        wx, wy = pts[f"{side}_wrist"]
        ang = angle_of(wx - sx, wy - sy)
        d, off = direction(ang)
        ok = math.dist((sx, sy), (wx, wy)) / sw >= MIN_ARM and off <= MAX_OFF
        if vis is not None:
            ok = ok and vis[f"{side}_shoulder"] >= MIN_VIS and vis[f"{side}_wrist"] >= MIN_VIS
        arms.append({"angle": ang, "dir": d if ok else None, "off": off, "ok": ok,
                     "shoulder": (sx, sy), "wrist": (wx, wy),
                     "elbow": pts.get(f"{side}_elbow")})
    return arms


def body_points(r_angle, l_angle, cx=400, cy=250, scale=1.0):
    """Synthetic observer-view skeleton for demo and pictures."""
    half, arm = 55 * scale, 130 * scale
    pts = {"r_shoulder": (cx - half, cy), "l_shoulder": (cx + half, cy)}
    for side, ang in (("r", r_angle), ("l", l_angle)):
        sx, sy = pts[f"{side}_shoulder"]
        vx, vy = vec_of(ang)
        pts[f"{side}_elbow"] = (sx + vx * arm / 2, sy + vy * arm / 2)
        pts[f"{side}_wrist"] = (sx + vx * arm, sy + vy * arm)
    return pts


def pose_angles(sym):
    """Symbol -> (right arm angle, left arm angle), observer view."""
    a, b = POSE_OF[sym]
    ia, ib = DIRS.index(a) * 45, DIRS.index(b) * 45
    # The arm pointing more to the observer's left belongs to the right shoulder.
    if vec_of(ia)[0] > vec_of(ib)[0] or (vec_of(ia)[0] == vec_of(ib)[0] and ia > ib):
        ia, ib = ib, ia
    return float(ia), float(ib)


# ----------------------------------------------------------------- decoder
class Decoder:
    def __init__(self, hold=HOLD, smooth=SMOOTH):
        self.hold, self.votes = hold, deque(maxlen=smooth)
        self.stable = None      # smoothed symbol
        self.since = 0.0        # when stable began
        self.locked = None      # last typed symbol; must change before repeating
        self.text, self.numbers, self.last_event = "", False, ""

    def feed(self, raw, t):
        self.votes.append(raw)
        sym, n = Counter(self.votes).most_common(1)[0]
        if n > len(self.votes) // 2 and sym != self.stable:
            self.stable, self.since = sym, t
        if self.stable != self.locked and self.locked is not None:
            self.locked = None
        if self.stable is None or self.stable == self.locked:
            return None
        if t - self.since >= self.hold:
            self.locked = self.stable
            return self.commit(self.stable)
        return None

    def progress(self, t):
        if self.stable is None or self.stable == self.locked:
            return 0.0
        return min(1.0, (t - self.since) / self.hold)

    def commit(self, sym):
        if sym == "REST":
            if self.text and not self.text.endswith(" "):
                self.text += " "
                self.last_event = "space"
            else:
                return None
        elif sym == "NUM":
            self.numbers, self.last_event = True, "numbers on"
        elif sym == "CANCEL":
            self.text, self.last_event = self.text[:-1], "delete"
        elif sym == "J" and self.numbers:
            self.numbers, self.last_event = False, "letters on"
        else:
            ch = DIGITS[sym] if self.numbers and sym in DIGITS else sym
            self.text += ch
            self.last_event = ch
        return self.last_event


# -------------------------------------------------------------- demo script
def demo_script(message="HELLO WORLD 2026"):
    """Message -> list of (symbol, seconds). Brief rests separate repeats."""
    steps, numbers, prev = [("REST", 0.5)], False, "REST"
    for ch in message.upper():
        if ch == " ":
            syms = ["REST"]
        elif ch.isdigit():
            letter = {v: k for k, v in DIGITS.items()}[ch]
            syms = ([] if numbers else ["NUM"]) + [letter]
            numbers = True
        elif ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            syms = (["J"] if numbers else []) + [ch]
            numbers = False
        else:
            continue
        for s in syms:
            if s == prev:
                steps.append(("REST", 0.3))
            steps.append((s, 1.0))
            prev = s
    steps.append(("REST", 0.8))
    return steps


def demo_frames(steps, fps=30, move=0.3):
    """Yield (t, r_angle, l_angle, target) at fps, sweeping arms between poses."""
    t, cur = 0.0, pose_angles("REST")
    for sym, dur in steps:
        goal = pose_angles(sym)
        n_move, n_hold = int(move * fps), int(dur * fps)
        for i in range(n_move + n_hold):
            k = min(1.0, (i + 1) / n_move) if n_move else 1.0
            r = cur[0] + ((goal[0] - cur[0] + 180) % 360 - 180) * k
            l = cur[1] + ((goal[1] - cur[1] + 180) % 360 - 180) * k
            yield t, r % 360, l % 360, sym
            t += 1 / fps
        cur = goal


# ----------------------------------------------------------------- drawing
GREEN, ORANGE, WHITE, GREY, DARK = (120, 220, 110), (60, 160, 255), (235, 235, 235), (120, 120, 120), (24, 22, 20)
RIGHT_COL, LEFT_COL = (110, 225, 130), (230, 230, 230)


def to_screen(p, w, mirror):
    return (int(w - p[0]), int(p[1])) if mirror else (int(p[0]), int(p[1]))


def draw_figure(img, pts, w, mirror, body=True, thick=6):
    """Stick figure from observer points; flags on the wrists."""
    rs, ls = to_screen(pts["r_shoulder"], w, mirror), to_screen(pts["l_shoulder"], w, mirror)
    if body:
        mid = ((rs[0] + ls[0]) // 2, (rs[1] + ls[1]) // 2)
        sw = max(10, abs(rs[0] - ls[0]))
        hip = (mid[0], mid[1] + int(sw * 1.4))
        cv2.circle(img, (mid[0], mid[1] - int(sw * 0.55)), int(sw * 0.33), WHITE, thick // 2, cv2.LINE_AA)
        cv2.line(img, rs, ls, WHITE, thick // 2, cv2.LINE_AA)
        cv2.line(img, mid, hip, WHITE, thick // 2, cv2.LINE_AA)
        for dx in (-1, 1):
            cv2.line(img, hip, (hip[0] + dx * int(sw * 0.5), hip[1] + int(sw * 1.1)), WHITE, thick // 2, cv2.LINE_AA)
    for side, col in (("r", RIGHT_COL), ("l", LEFT_COL)):
        s = to_screen(pts[f"{side}_shoulder"], w, mirror)
        wr = to_screen(pts[f"{side}_wrist"], w, mirror)
        e = pts.get(f"{side}_elbow")
        if e is not None:
            e = to_screen(e, w, mirror)
            cv2.line(img, s, e, col, thick, cv2.LINE_AA)
            cv2.line(img, e, wr, col, thick, cv2.LINE_AA)
        else:
            cv2.line(img, s, wr, col, thick, cv2.LINE_AA)
        f = max(6, thick * 2)
        cv2.rectangle(img, (wr[0] - f, wr[1] - f), (wr[0] + f, wr[1] + f), col, -1)


def text(img, s, org, scale=0.6, col=WHITE, th=1):
    cv2.putText(img, s, org, cv2.FONT_HERSHEY_SIMPLEX, scale, col, th, cv2.LINE_AA)


def draw_dial(img, center, radius, arms, mirror):
    cx, cy = center
    cv2.circle(img, center, radius, GREY, 1, cv2.LINE_AA)
    for i in range(8):
        vx, vy = vec_of(i * 45)
        if mirror:
            vx = -vx
        cv2.circle(img, (int(cx + vx * radius), int(cy + vy * radius)), 3, GREY, -1)
    for arm, col in zip(arms, (RIGHT_COL, LEFT_COL)):
        vx, vy = vec_of(arm["angle"])
        if mirror:
            vx = -vx
        c = col if arm["ok"] else ORANGE
        cv2.line(img, center, (int(cx + vx * radius), int(cy + vy * radius)), c, 4, cv2.LINE_AA)
    cv2.circle(img, center, 5, WHITE, -1)


def mini_card(img, sym, x, y, size, mirror):
    r, l = pose_angles(sym)
    pts = body_points(r, l, cx=size / 2, cy=size * 0.36, scale=size / 420)
    tile = np.full((size, size, 3), 36, np.uint8)
    draw_figure(tile, pts, size, mirror, thick=2)
    label = sym if len(sym) == 1 else {"REST": "rest", "NUM": "#", "CANCEL": "del"}[sym]
    text(tile, label, (6, size - 8), 0.55, GREEN, 2)
    img[y:y + size, x:x + size] = tile


def cheat_sheet(mirror=True, cols=8, size=96):
    syms = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ") + ["REST", "NUM", "CANCEL"]
    rows = math.ceil(len(syms) / cols)
    pad, top = 8, 46
    img = np.full((top + rows * (size + pad) + pad, cols * (size + pad) + pad, 3), 18, np.uint8)
    text(img, "Semaphore, as you see yourself on screen (green = your right arm)", (pad, 30), 0.55, WHITE)
    for i, s in enumerate(syms):
        mini_card(img, s, pad + (i % cols) * (size + pad), top + (i // cols) * (size + pad), size, mirror)
    return img


def render(view, arms, dec, t, mirror, mode, info):
    """view: BGR image already mirrored as wanted. Returns full window image."""
    h = view.shape[0]
    panel = np.full((h, 360, 3), DARK, np.uint8)
    text(panel, "FlagSight", (18, 36), 0.9, WHITE, 2)
    text(panel, f"{mode}   {'NUMBERS' if dec.numbers else 'LETTERS'}", (18, 62), 0.5, GREY)
    if arms:
        draw_dial(panel, (180, 175), 80, arms, mirror)
    else:
        text(panel, "no person found", (110, 180), 0.55, ORANGE)
    sym = dec.stable
    label = "-" if sym is None else (DIGITS[sym] if dec.numbers and sym in DIGITS else sym)
    prog = dec.progress(t)
    cv2.circle(panel, (180, 340), 52, (60, 60, 60), 6, cv2.LINE_AA)
    if prog > 0:
        cv2.ellipse(panel, (180, 340), (52, 52), -90, 0, 360 * prog, GREEN, 6, cv2.LINE_AA)
    scale = 1.8 if len(label) <= 2 else 0.8
    (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, scale, 3)
    text(panel, label, (180 - tw // 2, 340 + th // 2), scale, WHITE if sym else GREY, 3)
    if sym in SPECIAL:
        text(panel, SPECIAL[sym], (180 - 50, 412), 0.5, GREY)
    if dec.last_event:
        text(panel, f"typed: {dec.last_event}", (18, 445), 0.5, GREEN)
    y = 470
    for line in info:
        text(panel, line, (18, y), 0.45, GREY)
        y += 20
    hint = "H chart  P practice  C clear  BKSP del  M mirror  S save  Q quit"
    text(panel, hint[:34], (18, h - 32), 0.4, GREY)
    text(panel, hint[34:], (18, h - 14), 0.4, GREY)

    out = np.hstack([view, panel])
    bar = out[h - 56:h, :view.shape[1]]
    bar[:] = (bar * 0.35).astype(np.uint8)
    msg = dec.text[-38:] + ("_" if int(t * 2) % 2 else " ")
    text(out, msg, (16, h - 18), 1.0, WHITE, 2)
    return out


# ------------------------------------------------------------------- camera
POSE_IDS = {"r_shoulder": 12, "l_shoulder": 11, "r_elbow": 14, "l_elbow": 13,
            "r_wrist": 16, "l_wrist": 15}


def run(args):
    import mediapipe as mp

    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        raise SystemExit(f"Camera {args.camera} did not open. Check camera permission for Terminal, or try --camera 1.")
    pose = mp.solutions.pose.Pose(model_complexity=1, min_detection_confidence=0.5,
                                  min_tracking_confidence=0.5)
    dec, mirror, show_chart, practice = Decoder(), True, False, None
    chart = cheat_sheet()
    start = time.time()
    cv2.namedWindow("FlagSight")
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frame = cv2.resize(frame, (800, int(800 * frame.shape[0] / frame.shape[1])))
        h, w = frame.shape[:2]
        res = pose.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        t = time.time() - start
        arms, raw = None, None
        if res.pose_landmarks:
            lm = res.pose_landmarks.landmark
            pts = {k: (lm[i].x * w, lm[i].y * h) for k, i in POSE_IDS.items()}
            vis = {k: lm[i].visibility for k, i in POSE_IDS.items()}
            arms = arms_from_points(pts, vis)
            raw = classify(arms[0]["dir"], arms[1]["dir"])
        dec.feed(raw, t)
        view = cv2.flip(frame, 1) if mirror else frame.copy()
        if arms:
            draw_figure(view, {**pts}, w, mirror, body=False, thick=5)
        info = []
        if practice:
            done = dec.text.rstrip()
            word = practice
            typed = done.split(" ")[-1] if done else ""
            nxt = word[len(typed)] if typed == word[:len(typed)] and len(typed) < len(word) else None
            info = [f"practice: {word}"]
            if typed == word:
                info.append("well done! P = next word")
            elif nxt:
                info.append(f"next letter: {nxt}")
                mini_card(view, nxt, w - 130, 10, 120, mirror)
            else:
                info.append("oops: make the delete pose")
        if show_chart:
            ch = chart
            s = min(w / ch.shape[1], (h - 60) / ch.shape[0])
            small = cv2.resize(ch, (int(ch.shape[1] * s), int(ch.shape[0] * s)))
            view[:small.shape[0], :small.shape[1]] = small
        out = render(view, arms, dec, t, mirror, "camera", info)
        cv2.imshow("FlagSight", out)
        key = cv2.waitKey(1) & 0xFF
        if key in (ord("q"), 27):
            break
        if key == ord("h"):
            show_chart = not show_chart
        elif key == ord("m"):
            mirror = not mirror
        elif key == ord("c"):
            dec.text, dec.last_event = "", "cleared"
        elif key in (8, 127):
            dec.text = dec.text[:-1]
        elif key == ord("p"):
            words = [x for x in PRACTICE_WORDS if x != practice]
            practice = words[int(t * 1000) % len(words)]
            dec.text += "" if not dec.text or dec.text.endswith(" ") else " "
        elif key == ord("s"):
            cv2.imwrite(str(HERE / "flagsight.png"), out)
            dec.last_event = "saved flagsight.png"
        if args.seconds and t > args.seconds:
            break
    cap.release()
    cv2.destroyAllWindows()
    print(f"Message: {dec.text.strip()}")


def run_demo(args):
    dec, w, h = Decoder(), 800, 600
    steps = demo_script(args.message)
    for t, r, l, target in demo_frames(steps):
        pts = body_points(r, l, cx=400, cy=230, scale=1.3)
        arms = arms_from_points(pts)
        ev = dec.feed(classify(arms[0]["dir"], arms[1]["dir"]), t)
        if args.no_window:
            continue
        view = np.full((h, w, 3), 30, np.uint8)
        draw_figure(view, pts, w, True, thick=7)
        out = render(view, arms, dec, t, True, "demo", [f"spelling: {args.message}"])
        cv2.imshow("FlagSight", out)
        key = cv2.waitKey(33) & 0xFF
        if key in (ord("q"), 27):
            break
        if key == ord("s"):
            cv2.imwrite(str(HERE / "flagsight.png"), out)
    cv2.destroyAllWindows()
    print(f"Decoded: {dec.text.strip()}")
    return dec.text.strip()


# --------------------------------------------------------------------- test
def self_test():
    checks = []

    def check(name, cond):
        checks.append(cond)
        print(f"  {'ok ' if cond else 'FAIL'} {name}")

    print("FlagSight self-test")
    check("angles: down 0, observer-left 90, up 180",
          round(angle_of(0, 1)) == 0 and round(angle_of(-1, 0)) == 90 and round(angle_of(0, -1)) == 180)
    check("direction snaps to nearest of 8", direction(100)[0] == "W" and direction(350)[0] == "S"
          and direction(200)[0] == "N" and round(direction(100)[1]) == 10)
    letters = {v for v in TABLE.values() if len(v) == 1}
    check("table has all 26 letters", letters == set("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))
    check("table pairs are unique", len(TABLE) == len(set(TABLE.values())) == 29)
    check("famous poses: R arms level, U arms up-V, N arms down-V, A one arm low",
          classify("W", "E") == "R" and classify("NW", "NE") == "U"
          and classify("SW", "SE") == "N" and classify("S", "SW") == "A")
    ok = True
    for sym in TABLE.values():
        arms = arms_from_points(body_points(*pose_angles(sym)))
        ok &= classify(arms[0]["dir"], arms[1]["dir"]) == sym
    check("every symbol survives skeleton -> angles -> letter", ok)
    pts = body_points(*pose_angles("A"))
    pts["r_wrist"] = pts["r_shoulder"][0] - 10, pts["r_shoulder"][1] + 10
    check("bent or short arm is ignored", arms_from_points(pts)[0]["dir"] is None)
    vis = {k: 1.0 for k in POSE_IDS}
    vis["l_wrist"] = 0.1
    check("hidden wrist is ignored", arms_from_points(body_points(0, 0), vis)[1]["dir"] is None)

    d = Decoder()
    t, typed = 0.0, []
    for _ in range(40):
        typed.append(d.feed("A", t))
        t += 1 / 30
    check("hold types once, not every frame", d.text == "A" and sum(e is not None for e in typed) == 1)
    for sym, n in (("REST", 5), ("A", 30)):
        for _ in range(n):
            d.feed(sym, t)
            t += 1 / 30
    check("short rest between repeats gives AA, no space", d.text == "AA")
    d2 = Decoder()
    for sym in ["B", "C", "B", "C", "B", "C"] * 3:
        d2.feed(sym, t)
        t += 1 / 30
    check("flicker never types", d2.text == "")
    d3 = Decoder()
    for sym in ["H", "I", "REST", "NUM", "B", "K", "CANCEL", "J", "Z"]:
        for _ in range(30):
            d3.feed(sym, t)
            t += 1 / 30
    check("space, numbers, delete, back to letters", d3.text == "HI 2Z")
    check("mirror swaps sides only", mirror_dir("SW") == "SE" and mirror_dir("N") == "N")
    args = argparse.Namespace(message="HELLO WORLD 2026", no_window=True)
    check("animated demo decodes 'HELLO WORLD 2026'", run_demo(args) == "HELLO WORLD 2026")
    passed = sum(checks)
    print(f"{passed}/{len(checks)} checks passed")
    return passed == len(checks)


def main():
    p = argparse.ArgumentParser(description="Read flag semaphore from your arms.")
    p.add_argument("--demo", action="store_true", help="animated figure, no camera")
    p.add_argument("--message", default="HELLO WORLD 2026", help="text for --demo")
    p.add_argument("--no-window", action="store_true", help="--demo without a window")
    p.add_argument("--chart", action="store_true", help="save the cheat sheet as chart.png")
    p.add_argument("--camera", type=int, default=0)
    p.add_argument("--seconds", type=float, default=0)
    p.add_argument("--test", action="store_true")
    args = p.parse_args()
    if args.test:
        raise SystemExit(0 if self_test() else 1)
    if args.chart:
        cv2.imwrite(str(HERE / "chart.png"), cheat_sheet())
        print(f"Saved {HERE / 'chart.png'}")
    elif args.demo:
        run_demo(args)
    else:
        run(args)


if __name__ == "__main__":
    main()
