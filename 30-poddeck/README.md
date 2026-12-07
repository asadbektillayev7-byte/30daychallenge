# PodDeck — Day 30

The finale: one home screen for the whole 30-day challenge. PodDeck finds every project in this repo, shows each one as a tile with what it needs and whether its tests pass, opens any project in its own Terminal window with one key, runs **every** self-test with another, and keeps an eye on the machine: CPU, memory, and Ollama.

A group of orcas is called a **pod**. This is the pod's deck.

New to Python? Start with the [general beginner guide](../BEGINNER_GUIDE.md). It explains installing tools, environments, Terminal commands, commits, and pushing work to GitHub.

Inspired by the BuildCored **OrcaOS** card by Abdulatif ([Botirsherov/OrcaOS](https://github.com/Botirsherov/OrcaOS)): combine the best of 30 days into one personal OS. PodDeck is our own version: instead of rewriting the projects into one program, it **discovers** them, launches each one in its own environment, and checks their health, so every project keeps working on its own and the deck grows by itself.

![PodDeck: all 30 days, 14 of 14 tests passing](screenshot.png)

## What it is, in simple terms

Thirty days made thirty folders, each with its own environment, packages, and commands. Remembering `cd ~/Documents/GitHub/30daychallenge/22-sketchnet && .venv/bin/python main.py --demo` for every project is hard. PodDeck is a **home screen**, like a phone's:

| Part | What it does |
| --- | --- |
| **Tiles** | One per day: name, needs (`cam`, `mic`, `ai`), colored category dots, and status: `ready`, `needs setup`, or the last test score such as `14/14` |
| **Launch** | Enter opens a new Terminal window that goes to the project folder and runs it with that project's own `.venv` |
| **Test all** | A runs every project's `--test` one by one, in the background; tiles turn green or red |
| **Detail panel** | The description, the exact commands PodDeck will run, and the last lines of the last test |
| **Machine monitor** | CPU and RAM bars, and whether Ollama is running with which models |
| **Progress** | Days shipped, read from the `Day N:` commit messages, and total lines of Python |

### How it finds the projects

Nothing is typed in by hand except the category tags:

1. Every folder named like `NN-name` with a `main.py` is a project.
2. The name and description come from the table in the main [README](../README.md).
3. Searching `main.py` for `"--test"` and `"--demo"` tells PodDeck which buttons the project has.
4. A `.venv/bin/python` file means it is set up; `requirements.txt` means PodDeck can set it up.

So a new project appears on the deck as soon as its folder and README row exist. That is how this very project became the 30th tile.

### How it launches a project

macOS opens any file ending in `.command` in a new Terminal window. PodDeck writes a tiny script like this into `.launch/` and opens it:

```zsh
#!/bin/zsh
cd /Users/you/Documents/GitHub/30daychallenge/26-hitrate && .venv/bin/python main.py
```

This needs no special permission, works for window apps and Terminal chats alike, and keeps every project in its own environment, so their different package versions never clash.

### How it tests everything

For each project with a self-test, PodDeck runs `.venv/bin/python main.py --test` in the background, with a 3-minute limit and windows switched off. It reads the `N/M checks passed` line and the exit code, and saves the results in `.poddeck.json` so they are still there next time.

## Where it is used in real life

- **Phone home screens and macOS Launchpad:** one place to start everything.
- **Developer portals** at large companies list every service with its owner, docs, and a health check, exactly like the tiles.
- **CI dashboards** run every project's tests and show green or red.
- **Monorepos and package managers** discover projects by folder layout instead of a hand-written list.

### How it connects to earlier days

It connects to all of them. A few in particular:

| Day | Project | Link |
| --- | --- | --- |
| 10 | [TerminalBrain](../10-terminalbrain/) | Running commands and reading their output |
| 13 | [DailyDebrief](../13-dailydebrief/) | Reading git history |
| 20 | [SenseDeck](../20-sensedeck/) | The CPU and memory monitor |
| 24 | [PinPoint](../24-pinpoint/) | Checking whether Ollama is running |
| 29 | [QuietEye](../29-quieteye/) | Background threads keeping a window responsive |
| 1–29 | Every project | Each one's `--test` is now part of one health check |

## The 30 days

| Days | Theme |
| --- | --- |
| 1–5 | Camera control with MediaPipe: head, hands, blinks, face |
| 6–7, 9, 11, 15–16 | Sound: breathing, tones, speech to text, synthesis, spectrum, echo |
| 8, 10, 13 | Local AI helpers with Ollama |
| 12, 18 | Vision models: YOLO objects and MiDaS depth |
| 14, 17, 19, 21, 26 | Hardware ideas in software: CPU, PWM, I2C, UDP packets, cache |
| 20, 22–25 | Engineering tools: sensor logger, circuit reader, color tracker, datasheet search, firmware sniffer |
| 27–29 | Talking to computers without a keyboard: semaphore, Morse, faces |
| 30 | PodDeck: all of it in one place |

## Before starting

You need Python 3.12, uv, `pygame`, and `psutil`, listed in `requirements.txt`. The other projects need their own setup; PodDeck can run it for you with **U**. Launching uses macOS Terminal.

## Files

| Item | Purpose |
| --- | --- |
| `main.py` | Discovery, tests, launching, machine monitor, the deck window, terminal report, and self-test |
| `requirements.txt` | Package versions used when this project was built |
| `.gitignore` | Excludes the environment, cache files, saved results, launch scripts, and saved screenshots |
| `screenshot.png` | The deck with all tests run |
| `.poddeck.json` | Saved test results, made automatically |
| `.launch/` | The `.command` scripts PodDeck opens, made automatically |
| `.venv/` | Local Python environment |

## First-time setup

Paste this in Terminal as one line. It starts with `cd`, so it works from any folder:

```bash
cd ~/Documents/GitHub/30daychallenge/30-poddeck && uv venv --python 3.12 && uv pip install -r requirements.txt && pwd
```

## Check

```bash
cd ~/Documents/GitHub/30daychallenge/30-poddeck && .venv/bin/python main.py --test
```

The check should end with:

```
13/13 checks passed
```

It builds a fake repo in a temporary folder and checks reading the README table, finding flags, discovering only real project folders, tags and needs, noticing a missing `.venv`, running a project's test with its own Python, writing the launch script, saving results, reading `N/M checks passed`, the commands for each action, filters, moving on the grid, and counting results after testing everything.

## Run

The home screen:

```bash
cd ~/Documents/GitHub/30daychallenge/30-poddeck && .venv/bin/python main.py
```

Every self-test, as a report in Terminal:

```bash
cd ~/Documents/GitHub/30daychallenge/30-poddeck && .venv/bin/python main.py --check-all
```

The list, with saved results and no tests run:

```bash
cd ~/Documents/GitHub/30daychallenge/30-poddeck && .venv/bin/python main.py --list
```

Example report:

```
 ✓ Day 26  HitRate                14/14        Animated CPU cache simulator with hits, misses, ...
 ✓ Day 27  FlagSight              14/14        Webcam flag semaphore reader: arm poses become ...
 ✓ Day 28  DitDah                 15/15        Spacebar Morse key with live decoding and AI ...
 ✓ Day 29  QuietEye               15/15        Hands-free assistant: camera, vision AI, reply, ...
 ✓ Day 30  PodDeck                13/13        One home screen for all 30 projects: launch, ...

30/30 days shipped · 9,954 lines · tests 14 pass, 0 fail of 14
```

## Controls

| Key | What happens |
| --- | --- |
| **Arrows** or **click** | Pick a tile; double-click runs it |
| **Enter** | Run the project in a new Terminal window |
| **D** | Run its demo, if it has one |
| **T** | Test this project |
| **A** | Test every project shown |
| **U** | Set up the project: make `.venv` and install `requirements.txt` |
| **R** | Open its README |
| **F** | Open its folder in Finder |
| **0** to **5**, or **Tab** | Filter: all, camera, audio, ai, hardware, tools |
| **S** | Save the screen as `poddeck.png` beside `main.py` |
| **Q** or **Esc** | Quit |

## Read the screen

| Part | Meaning |
| --- | --- |
| Green bar | Days shipped out of 30 |
| `tests N pass of M` | Results of the last test run; red if any failed |
| CPU, RAM | Live use of your Mac; red above 85% |
| `Ollama on · 4 models` | The local AI server and its models; gray means off |
| Chips | Category filter; the lit one is active |
| Top right of a tile | What the project needs: `cam`, `mic`, `ai` |
| Dots | Categories: blue camera, orange audio, purple ai, teal hardware, gray tools |
| Bottom right of a tile | `ready`, `needs setup`, `queued`, `testing...`, or the score: green pass, red fail |
| Detail panel | Description, the exact commands, and the last test's output |

## Settings you can change

Edit these near the top of `main.py`, save, and rerun:

| Setting | Effect |
| --- | --- |
| `TAGS` | Categories of each day |
| `NEEDS` | What each day needs |
| `FILTERS` | Filter chips and their order |
| `TEST_TIMEOUT` | Longest a single self-test may run |
| `REPO` | The challenge folder; the environment variable `PODDECK_REPO` also sets it |

## Troubleshooting

| Problem | What to check |
| --- | --- |
| A tile says `needs setup` | Press **U**; it opens Terminal and installs that project. Older projects without `requirements.txt` open their README for the setup line. |
| Enter does nothing | The project needs setup, or check the message at the bottom. |
| A project crashes in its Terminal window | Read the error there; most need a camera, microphone, or Ollama. |
| A test says `exit 1` or `timed out` | Press **T** again; read the output in the detail panel, or run the test command yourself. |
| `Ollama off` | Run `open -a Ollama`. |
| A new project is missing | It needs a `NN-name` folder with `main.py`; add a row to the main README for its name and description. |
| Keys do nothing | Click the PodDeck window first. |

## What I practiced

Built with AI assistance: discovering projects from folder names and a README table with regular expressions, reading features out of source code, running other programs as subprocesses with their own environments, timeouts and exit codes, parsing test output, saving state as JSON, opening new Terminal windows with `.command` scripts, a background test queue with threads and a lock, system monitoring with psutil, checking a local HTTP service, reading git history, a grid user interface with keyboard, mouse, filters, and a detail panel in pygame, testing everything against a temporary fake repo, and bringing 30 days of projects together in one place.
