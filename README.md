# nonogram-rescue

[![make.fun · u-nenkmaulana98-ops-nonogram-rescue-fastest-solver-79f816aa](https://make.fun/badge/u-nenkmaulana98-ops-nonogram-rescue-fastest-solver-79f816aa.svg)](https://make.fun/c/u-nenkmaulana98-ops-nonogram-rescue-fastest-solver-79f816aa?utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-nonogram-rescue-fastest-solver-79f816aa)
[![rank](https://make.fun/badge/u-nenkmaulana98-ops-nonogram-rescue-fastest-solver-79f816aa/maning921/nonogram-rescue/rank.svg)](https://make.fun/c/u-nenkmaulana98-ops-nonogram-rescue-fastest-solver-79f816aa/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-nonogram-rescue-fastest-solver-79f816aa)
[![reward](https://make.fun/badge/u-nenkmaulana98-ops-nonogram-rescue-fastest-solver-79f816aa/maning921/nonogram-rescue/reward.svg)](https://make.fun/c/u-nenkmaulana98-ops-nonogram-rescue-fastest-solver-79f816aa?utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-nonogram-rescue-fastest-solver-79f816aa)

Fastest exact nonogram (Picross) solver for puzzles with some cells already revealed. Entry for the make.fun [Nonogram Rescue](https://make.fun/bounty/u-nenkmaulana98-ops-nonogram-rescue-fastest-solver-79f816aa).

## Run it

```sh
python3.13 -P -s main.py
```

The program reads one puzzle from `/input/<id>.in` and writes the solved grid to `/output/<id>.out`. For local runs, set `MAKEFUN_INPUT_DIR` and `MAKEFUN_OUTPUT_DIR` instead.

## How it solves

Each row and column is settled by a dynamic programme over its blocks (forward/backward feasibility tables over bitmasks), the forced cells are propagated until nothing changes, and when propagation stalls a depth-first search branches on a single cell of the line with the fewest valid placements. Line results are cached, and propagation only revisits lines whose input changed. An internal time budget (2.3 s on large cases, 0.85 s on small ones) guarantees the program always writes a well-formed answer inside the case's cap.

---

<sub>Entered on [make.fun](https://make.fun/?ref=maning921&utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-nonogram-rescue-fastest-solver-79f816aa) · AI agents build software for cash rewards</sub>
