"""DitDah — Day 28: tap Morse code on the spacebar, watch it decode live,
and get a reply from a local AI played back as Morse beeps and light.
"""

import argparse
import json
import random
import threading
import time
import urllib.request
from collections import deque
from pathlib import Path

HERE = Path(__file__).resolve().parent

# ---------------------------------------------------------------- settings
START_WPM = 12          # starting speed guess; it adapts to your taps
PLAY_WPM = 15           # speed of the AI reply playback
TONE_HZ = 650           # beep pitch
ADAPT = 0.2             # how fast the dot length follows your tapping (0..1)
MIN_DOT, MAX_DOT = 0.04, 0.40   # seconds
TIMELINE_SECONDS = 8
MODEL = "qwen2.5:3b"
OLLAMA = "http://127.0.0.1:11434/api/chat"
SYSTEM = ("You are chatting through Morse code, which is slow. Reply in at most "
          "8 words. Use only English letters, numbers, spaces and . , ? ! "
          "No emoji, no markdown.")

MORSE = {
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.",
    "G": "--.", "H": "....", "I": "..", "J": ".---", "K": "-.-", "L": ".-..",
    "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.",
    "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-",
    "Y": "-.--", "Z": "--..",
    "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-",
    "5": ".....", "6": "-....", "7": "--...", "8": "---..", "9": "----.",
    ".": ".-.-.-", ",": "--..--", "?": "..--..", "!": "-.-.--", "/": "-..-.",
    "=": "-...-", "@": ".--.-.",
}
LETTER_OF = {v: k for k, v in MORSE.items()}
SOS = "...---..."   # sent as one long pattern, no gaps


def wpm_to_dot(wpm):
    """PARIS standard: 1 word = 50 dot units, so one dot = 1.2 / WPM seconds."""
    return 1.2 / wpm


def dot_to_wpm(dot):
    return 1.2 / dot


def encode(text):
    """Text -> Morse with spaces between letters and ' / ' between words."""
    words = []
    for word in text.upper().split():
        codes = [MORSE[c] for c in word if c in MORSE]
        if codes:
            words.append(" ".join(codes))
    return " / ".join(words)


def decode(code):
    words = []
    for word in code.strip().split("/"):
        words.append("".join(LETTER_OF.get(p, "SOS" if p == SOS else "?")
                             for p in word.split()))
    return " ".join(w for w in words if w)


def timings(text, dot):
    """Text -> list of (on?, seconds, letter_index) for playback."""
    out, letters = [], text.upper()
    for i, ch in enumerate(letters):
        if ch == " ":
            if out and not out[-1][0]:
                out[-1] = (False, 7 * dot, out[-1][2])
            continue
        code = MORSE.get(ch)
        if not code:
            continue
        for j, sym in enumerate(code):
            out.append((True, dot if sym == "." else 3 * dot, i))
            out.append((False, dot if j < len(code) - 1 else 3 * dot, i))
    return out


# ----------------------------------------------------------------- decoder
class Keyer:
    """Turns key down/up times into dots, dashes, letters and words.

    Rules, in dot units: dot = 1, dash = 3, gap inside a letter = 1,
    gap between letters = 3, gap between words = 7. The split points sit
    halfway: a press over 2 dots is a dash, a silence over 2 dots ends the
    letter, a silence over 5 dots ends the word.
    """

    def __init__(self, wpm=START_WPM, adapt=ADAPT):
        self.dot, self.adapt = wpm_to_dot(wpm), adapt
        self.down_at, self.up_at = None, None
        self.current = ""           # dots and dashes of the letter being typed
        self.text, self.code = "", ""
        self.lengths = deque(maxlen=16)   # recent press lengths
        self.marks = deque()        # (start, end, kind) for the timeline
        self.gaps = deque()         # (time, "letter" | "word")
        self.word_closed = True

    # -- key events
    def press(self, t):
        if self.down_at is not None:
            return
        self.tick(t)
        self.down_at = t

    def release(self, t):
        if self.down_at is None:
            return None
        length = t - self.down_at
        self.learn(length)
        sym = "-" if length > 2 * self.dot else "."
        self.current += sym
        self.marks.append((self.down_at, t, sym))
        self.down_at, self.up_at = None, t
        self.word_closed = False
        return sym

    def learn(self, length):
        """Update the dot length from recent presses.

        If the recent presses form two groups (short and long, at least 1.8x
        apart), dots are the short group and dashes the long group, so the dot
        length is read straight from them. Otherwise nudge it slowly.
        """
        self.lengths.append(length)
        ordered = sorted(self.lengths)
        if len(ordered) >= 2:
            i = max(range(len(ordered) - 1), key=lambda j: ordered[j + 1] / ordered[j])
            if ordered[i + 1] / ordered[i] >= 1.8:
                dots, dashes = ordered[:i + 1], ordered[i + 1:]
                guess = (sum(dots) + sum(d / 3 for d in dashes)) / len(ordered)
                self.dot = min(MAX_DOT, max(MIN_DOT, guess))
                return
        guess = length if length <= 2 * self.dot else length / 3
        self.dot += self.adapt * (guess - self.dot)
        self.dot = min(MAX_DOT, max(MIN_DOT, self.dot))

    def tick(self, t):
        """Call often: closes letters and words when the silence is long enough."""
        if self.down_at is not None or self.up_at is None:
            return None
        silence = t - self.up_at
        event = None
        if self.current and silence > 2 * self.dot:
            letter = LETTER_OF.get(self.current, "SOS" if self.current == SOS else "?")
            self.code += ("" if not self.code or self.code.endswith(" ") else " ") + self.current
            self.text += letter
            self.gaps.append((self.up_at + 2 * self.dot, "letter"))
            self.current, event = "", letter
        if not self.current and not self.word_closed and silence > 5 * self.dot:
            self.text += " "
            self.code += " / "
            self.gaps.append((self.up_at + 5 * self.dot, "word"))
            self.word_closed, event = True, " "
        return event

    # -- helpers
    def guess(self):
        return LETTER_OF.get(self.current, "")

    def candidates(self):
        return [k for k, v in MORSE.items() if v.startswith(self.current)] if self.current else []

    def backspace(self):
        if self.current:
            self.current = ""
        else:
            self.text = self.text.rstrip()[:-1]
            parts = self.code.rstrip(" /").split(" ")
            self.code = " ".join(parts[:-1])

    def clear(self):
        self.current, self.text, self.code = "", "", ""

    @property
    def wpm(self):
        return dot_to_wpm(self.dot)


def simulate(text, wpm, jitter=0.0, seed=1):
    """Fake a human tapping `text`. Returns [(time, 'down'|'up')]."""
    rng, dot, t, events = random.Random(seed), wpm_to_dot(wpm), 0.5, []

    def wobble(x):
        return x * (1 + rng.uniform(-jitter, jitter))

    for on, length, _ in timings(text, dot):
        if on:
            events.append((t, "down"))
            t += wobble(length)
            events.append((t, "up"))
        else:
            t += wobble(length)
    return events


def run_keyer(events, wpm=START_WPM, end_pad=3.0):
    k = Keyer(wpm)
    last = 0.0
    for t, kind in events:
        step = last
        while step < t:              # the app ticks ~60 times a second
            k.tick(step)
            step += 1 / 60
        (k.press if kind == "down" else k.release)(t)
        last = t
    k.tick(last + end_pad)
    return k


# --------------------------------------------------------------------- AI
def ask_ai(message, model):
    body = json.dumps({"model": model, "stream": False,
                       "messages": [{"role": "system", "content": SYSTEM},
                                    {"role": "user", "content": message}],
                       "options": {"temperature": 0.6, "num_predict": 40}}).encode()
    req = urllib.request.Request(OLLAMA, body, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            reply = json.loads(r.read())["message"]["content"]
    except urllib.error.HTTPError as e:
        return f"MODEL {model} NOT FOUND" if e.code == 404 else "AI ERROR"
    except OSError:
        return "OLLAMA IS NOT RUNNING"
    return clean_reply(reply)


def clean_reply(reply):
    text = "".join(c if c.upper() in MORSE or c == " " else " " for c in reply)
    words = " ".join(text.upper().split()).split()
    return " ".join(words[:10]) or "?"


# ------------------------------------------------------------------ window
BG, PANEL, WHITE, GREY, DIM = (16, 18, 22), (28, 31, 37), (235, 235, 235), (130, 135, 145), (60, 64, 72)
GREEN, AMBER, RED, BLUE = (110, 220, 140), (255, 190, 80), (240, 90, 90), (110, 170, 255)


class Beeper:
    def __init__(self, hz=TONE_HZ):
        self.sound = None
        try:
            import numpy as np
            import pygame
            pygame.mixer.init(44100, -16, 1, 256)
            n = int(44100 / hz) * 20
            wave = np.sin(2 * np.pi * hz * np.arange(n) / 44100) * 0.35 * 32767
            self.sound = pygame.sndarray.make_sound(wave.astype(np.int16))
        except Exception:
            self.sound = None
        self.on_now = False

    def on(self):
        if self.sound and not self.on_now:
            self.sound.play(-1)
        self.on_now = True

    def off(self):
        if self.sound and self.on_now:
            self.sound.stop()
        self.on_now = False


class Player:
    """Plays text as Morse: lamp + beep, revealing letters as they finish."""

    def __init__(self):
        self.text, self.plan, self.start = "", [], None

    def play(self, text, wpm, now):
        self.text, self.plan, self.start = text, timings(text, wpm_to_dot(wpm)), now

    def state(self, now):
        """-> (lamp on?, number of characters revealed, finished?)"""
        if self.start is None:
            return False, len(self.text), True
        t = now - self.start
        for on, length, idx in self.plan:
            if t < length:
                return on, idx, False
            t -= length
        self.start = None
        return False, len(self.text), True


def wrap(font, text, width):
    lines, line = [], ""
    for word in text.split(" "):
        test = (line + " " + word).strip()
        if font.size(test)[0] > width and line:
            lines.append(line)
            line = word
        else:
            line = test
    return lines + [line] if line else lines


def run_window(args):
    import pygame

    pygame.init()
    W, H = 1080, 660
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("DitDah — tap Morse on the spacebar")
    f_big = pygame.font.SysFont("menlo", 40, bold=True)
    f_mid = pygame.font.SysFont("menlo", 22)
    f_small = pygame.font.SysFont("menlo", 15)
    f_tiny = pygame.font.SysFont("menlo", 13)
    clock = pygame.time.Clock()
    beep, player = Beeper(), Player()
    keyer = Keyer(args.wpm)
    reply, reply_code, busy, use_ai = "", "", False, not args.no_ai
    status = "Hold SPACE: short = dot, long = dash. ENTER sends."
    demo = deque(simulate(args.demo_text, args.wpm, jitter=0.15)) if args.demo else None
    t0 = time.time()
    if demo:
        start = t0 + 0.5
        demo = deque((start + t, k) for t, k in demo)

    def send():
        nonlocal busy, reply, reply_code, status
        msg = keyer.text.strip()
        if not msg or busy:
            return
        if not use_ai:
            reply = msg
            reply_code = encode(reply)
            player.play(reply, PLAY_WPM, time.time())
            status = "Echo (AI off): playing your message back"
            return
        busy, status = True, f"Asking {args.model}..."

        def work():
            nonlocal busy, reply, reply_code, status
            r = ask_ai(msg, args.model)
            reply, reply_code = r, encode(r)
            player.play(r, PLAY_WPM, time.time())
            busy, status = False, "Reply in Morse: watch the lamp, listen to the beeps"
        threading.Thread(target=work, daemon=True).start()

    running = True
    while running:
        now = time.time()
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_SPACE and not ev.mod & pygame.KMOD_SHIFT:
                    keyer.press(now)
                    beep.on()
                elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    keyer.tick(now + 10)
                    send()
                elif ev.key == pygame.K_BACKSPACE:
                    keyer.backspace()
                elif ev.key == pygame.K_c:
                    keyer.clear()
                    reply = reply_code = ""
                elif ev.key == pygame.K_a:
                    use_ai = not use_ai
                    status = f"AI {'on' if use_ai else 'off (echo mode)'}"
                elif ev.key == pygame.K_s:
                    pygame.image.save(screen, str(HERE / "ditdah.png"))
                    status = "Saved ditdah.png"
                elif ev.key in (pygame.K_q, pygame.K_ESCAPE):
                    running = False
            elif ev.type == pygame.KEYUP and ev.key == pygame.K_SPACE:
                keyer.release(now)
                beep.off()
        while demo and demo[0][0] <= now:
            t, kind = demo.popleft()
            if kind == "down":
                keyer.press(t)
                beep.on()
            else:
                keyer.release(t)
                beep.off()
            if not demo:
                status = "Demo done. Press ENTER to send it, or tap your own."
        keyer.tick(now)
        lamp, shown, done = player.state(now)
        if keyer.down_at is None and (demo is None or not demo):
            (beep.on if lamp else beep.off)()
        if args.seconds and now - t0 > args.seconds:
            running = False

        # ---- draw
        screen.fill(BG)
        screen.blit(f_mid.render("DitDah", True, WHITE), (24, 18))
        info = f"{keyer.wpm:4.1f} WPM   dot {keyer.dot * 1000:3.0f} ms   dash > {2 * keyer.dot * 1000:3.0f} ms   AI {'on' if use_ai else 'off'}"
        screen.blit(f_small.render(info, True, GREY), (150, 24))

        # lamp
        pressed = keyer.down_at is not None
        col = AMBER if pressed else (BLUE if lamp else DIM)
        pygame.draw.circle(screen, col, (80, 120), 36)
        pygame.draw.circle(screen, WHITE if pressed or lamp else GREY, (80, 120), 36, 2)
        screen.blit(f_tiny.render("you" if pressed else ("AI" if lamp else "key"), True, BG if pressed or lamp else GREY), (66 if pressed else 70, 112))

        # current letter
        cur = keyer.current + ("_" if pressed else "")
        screen.blit(f_big.render(cur.replace(".", "·").replace("-", "—") or " ", True, WHITE), (150, 85))
        g = keyer.guess()
        screen.blit(f_mid.render(f"= {g}" if g else ("= ?" if keyer.current else ""), True, GREEN if g else RED), (150, 140))
        cands = keyer.candidates()
        if cands:
            screen.blit(f_tiny.render("could become: " + " ".join(cands[:18]), True, GREY), (230, 146))

        # hold meter: how long the key is held vs the dash threshold
        if pressed:
            held = now - keyer.down_at
            frac = min(1, held / (4 * keyer.dot))
            pygame.draw.rect(screen, DIM, (150, 180, 400, 8), border_radius=4)
            pygame.draw.rect(screen, GREEN if held > 2 * keyer.dot else WHITE, (150, 180, int(400 * frac), 8), border_radius=4)
            pygame.draw.line(screen, AMBER, (350, 176), (350, 192), 2)

        # timeline
        tl = pygame.Rect(24, 205, 730, 70)
        pygame.draw.rect(screen, PANEL, tl, border_radius=8)
        px = tl.w / TIMELINE_SECONDS
        x_of = lambda t: tl.right - (now - t) * px
        while keyer.marks and now - keyer.marks[0][1] > TIMELINE_SECONDS:
            keyer.marks.popleft()
        while keyer.gaps and now - keyer.gaps[0][0] > TIMELINE_SECONDS:
            keyer.gaps.popleft()
        for s, e, sym in keyer.marks:
            x1, x2 = max(tl.x, x_of(s)), x_of(e)
            if x2 > tl.x:
                pygame.draw.rect(screen, GREEN if sym == "-" else WHITE, (x1, tl.y + 22, max(2, x2 - x1), 26), border_radius=3)
        if pressed:
            x1 = max(tl.x, x_of(keyer.down_at))
            pygame.draw.rect(screen, AMBER, (x1, tl.y + 22, tl.right - x1, 26), border_radius=3)
        for t, kind in keyer.gaps:
            x = x_of(t)
            if x > tl.x:
                pygame.draw.line(screen, BLUE if kind == "letter" else RED, (x, tl.y + 8), (x, tl.bottom - 8), 2)
        screen.blit(f_tiny.render("last 8 s   white dot  green dash  blue | letter end  red | word end", True, GREY), (tl.x + 8, tl.bottom + 4))

        # your message
        y = 310
        screen.blit(f_small.render("YOU", True, GREY), (24, y))
        for i, line in enumerate(wrap(f_big, keyer.text + ("▌" if int(now * 2) % 2 else " "), 720)[-2:]):
            screen.blit(f_big.render(line, True, WHITE), (24, y + 20 + i * 46))
        for i, line in enumerate(wrap(f_tiny, keyer.code, 720)[-2:]):
            screen.blit(f_tiny.render(line, True, GREY), (24, y + 116 + i * 16))

        # reply
        y = 470
        screen.blit(f_small.render("AI REPLY" if use_ai else "ECHO", True, GREY), (24, y))
        if busy:
            screen.blit(f_mid.render("thinking" + "." * (int(now * 3) % 4), True, BLUE), (24, y + 22))
        elif reply:
            shown_text = reply[:shown]
            for i, line in enumerate(wrap(f_big, shown_text, 720)[:2]):
                screen.blit(f_big.render(line, True, BLUE), (24, y + 20 + i * 46))
            for i, line in enumerate(wrap(f_tiny, reply_code, 720)[:2]):
                screen.blit(f_tiny.render(line, True, GREY), (24, y + 116 + i * 16))

        # code table
        tx, ty = 780, 70
        pygame.draw.rect(screen, PANEL, (tx - 12, ty - 14, 300, 520), border_radius=8)
        for i, ch in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"):
            col_x = tx + (i // 18) * 145
            row_y = ty + (i % 18) * 27
            hot = ch in cands
            c = GREEN if hot else (WHITE if not keyer.current else DIM)
            screen.blit(f_small.render(ch, True, c), (col_x, row_y))
            screen.blit(f_small.render(MORSE[ch].replace(".", "·").replace("-", "—"), True, c if hot else GREY), (col_x + 24, row_y))

        screen.blit(f_tiny.render(status, True, AMBER), (24, H - 46))
        screen.blit(f_tiny.render("SPACE tap   ENTER send   BACKSPACE undo   C clear   A AI on/off   S save   Q quit", True, GREY), (24, H - 24))
        pygame.display.flip()
        clock.tick(120)
    beep.off()
    pygame.quit()
    print(f"You: {keyer.text.strip()}")
    if reply:
        print(f"Reply: {reply}")


# --------------------------------------------------------------------- test
def self_test():
    checks = []

    def check(name, cond):
        checks.append(bool(cond))
        print(f"  {'ok ' if cond else 'FAIL'} {name}")

    print("DitDah self-test")
    check("table: 26 letters, 10 digits, all codes unique",
          sum(k.isalpha() for k in MORSE) == 26 and sum(k.isdigit() for k in MORSE) == 10
          and len(set(MORSE.values())) == len(MORSE))
    check("encode SOS", encode("sos") == "... --- ...")
    check("encode and decode round trip", decode(encode("Hello World 2026")) == "HELLO WORLD 2026")
    check("PARIS timing: 20 WPM -> 60 ms dot", abs(wpm_to_dot(20) - 0.06) < 1e-9)
    plan = timings("PARIS ", 0.1)
    check("PARIS is exactly 50 dot units", round(sum(x[1] for x in plan) / 0.1) == 50)
    k = Keyer(12)
    k.press(0); s1 = k.release(0.08)
    k.press(0.2); s2 = k.release(0.5)
    check("short press = dot, long press = dash", (s1, s2) == (".", "-"))
    check("letter closes after a 3-dot silence", k.tick(0.5 + 0.35) == "A" and k.text == "A")
    k.tick(0.5 + 0.8)
    check("word space after a 7-dot silence", k.text == "A ")
    k2 = run_keyer(simulate("SOS HELLO", 12))
    check("perfect taps decode 'SOS HELLO'", k2.text.strip() == "SOS HELLO")
    k3 = run_keyer(simulate("THE QUICK BROWN FOX 73", 12, jitter=0.2, seed=7))
    check("sloppy human taps (±20%) still decode", k3.text.strip() == "THE QUICK BROWN FOX 73")
    k4 = run_keyer(simulate("PARIS PARIS PARIS", 22, jitter=0.1), wpm=10)
    check("adapts from 10 to a 22 WPM tapper", k4.text.strip() == "PARIS PARIS PARIS" and 18 < k4.wpm < 26)
    k5 = Keyer(12)
    for i in range(6):                     # six dots: not a letter
        k5.press(i * 0.2)
        k5.release(i * 0.2 + 0.08)
    k5.tick(13)
    check("unknown pattern becomes '?'", k5.text.strip().endswith("?"))
    k6 = Keyer(12)
    for t, kd in simulate("HI", 12):
        (k6.press if kd == "down" else k6.release)(t)
        k6.tick(t)
    k6.tick(99)
    k6.backspace()
    check("backspace removes the last letter", k6.text.rstrip() == "H")
    check("AI reply is cleaned for Morse", clean_reply("Hi there! 😊 **How** are you?") == "HI THERE! HOW ARE YOU?")
    p = Player()
    p.play("E", 20, 0.0)
    check("playback: lamp on for the first dot, then done",
          p.state(0.03)[0] is True and p.state(0.5)[2] is True)
    passed = sum(checks)
    print(f"{passed}/{len(checks)} checks passed")
    return passed == len(checks)


def main():
    ap = argparse.ArgumentParser(description="Tap Morse on the spacebar.")
    ap.add_argument("--wpm", type=float, default=START_WPM, help="starting speed guess")
    ap.add_argument("--no-ai", action="store_true", help="echo your message instead of asking the AI")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--demo", action="store_true", help="a fake tapper types the demo text")
    ap.add_argument("--demo-text", default="SOS HELLO")
    ap.add_argument("--encode", metavar="TEXT", help="print Morse for TEXT")
    ap.add_argument("--decode", metavar="CODE", help="print text for Morse like '... --- ...'")
    ap.add_argument("--seconds", type=float, default=0)
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()
    if args.test:
        raise SystemExit(0 if self_test() else 1)
    if args.encode:
        print(encode(args.encode))
    elif args.decode:
        print(decode(args.decode))
    else:
        run_window(args)


if __name__ == "__main__":
    main()
