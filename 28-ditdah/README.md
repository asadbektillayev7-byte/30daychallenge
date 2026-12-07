# DitDah — Day 28

Tap Morse code on the spacebar and watch it decode live. Short presses are dots, long presses are dashes, and pauses split letters and words. DitDah learns your tapping speed, draws every tap on a timeline, and lets you send the message to a local AI, whose reply comes back **in Morse**: a blinking lamp and beeps.

New to Python? Start with the [general beginner guide](../BEGINNER_GUIDE.md). It explains installing tools, environments, Terminal commands, commits, and pushing work to GitHub.

Inspired by [KMechanic/MorseDecoder](https://github.com/KMechanic/MorseDecoder), from the BuildCored card by Sharpvex. DitDah is our own pygame version: the keypress is read inside its own window, so no Accessibility permission is needed. It adds speed learning from two groups of taps, a live timeline, a hold meter, a code table that shows possible letters, beeps, a Morse playback lamp, an echo mode, a demo tapper, and a self-test.

![DitDah after the demo, playing SOS HELLO back](screenshot.png)

## What it is, in simple terms

**Morse code** spells letters with two signals:

| Signal | Name | How to tap it |
| --- | --- | --- |
| `·` | dot, "dit" | A quick tap |
| `—` | dash, "dah" | Hold about 3 times longer |

For example, **A** is `·—`, **E** is `·`, **T** is `—`, and **SOS** is `··· ——— ···`. Common letters have short codes, so E and T are a single signal.

### Timing is everything

Everything is measured in **dot units**:

| Thing | Length | DitDah decides |
| --- | --- | --- |
| Dot | 1 | A press shorter than 2 dots is a dot |
| Dash | 3 | A press longer than 2 dots is a dash |
| Gap inside a letter | 1 | Keep adding to the letter |
| Gap between letters | 3 | Silence over 2 dots ends the letter |
| Gap between words | 7 | Silence over 5 dots adds a space |

The split points sit halfway between the ideal values, so slightly sloppy tapping still works.

### Learning your speed

Speed is measured in **words per minute** (WPM) with the standard word "PARIS", which is exactly 50 dot units, so one dot = 1.2 ÷ WPM seconds. At 12 WPM a dot is 100 ms.

DitDah keeps your last 16 presses. If they form two groups, short and long, the short group is your dots and the long group your dashes, and the dot length is read straight from them. So it follows you whether you tap at 6 WPM or 25 WPM. The very first letter or two can be wrong if you are much faster or slower than the starting guess; `--wpm` changes the guess.

### This is how serial data works

Reading Morse by pulse length is the same idea as electronics reading **serial** signals: a UART measures how long a wire is high or low, at a set speed called the baud rate, to get bits.

| Morse | Serial (UART) |
| --- | --- |
| Key down | Line high |
| Dot or dash, by length | Bit, by timing |
| Letter gap | End of a byte |
| WPM | Baud rate |

## Where it is used in real life

- **Amateur radio** operators send Morse around the world with very little power.
- **Ships and aircraft** used it for SOS; aircraft radio beacons still identify themselves in Morse.
- **Accessibility:** people who cannot speak or type can use one switch, a blink, or a sip-and-puff tube to send Morse; phone keyboards have a Morse mode.
- **The same timing idea** reads infrared remote controls, serial ports, and barcodes.

### How it connects to earlier days

| Day | Project | Link |
| --- | --- | --- |
| 7 | [KeyboardOscilloscope](../07-keyboardoscilloscope/) | Key presses drawn as a signal |
| 19 | [BusTalk](../19-bustalk/) | Bits on a wire with timing rules |
| 21 | [WaveCast](../21-wavecast/) | Sending a signal and framing it |
| 24 | [PinPoint](../24-pinpoint/) | The same local Ollama model |
| 27 | [FlagSight](../27-flagsight/) | Another old way to spell messages, with arms instead of beeps |
| 28 | DitDah | Messages from timing alone |

## Before starting

You need Python 3.12, uv, `pygame`, and `numpy`, listed in `requirements.txt`. For AI replies you need **Ollama** with **qwen2.5:3b**; without it, use `--no-ai` and DitDah plays your own message back. The example setup is macOS-first.

## Files

| Item | Purpose |
| --- | --- |
| `main.py` | Morse table, encoder and decoder, the keyer that reads timing, speed learning, AI reply, playback, window, and self-test |
| `requirements.txt` | Package versions used when this project was built |
| `.gitignore` | Excludes the environment, cache files, and saved screenshots |
| `screenshot.png` | Example frame |
| `.venv/` | Local Python environment |

## First-time setup

Paste this in Terminal as one line. It starts with `cd`, so it works from any folder:

```bash
cd ~/Documents/GitHub/30daychallenge/28-ditdah && uv venv --python 3.12 && uv pip install -r requirements.txt && pwd
```

Download the model once, if you do not have it:

```bash
ollama pull qwen2.5:3b
```

## Check

```bash
cd ~/Documents/GitHub/30daychallenge/28-ditdah && .venv/bin/python main.py --test
```

The check should end with:

```
15/15 checks passed
```

It checks the code table, encoding and decoding, PARIS timing, dot and dash by press length, letter and word gaps, perfect taps, sloppy taps with ±20% timing errors, learning a much faster tapper, unknown patterns, backspace, cleaning AI replies, and playback timing. It does not need Ollama, a keyboard, or speakers.

## Run

Start Ollama first:

```bash
open -a Ollama
```

Then tap:

```bash
cd ~/Documents/GitHub/30daychallenge/28-ditdah && .venv/bin/python main.py
```

Click the window first so it gets the keys.

| Command | What it does |
| --- | --- |
| `.venv/bin/python main.py` | Tap and chat with the AI |
| `.venv/bin/python main.py --no-ai` | Echo mode: your message is played back in Morse |
| `.venv/bin/python main.py --demo` | A fake tapper sends `SOS HELLO` with human-like timing |
| `.venv/bin/python main.py --demo --demo-text "CQ DE ORCA"` | Demo with your own text |
| `.venv/bin/python main.py --wpm 6` | Start with a slower speed guess |
| `.venv/bin/python main.py --encode "hello world"` | Print Morse in Terminal |
| `.venv/bin/python main.py --decode ".... .. / - .... . .-. ."` | Print text in Terminal |
| `.venv/bin/python main.py --model qwen2.5:0.5b` | Another Ollama model |

## Controls

| Key | What happens |
| --- | --- |
| **Space** | Hold to send: short = dot, long = dash; you hear a beep |
| **Enter** | Send the message to the AI, or echo it |
| **Backspace** | Cancel the letter being typed, or delete the last letter |
| **C** | Clear everything |
| **A** | AI on or off |
| **S** | Save the screen as `ditdah.png` beside `main.py` |
| **Q** or **Esc** | Quit |

### How to tap a letter

Take **A**, `·—`: tap quickly, then right away hold a bit longer, then let go and wait about half a second. If you pause too long between the dot and the dash, you get **E** and **T** instead. Easy first words: **SOS**, **HI** (`···· ··`), **TEA** (`— · ·—`).

## Read the screen

| Part | Meaning |
| --- | --- |
| Top line | Your speed in WPM, the dot length, and the dash threshold |
| Lamp | Orange while you hold space; blue while the reply plays |
| Big `·—` | The letter you are typing, and `= A` for what it is so far |
| `could become:` | Letters that start with what you typed |
| Hold meter | Fills while you hold; past the orange mark the press counts as a dash and turns green |
| Timeline | Last 8 seconds: white dots, green dashes, blue lines for letter ends, red lines for word ends |
| YOU | Decoded text, with the Morse under it |
| AI REPLY / ECHO | The reply appears letter by letter as the Morse plays |
| Code table | Every letter and digit; while you type, possible letters light up green |

## Settings you can change

Edit these near the top of `main.py`, save, and rerun:

| Setting | Effect |
| --- | --- |
| `START_WPM` | Starting speed guess |
| `PLAY_WPM` | Speed of the reply playback |
| `TONE_HZ` | Beep pitch |
| `ADAPT` | How quickly speed follows you when all recent taps look alike |
| `MIN_DOT`, `MAX_DOT` | Limits for the dot length |
| `TIMELINE_SECONDS` | Timeline length |
| `MODEL`, `SYSTEM` | Ollama model and its instructions |
| `MORSE` | The code table; punctuation such as `?` and `!` is included |

## Troubleshooting

| Problem | What to check |
| --- | --- |
| Nothing happens on Space | Click the DitDah window first. |
| Letters split, like `E T` instead of `A` | Pause less inside a letter. |
| Letters join together | Pause a little longer between letters. |
| Every press is a dot or every press is a dash | Make dashes clearly longer, about 3×; watch the hold meter. |
| First letter wrong | Normal while it learns your speed; try `--wpm 6` if you tap slowly. |
| `?` appears | That pattern is not a letter; Backspace removes it. |
| `OLLAMA IS NOT RUNNING` plays back | Run `open -a Ollama`, or press **A** for echo mode. |
| `MODEL ... NOT FOUND` | Run `ollama pull qwen2.5:3b`. |
| No beep | Check the volume; everything else still works. |

## What I practiced

Built with AI assistance: Morse code and its timing rules in dot units, PARIS and words per minute, reading key-down and key-up times in pygame, telling dots from dashes and gaps by length, learning speed by splitting recent presses into two groups, a keyer state machine for letters and words, generating a beep with numpy, scheduling Morse playback for a lamp and sound, asking Ollama in a background thread so the window does not freeze, cleaning AI text so it can be sent as Morse, simulating a human tapper with random timing errors, and a self-test that decodes those taps.
