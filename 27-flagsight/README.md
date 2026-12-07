# FlagSight — Day 27

Talk to your computer with your arms. FlagSight watches you through the webcam, finds your shoulders and wrists, and reads **flag semaphore**: the old signalling alphabet where each pair of arm directions is a letter. Hold a pose for a moment and the letter is typed on screen.

New to Python? Start with the [general beginner guide](../BEGINNER_GUIDE.md). It explains installing tools, environments, Terminal commands, commits, and pushing work to GitHub.

Inspired by the BuildCored **SignalFlags** project card by Asteria ([Asteria267/signalFlags](https://github.com/Asteria267/signalFlags)). The original trains machine-learning models on hand landmarks; FlagSight is our own version that reads the **whole arm** with MediaPipe Pose and decodes the real semaphore table with geometry, so it needs no training. It adds hold-to-type, double letters, space, numbers, delete, a cheat sheet, a practice mode, an animated demo, and a self-test.

![FlagSight demo spelling HELLO WORLD](screenshot.png)

## What it is, in simple terms

**Semaphore** is how ships and soldiers spelled messages across a distance before radios: a person holds two flags, and each arm points in one of **8 directions**:

```
        N  (up)
   NW         NE
 W   ── you ──   E
   SW         SE
        S  (down)
```

Two arms × 8 directions give enough pairs for 26 letters and a few signals. For example: both arms level is **R**, both arms up in a V is **U**, both arms down in a V is **N**, and one arm down with the other low and out is **A**.

FlagSight reads it in four steps:

| Step | What happens |
| --- | --- |
| **1. Find the body** | MediaPipe Pose finds 33 body points in each camera frame; FlagSight uses the shoulders, elbows, and wrists |
| **2. Measure each arm** | The angle from shoulder to wrist, from 0° (down) all the way around |
| **3. Snap to a direction** | The angle is rounded to the nearest of the 8 directions, 45° apart; an arm more than 30° off, bent, or hidden is ignored |
| **4. Look up the letter** | The pair of directions is found in the semaphore table |

### Typing, not flickering

A camera sees about 30 frames a second, and while your arms move between letters they pass through other letters. So:

- The last **7 frames vote**, which removes one-frame jitter.
- A pose must be held for **0.6 seconds**; the ring around the letter fills up while you hold.
- A letter is typed **once**. To type it again, as in the **LL** of HELLO, drop your arms for a moment and come back.

### Special poses

| Pose | Meaning |
| --- | --- |
| Both arms down, held | Space |
| **#** (one arm up, the other high on the other side) | Numbers mode: A–I become 1–9, K becomes 0 |
| **J** | Back to letters |
| **del** (one arm high, the other low on the other side) | Delete the last character |

Press **H** in the app, or run `--chart`, to see all the poses.

## Where it is used in real life

- **Navies** still use semaphore between ships when radio must stay silent; scouts and sailing schools teach it.
- **Fitness apps** use the same pose tracking to count squats and check form.
- **Games and smart TVs** use body gestures as controls.
- **Sign-language research** and **physiotherapy** measure arm and hand angles the same way.
- **Robots** copy human arm movements from camera pose tracking.

### How it connects to earlier days

| Day | Project | Link |
| --- | --- | --- |
| 1–5 | [RockLook](../01-rocklook/) to [FaceEQ](../05-faceeq/) | MediaPipe for hands and faces; today it tracks the whole body |
| 2 | [AirCanvas](../02-aircanvas/) | Gestures as input |
| 23 | [HueHunter](../23-huehunter/) | Tracking something in a camera frame and smoothing noisy positions |
| 27 | FlagSight | Turning body positions into text |

## Before starting

You need Python 3.12, uv, and the packages in `requirements.txt`: MediaPipe, OpenCV, and NumPy. You need a webcam for live mode; the demo, chart, and check work without one. No internet is needed after installing. The example setup is macOS-first.

## Files

| Item | Purpose |
| --- | --- |
| `main.py` | Pose tracking, angles, the semaphore table, decoder, drawing, demo, practice mode, and self-test |
| `requirements.txt` | Exact package versions; they are pinned so nothing has to be compiled |
| `.gitignore` | Excludes the environment, cache files, and saved screenshots |
| `screenshot.png` | Demo frame |
| `chart.png` | Cheat sheet of every pose, made by `--chart` |
| `.venv/` | Local Python environment |

## First-time setup

Paste this in Terminal as one line. It starts with `cd`, so it works from any folder:

```bash
cd ~/Documents/GitHub/30daychallenge/27-flagsight && uv venv --python 3.12 && uv pip install -r requirements.txt && pwd
```

## Check

```bash
cd ~/Documents/GitHub/30daychallenge/27-flagsight && .venv/bin/python main.py --test
```

The check should end with:

```
14/14 checks passed
```

It checks angles and direction snapping, that the table has all 26 letters with no duplicates, famous poses, every pose going through skeleton → angles → letter, ignoring bent arms and hidden wrists, typing once per hold, double letters, ignoring flicker, space, numbers, delete, and that the animated demo decodes `HELLO WORLD 2026`.

## Run

The animated demo, with no camera:

```bash
cd ~/Documents/GitHub/30daychallenge/27-flagsight && .venv/bin/python main.py --demo
```

Live with your webcam:

```bash
cd ~/Documents/GitHub/30daychallenge/27-flagsight && .venv/bin/python main.py
```

Stand back until your head, both shoulders, and both hands are in view. Start with **R**, **U**, and **N**.

Save the cheat sheet:

```bash
cd ~/Documents/GitHub/30daychallenge/27-flagsight && .venv/bin/python main.py --chart
```

## Options

| Option | What it does |
| --- | --- |
| `--demo` | Animated stick figure spells a message |
| `--message "SOS 112"` | Text for the demo; numbers use the # pose automatically |
| `--no-window` | Run the demo without a window and print the result |
| `--chart` | Save `chart.png` |
| `--camera 1` | Another camera |
| `--seconds N` | Close the camera window after N seconds |
| `--test` | Run the checks |

## Controls

| Key | What happens |
| --- | --- |
| **H** | Show or hide the pose chart |
| **P** | Practice: a word appears with a picture of the next pose |
| **C** | Clear the text |
| **Backspace** | Delete the last character |
| **M** | Mirror on or off |
| **S** | Save the screen as `flagsight.png` beside `main.py` |
| **Q** or **Esc** | Quit |

## Read the screen

| Part | Meaning |
| --- | --- |
| Green arm | Your **right** arm; white is your left |
| Flags | Squares on your wrists |
| Dial | Both arm directions; an orange line means that arm is not being read |
| Big letter | The pose FlagSight sees now |
| Ring | Fills while you hold; full means typed |
| `typed:` | The last thing typed |
| `LETTERS` / `NUMBERS` | The current mode |
| Bottom bar | Your message |

The chart is drawn **as you see yourself on screen**, in the mirror view. Semaphore books draw it as someone facing you sees it, so their pictures look flipped left to right.

## Settings you can change

Edit these near the top of `main.py`, save, and rerun:

| Setting | Effect |
| --- | --- |
| `HOLD` | Seconds to hold a pose before it is typed |
| `SMOOTH` | Frames that vote on the current pose |
| `MIN_VIS` | How sure MediaPipe must be that it sees a shoulder or wrist |
| `MIN_ARM` | How straight an arm must be |
| `MAX_OFF` | Degrees an arm may be off a direction |
| `PRACTICE_WORDS` | Words for practice mode |

## Troubleshooting

| Problem | What to check |
| --- | --- |
| `Failed to build sentencepiece` ... `cmake: command not found` | A newer helper package has no ready-made download for your Mac. Install with `-r requirements.txt`, which pins versions that do. |
| `Camera 0 did not open` | Allow camera access for Terminal in System Settings → Privacy & Security → Camera, or try `--camera 1`. |
| `no person found` | Step back and turn on more light; your shoulders must be in view. |
| An arm line is orange | Straighten that arm and point it at one of the 8 directions; keep your hand in the frame. |
| Wrong letter | Look at the dial; aim for the dots. Compare with the chart (**H**). |
| A letter types twice | Drop your arms only when you want a repeat; raise `HOLD`. |
| Double letters do not type | Drop both arms briefly between them. |
| Too slow | Lower `HOLD`. |

## What I practiced

Built with AI assistance: whole-body pose tracking with MediaPipe Pose, converting landmarks to pixels, measuring angles with `atan2`, snapping angles to 8 directions, building the semaphore table from its circles with frozensets, rejecting bent arms and low-visibility points, smoothing with majority votes, a hold-to-type state machine with repeats, space, numbers, and delete, mirror versus observer views, drawing stick figures, dials, and progress rings with OpenCV, generating an animated demo by interpolating angles, a practice mode, pinning dependencies to avoid source builds, and a self-test that runs the whole demo through the decoder.
