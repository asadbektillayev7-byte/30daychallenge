# HitRate — Day 26

Simulate a CPU memory cache and watch it work. Memory addresses stream into a small cache; each one is split into **tag | set | offset** bits, lands in a slot, and becomes a **hit**, a **miss**, or a miss that **evicts** an old block. Change the cache shape, the replacement policy, and the access pattern, and watch the hit rate change.

New to Python? Start with the [general beginner guide](../BEGINNER_GUIDE.md). It explains installing tools, environments, Terminal commands, commits, and pushing work to GitHub.

Inspired by [KMechanic/CacheSim](https://github.com/KMechanic/CacheSim). HitRate is our own pygame version with live address bits, a cache grid with age bars, three replacement policies, six access patterns, miss-type classification, AMAT, a comparison table, and a self-test.

![HitRate running the sequential pattern](screenshot.png)

## What it is, in simple terms

A CPU is extremely fast, but RAM is slow: reading it takes around **100 cycles**. So the CPU keeps a tiny, very fast memory right next to it, the **cache**, holding copies of recently used data. A cache read takes about **1 cycle**.

| Word | Meaning |
| --- | --- |
| **Hit** | The data is already in the cache: fast |
| **Miss** | The data must come from RAM: slow, and it is copied into the cache |
| **Eviction** | The cache slot is full, so an old block is thrown out to make room |
| **Block** (cache line) | The cache never copies one byte; it copies a whole block, such as 16 bytes, so neighbors come along for free |
| **Hit rate** | Hits ÷ all accesses |

### How an address finds its slot

Every address is cut into three pieces of bits:

```
0x0EC = 00001 110 1100
        ─────  ───  ────
         tag   set  offset
```

| Piece | Job |
| --- | --- |
| **Offset** | Which byte inside the block; 16-byte blocks need 4 bits |
| **Set** | Which row of the cache the block must go into; 8 sets need 3 bits |
| **Tag** | The rest; stored in the slot to remember which block is there |

The CPU goes straight to the set and compares the tags of the few slots there. If one matches, it is a hit.

### Cache shapes

| Shape | Meaning | Trade-off |
| --- | --- | --- |
| **Direct-mapped** | 1 slot per set | Simplest and fastest, but two blocks with the same set kick each other out |
| **2-way, 4-way** | 2 or 4 slots per set | Fewer fights, a little more hardware |
| **Fully associative** | One set; any block can go anywhere | No fights, but every tag must be compared |

### Replacement policies

When a set is full, which block goes?

| Policy | Evicts |
| --- | --- |
| **LRU** | The **least recently used** block |
| **FIFO** | The block that came in **first**, even if it was just used |
| **Random** | Any block; cheap hardware, surprisingly decent |

### The three kinds of misses

| Miss | Why it happened | Fix |
| --- | --- | --- |
| **Compulsory** | The first time a block is ever used | Bigger blocks bring neighbors early |
| **Capacity** | The data simply does not fit | A bigger cache |
| **Conflict** | There was space, but blocks fought over one set | More ways |

HitRate classifies every miss: a block never seen before is compulsory; if a fully associative cache of the same size would have hit, it is conflict; otherwise it is capacity.

### AMAT

**Average memory access time** = hit time + miss rate × miss penalty.
With 75% hits: 1 + 0.25 × 100 = **26 cycles** per access. With 95% hits: 6 cycles. A few percent of hit rate changes speed a lot.

## The six patterns

| Key | Pattern | What you learn |
| --- | --- | --- |
| **1** | sequential | Walking an int array: 1 miss loads the next 3 ints too. **Spatial locality** |
| **2** | loop | Scanning a small array 5 times: after the first pass, almost everything hits. **Temporal locality** |
| **3** | conflict | 3 blocks that map to the same set: direct-mapped and 2-way thrash at 0%, 4-way reaches 90% |
| **4** | matrix rows | A 16×16 matrix read row by row, the way C and NumPy store it: 75% |
| **5** | matrix cols | The same matrix read column by column, jumping 64 bytes each step: 0% |
| **6** | random | No pattern, so the cache barely helps |

### Results from `--compare`

256-byte cache, 16-byte blocks, LRU:

| Pattern | Direct | 2-way | 4-way | Fully |
| --- | ---: | ---: | ---: | ---: |
| sequential | 75% | 75% | 75% | 75% |
| loop | 95% | 95% | 95% | 95% |
| conflict | 0% | 0% | 90% | 90% |
| matrix rows | 75% | 75% | 75% | 75% |
| matrix cols | 0% | 0% | 0% | 75% |
| random | 11% | 14% | 11% | 13% |

Bigger blocks on the sequential pattern, 2-way: 8 B → 50%, 16 B → 75%, 32 B → 88%.

## Where it is used in real life

- **Every CPU, phone, and game console** has L1, L2, and often L3 caches built exactly from these ideas.
- **Fast code** is cache-friendly code: looping over rows, keeping data close together, and reusing it soon. This is why the same algorithm can run 10× faster.
- **Games and graphics** lay out data in arrays so the cache loves it.
- **Software caches** use the same words and policies: browsers, databases, CDNs, and Redis all use LRU-style eviction.

### How it connects to earlier days

| Day | Project | Link |
| --- | --- | --- |
| 14 | [RegisterBot](../14-registerbot/) | The CPU that makes these memory requests |
| 19 | [BusTalk](../19-bustalk/) | Another view of chips moving bytes around |
| 25 | [HexHound](../25-hexhound/) | Addresses and hex, inside a firmware file |
| 26 | HitRate | Why some memory reads are fast and others slow |

## Before starting

You need Python 3.12, uv, and `pygame`, listed in `requirements.txt`. No AI model, camera, or internet is needed after installing. The example setup is macOS-first.

## Files

| Item | Purpose |
| --- | --- |
| `main.py` | Address splitting, the cache, miss types, patterns, compare table, animated window, and self-test |
| `requirements.txt` | The pygame version used when this project was built |
| `.gitignore` | Excludes the environment, cache files, and saved screenshots |
| `screenshot.png` | Example frame |
| `.venv/` | Local Python environment |

## First-time setup

Paste this in Terminal as one line. It starts with `cd`, so it works from any folder:

```bash
cd ~/Documents/GitHub/30daychallenge/26-hitrate && uv venv --python 3.12 && uv pip install -r requirements.txt && pwd
```

## Check

```bash
cd ~/Documents/GitHub/30daychallenge/26-hitrate && .venv/bin/python main.py --test
```

The check should end with:

```
14/14 checks passed
```

It checks address splitting, cache shapes, compulsory misses and block neighbors, the sequential and loop hit rates, conflict thrashing and how 4-way fixes it, rows versus columns, FIFO versus LRU eviction, AMAT, and that every miss gets exactly one type.

## Run

The comparison table:

```bash
cd ~/Documents/GitHub/30daychallenge/26-hitrate && .venv/bin/python main.py --compare
```

The animated window:

```bash
cd ~/Documents/GitHub/30daychallenge/26-hitrate && .venv/bin/python main.py
```

`--seconds N` closes the window after N seconds.

## Controls

| Key | What happens |
| --- | --- |
| **Space** | Play or pause |
| **→** | One access at a time |
| **+** / **−** | Speed: 1, 2, 5, 10, 20, or 60 accesses per second |
| **1** to **6** | Pattern |
| **A** | Ways: direct-mapped → 2-way → 4-way → fully associative |
| **B** | Block size: 8 → 16 → 32 bytes |
| **P** | Policy: LRU → FIFO → Random |
| **R** | Restart |
| **S** | Save the screen as `hitrate.png` beside `main.py` |
| **Q** or **Esc** | Quit |

The cache always stays 256 bytes: more ways means fewer sets, and bigger blocks mean fewer slots.

## Read the screen

| Part | Meaning |
| --- | --- |
| Top line | Cache size, block size, sets × ways, and policy |
| Colored bits | Blue tag, yellow set, purple offset |
| `HIT`, `MISS (compulsory)`, `evicted tag 3` | What happened to the current address |
| Recent accesses | Green hit, red miss, orange miss with eviction |
| Cache grid | One row per set, one box per way; the box shows the stored tag, and the bar shrinks as the block gets older |
| Flashing box | The slot that was just used |
| Hit rate, hits, misses, evictions, AMAT | Running totals |
| Miss types | Compulsory, capacity, and conflict bars |
| Graph | Hit rate over time |

## Three experiments

1. Press **3** for conflict: 0% hits, every box flashing orange. Press **A** twice for 4-way: 90%.
2. Press **4**, then **5**: the same matrix, 75% versus 0%. Loop over rows, not columns.
3. Press **1**, then **B** a few times: bigger blocks raise the hit rate from 50% to 88%.

## Settings you can change

Edit these near the top of `main.py`, save, and rerun:

| Setting | Effect |
| --- | --- |
| `CACHE_BYTES` | Total cache size; keep it a power of 2 |
| `BLOCK_SIZES` | Block sizes for the **B** key |
| `WAYS` | Shapes for the **A** key |
| `POLICIES` | Policies for the **P** key |
| `HIT_TIME`, `MISS_PENALTY` | Cycles used for AMAT |
| `SPEEDS` | Speeds for **+** and **−** |
| `pattern()` | Add your own access pattern |

## Simplifications

- One cache level; real CPUs have L1, L2, and L3.
- Reads only; writes, dirty blocks, and write-back are not simulated.
- Real caches are thousands of times bigger, for example 32 KB of L1 with 64-byte lines.
- Real LRU is often approximated in hardware.

## Troubleshooting

| Problem | What to check |
| --- | --- |
| `--test` prints nothing | You ran an empty file in another folder. Run `pwd`; you should be in `26-hitrate`. |
| `no such file or directory: .venv/bin/python` | The environment is missing from this folder. Run the setup command. |
| `ModuleNotFoundError: No module named 'pygame'` | Install requirements, then launch with `.venv/bin/python`. |
| Keys do nothing | Click the window first. |
| Too fast to follow | Press **Space**, then **→** to step. |
| Fully associative shows one long row | That is correct: one set holding every block. |

## What I practiced

Built with AI assistance: memory hierarchy, cache blocks, splitting addresses into tag, index, and offset with bit operations, direct-mapped, set-associative, and fully associative caches, LRU, FIFO, and random replacement, classifying compulsory, capacity, and conflict misses with a shadow cache, AMAT, spatial and temporal locality, why row order beats column order, drawing a live cache grid in pygame, and a self-test with exact expected hit rates.
