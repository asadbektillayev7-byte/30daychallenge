# QuietEye — Day 29

An assistant you never type or talk to. Open your mouth wide for a moment, and QuietEye takes a photo, a local vision AI describes what it sees, a local language AI writes a short reply, and your Mac says it out loud. Show a cup, smile, look tired, or give a thumbs up, and it reacts.

New to Python? Start with the [general beginner guide](../BEGINNER_GUIDE.md). It explains installing tools, environments, Terminal commands, commits, and pushing work to GitHub.

Inspired by [KMechanic/SilentAssistant](https://github.com/KMechanic/SilentAssistant), from the BuildCored card by Sharpvex. QuietEye is our own version with a mouth-open trigger, four threaded stages joined by drop-oldest queues, a live panel with stage lights, timings, dropped frames, and the bottleneck, short-term memory of past exchanges, auto mode, model warm-up, a photo mode, and a self-test.

![QuietEye: the vision step is the bottleneck, and the reply is ready](screenshot.png)

## What it is, in simple terms

Think of a small team of four workers. Each does one job and passes the result to the next:

```
 📷 capture  ──▶  👀 vision  ──▶  🧠 think  ──▶  🔊 speak
 takes a photo    describes it    writes a reply   says it aloud
 (MediaPipe)      (moondream)     (qwen2.5:3b)     (macOS say)
```

Example: you hold up a lemonade bottle.

| Step | Output |
| --- | --- |
| **1. capture** | A photo of you |
| **2. vision** | "A young man holding a bottle of lemonade, wearing glasses." |
| **3. think** | "That lemonade looks refreshing! Enjoy your drink." |
| **4. speak** | You hear the reply |

### Asking without hands or voice

The camera follows your lips with MediaPipe Face Mesh and measures **lip gap ÷ mouth width**. Closed is about 0.05; a wide "AAH" is about 0.5. When it stays above **0.30** for **0.8 seconds**, QuietEye asks once. Close your mouth to ask again. Space also asks.

### The pipeline: the real lesson

Each worker runs in its **own thread**, so the camera never freezes while the AI thinks. Workers are joined by **queues that hold only one item**. If a new photo arrives while the vision AI is still busy, the **old photo is thrown away** and the newest one waits. The panel counts these as "dropped". This keeps the assistant answering about *now*, not about a photo from three minutes ago.

Every stage is timed. The slowest one is the **bottleneck**, shown in red: speeding up any other stage would not help much.

| QuietEye | In hardware |
| --- | --- |
| Capture | A sensor read at a fixed rate |
| Vision AI | A vision co-processor |
| Think | The main processor |
| Speak | A speaker driver |
| Queues | Buffers between chips |
| Dropping old photos | A buffer overflowing and keeping the newest data |

## Where it is used in real life

- **Accessibility:** assistants for people who cannot speak or type, and apps that describe surroundings for blind users.
- **Smart cameras and doorbells** that say "a person is holding a package".
- **Robots and self-driving cars** use the same sense → understand → decide → act pipeline, and engineers hunt for the bottleneck in the same way.
- **Video calls and streaming** drop old frames rather than fall behind.

### How it connects to earlier days

| Day | Project | Link |
| --- | --- | --- |
| 4 | [BlinkLock](../04-blinklock/) | MediaPipe face landmarks as a control |
| 13 | [DailyDebrief](../13-dailydebrief/) | Local Ollama text model |
| 21 | [WaveCast](../21-wavecast/) | Dropping and counting lost packets |
| 22 | [SketchNet](../22-sketchnet/) | Local vision AI reading a photo |
| 27 | [FlagSight](../27-flagsight/) | Talking to the computer with your body |
| 28 | [DitDah](../28-ditdah/) | AI reply played back; also asks Ollama in a background thread |
| 29 | QuietEye | All of it chained into one pipeline |

## Before starting

You need:

- Python 3.12, uv, and the packages in `requirements.txt`, pinned so nothing has to be compiled
- a webcam
- **Ollama** with **moondream** and **qwen2.5:3b**

Speaking uses the `say` command built into macOS. The example setup is macOS-first.

### Speed on a small Mac

Everything runs on your own computer. On an Intel MacBook Air with 8 GB of memory:

| Step | Time |
| --- | --- |
| The first question, which loads both models | 2–3 minutes |
| Vision with **moondream** | about 15 s warm; up to 90 s when memory is tight |
| Reply with qwen2.5:3b | about 15–40 s |
| Vision with the larger **qwen2.5vl:3b** | over 5 minutes here, so it is not the default |

QuietEye starts loading both models the moment it opens. Closing heavy apps such as Chrome helps.

## Files

| Item | Purpose |
| --- | --- |
| `main.py` | Mouth trigger, Ollama calls, the four-stage pipeline, panel drawing, photo mode, and self-test |
| `requirements.txt` | Exact package versions |
| `.gitignore` | Excludes the environment, cache files, and saved screenshots |
| `screenshot.png` | A real run |
| `.venv/` | Local Python environment |

## First-time setup

Paste this in Terminal as one line. It starts with `cd`, so it works from any folder:

```bash
cd ~/Documents/GitHub/30daychallenge/29-quieteye && uv venv --python 3.12 && uv pip install -r requirements.txt && pwd
```

Download the models once, if you do not have them:

```bash
ollama pull moondream && ollama pull qwen2.5:3b
```

## Check

```bash
cd ~/Documents/GitHub/30daychallenge/29-quieteye && .venv/bin/python main.py --test
```

The check should end with:

```
15/15 checks passed
```

It checks the mouth ratio, the trigger (fires once, re-arms, ignores short blips), scene change, the drop-oldest queue, the photo sent to the AI, the prompt with memory, cleaning replies, and the pipeline with fake AI stages: all four stages in order, timings, memory, dropped frames when vision is slow, the bottleneck, and that an error is shown without stopping anything. It does not need a camera or Ollama.

## Run

Start Ollama first:

```bash
open -a Ollama
```

Then QuietEye:

```bash
cd ~/Documents/GitHub/30daychallenge/29-quieteye && .venv/bin/python main.py
```

Run the pipeline once on a photo, without a camera; it prints each stage's time:

```bash
cd ~/Documents/GitHub/30daychallenge/29-quieteye && .venv/bin/python main.py --image ~/Documents/GitHub/30daychallenge/27-flagsight/screenshot.png
```

| Option | What it does |
| --- | --- |
| `--auto` | Also ask by itself every 20 s when the picture has changed |
| `--no-speak` | Print replies instead of speaking |
| `--vision qwen2.5vl:3b` | Another vision model |
| `--model qwen2.5:0.5b` | Another reply model; faster but less sensible |
| `--image PATH` | Run once on a photo |
| `--camera 1` | Another camera |
| `--seconds N` | Close after N seconds |
| `--test` | Run the checks |

### Things to try

- Smile widely, then ask.
- Hold a cup, phone, book, or fruit up to the camera.
- Rest your head on your hand as if tired.
- Give a thumbs up.
- Ask twice in a row: it remembers the last 3 exchanges.

## Controls

| Key | What happens |
| --- | --- |
| Mouth wide open, 0.8 s | Ask |
| **Space** | Ask |
| **A** | Auto mode on or off |
| **M** | Voice on or off |
| **S** | Save the screen as `quieteye.png` beside `main.py` |
| **Q** or **Esc** | Quit |

## Read the screen

| Part | Meaning |
| --- | --- |
| Green dots on the lips | The four points used to measure the mouth |
| Mouth bar | How open your mouth is; past the orange line counts as open |
| Green ring | Fills while you hold your mouth open |
| Stage lights | Grey waiting, orange working, green done, red error |
| Times and bars | Last time per stage; the bar shows the average, red for the bottleneck |
| `dropped N` | Photos thrown away because that stage was still busy |
| `end to end` | From photo to the end of speaking |
| SEES | The vision AI's description |
| SAYS | The reply you hear |
| Red text at the bottom | The last error, such as Ollama not running |

## Settings you can change

Edit these near the top of `main.py`, save, and rerun:

| Setting | Effect |
| --- | --- |
| `VISION_MODEL`, `CHAT_MODEL` | Ollama models |
| `VISION_PROMPT`, `SYSTEM` | What the AIs are told to do |
| `MOUTH_OPEN`, `HOLD` | How wide and how long to ask |
| `AUTO_EVERY`, `CHANGE` | Auto mode timing and how much the picture must change |
| `HISTORY` | Exchanges remembered |
| `IMAGE_SIZE` | Photo size sent to the vision AI |
| `VOICE_RATE` | Speaking speed |

## Troubleshooting

| Problem | What to check |
| --- | --- |
| `Failed to build sentencepiece` | Install with `-r requirements.txt`, which pins versions that need no compiling. |
| `Camera 0 did not open` | Allow camera access for Terminal in System Settings → Privacy & Security → Camera, or try `--camera 1`. |
| `no face` | Face the camera with more light. |
| Mouth trigger never fires | Open wider, like "AAH", and hold until the ring fills; or lower `MOUTH_OPEN`. |
| It fires while talking | Raise `MOUTH_OPEN` or `HOLD`. |
| `Ollama is not running` | Run `open -a Ollama`. |
| `model ... is not downloaded` | Run the `ollama pull` command shown. |
| `took too long` | The first run loads the models; ask again. Close heavy apps. |
| Very slow | Normal on a small Mac; watch the bottleneck. Do not use qwen2.5vl:3b on 8 GB. |
| No voice | Check the volume, or press **M** in case the voice is off. |

## What I practiced

Built with AI assistance: MediaPipe Face Mesh landmarks, measuring mouth opening as a ratio, a hold-to-trigger state machine, sending webcam photos to a local vision model as base64 JPEG, chaining a vision model and a language model, short-term conversation memory, speaking with macOS `say`, running stages in threads joined by size-one queues that drop old work, timing each stage and finding the bottleneck, keeping the camera loop responsive, handling errors without stopping the pipeline, warming up models, measuring real speed on a small laptop and choosing models to fit, and testing the pipeline with fake AI stages.
