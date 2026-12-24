#!/usr/bin/env python3
"""Nonogram Rescue: fastest solver with given cells.

Reads one puzzle from /input/<id>.in (or $MAKEFUN_INPUT_DIR) and writes
the solved grid to /output/<id>.out (or $MAKEFUN_OUTPUT_DIR).

Method: every row and column is settled by a dynamic programme over its
blocks (forward/backward feasibility tables), the forced cells are
propagated until nothing changes, and when propagation stalls a
depth-first search branches on a single cell of the line with the
fewest valid placements. Line results are cached, so a line is only
ever solved once per distinct state, and propagation only revisits
lines whose input changed.
"""

import os
import sys
import time
from collections import deque
from functools import lru_cache

sys.setrecursionlimit(10000)

START = time.monotonic()

# Time budget in seconds, chosen from the case id (see the kit manifest):
# the large cases (f01-f06, f08, p1-practice) get 2.6 s, the rest 1 s.
LARGE_IDS = {"f01", "f02", "f03", "f04", "f05", "f06", "f08", "p1-practice"}
BUDGET = 2.3


class Timeout(Exception):
    """Raised when the internal time budget runs out."""


# ---------------------------------------------------------------------------
# One line: forward/backward feasibility tables over its blocks.
# ---------------------------------------------------------------------------

@lru_cache(maxsize=None)
def _line_tables(blocks, filled, empty, n):
    """Return (f, g) feasibility tables for one line.

    blocks: tuple of run lengths (empty tuple = no filled cells).
    filled: bitmask of cells known filled (bit c = cell c).
    empty: bitmask of cells known empty.
    n: line length.

    f[i][p] is true when the first i blocks fit inside [0, p) covering
    every known-filled cell there; g[i][p] is true when the last i
    blocks fit inside [p, n) covering every known-filled cell there.
    """
    k = len(blocks)
    f = [[False] * (n + 1) for _ in range(k + 1)]
    for p in range(n + 1):
        f[0][p] = (filled & ((1 << p) - 1)) == 0
    for i in range(1, k + 1):
        b = blocks[i - 1]
        fi = f[i]
        fim1 = f[i - 1]
        span = (1 << b) - 1
        for p in range(1, n + 1):
            # Case A: cell p-1 is empty, so the first i blocks fit in [0, p-1).
            if fi[p - 1] and not (filled >> (p - 1)) & 1:
                fi[p] = True
                continue
            # Case B: block i ends at p, occupying [p-b, p).
            if p >= b:
                s = p - b
                if ((empty >> s) & span) == 0 \
                        and (s == 0 or not (filled >> (s - 1)) & 1) \
                        and fim1[s - 1 if s > 0 else 0]:
                    fi[p] = True

    g = [[False] * (n + 1) for _ in range(k + 1)]
    for p in range(n + 1):
        g[0][p] = ((filled >> p) & ((1 << (n - p)) - 1)) == 0
    for i in range(1, k + 1):
        b = blocks[k - i]
        gi = g[i]
        gim1 = g[i - 1]
        span = (1 << b) - 1
        for p in range(n - 1, -1, -1):
            # Case A: cell p is empty, so the last i blocks fit in [p+1, n).
            if gi[p + 1] and not (filled >> p) & 1:
                gi[p] = True
                continue
            # Case B: the first of the last i blocks starts at p.
            if p + b <= n:
                if ((empty >> p) & span) == 0 \
                        and (p + b == n or not (filled >> (p + b)) & 1) \
                        and gim1[p + b + 1 if p + b < n else n]:
                    gi[p] = True

    return f, g


@lru_cache(maxsize=None)
def _solve_line(blocks, filled, empty, n):
    """Settle one line.

    Returns (new_filled, new_empty) with every forced cell added, or
    None when no placement of the blocks is consistent with the known
    cells.
    """
    k = len(blocks)
    f, g = _line_tables(blocks, filled, empty, n)
    if not f[k][n]:
        return None
    full = (1 << n) - 1
    # Cells that can be filled: the union of every valid block start's span.
    can_fill = 0
    for j in range(k):
        b = blocks[j]
        span = (1 << b) - 1
        fj = f[j]
        gj = g[k - j - 1]
        for s in range(0, n - b + 1):
            if ((empty >> s) & span) == 0 \
                    and (s == 0 or not (filled >> (s - 1)) & 1) \
                    and (s + b == n or not (filled >> (s + b)) & 1) \
                    and fj[s - 1 if s > 0 else 0] \
                    and gj[s + b + 1 if s + b < n else n]:
                can_fill |= span << s
    # Cells that can be empty: some split of the blocks leaves the cell out.
    can_empty = 0
    for c in range(n):
        if (filled >> c) & 1:
            continue
        for j in range(k + 1):
            if f[j][c] and g[k - j][c + 1]:
                can_empty |= 1 << c
                break
    new_filled = filled | (full & ~can_empty)
    new_empty = empty | (full & ~can_fill)
    if new_filled & new_empty:
        return None
    return (new_filled, new_empty)


@lru_cache(maxsize=None)
def _count_placements(blocks, filled, empty, n):
    """Number of valid placements of the blocks, capped at 64."""
    cap = 64
    k = len(blocks)
    cnt = [[0] * (n + 1) for _ in range(k + 1)]
    for p in range(n + 1):
        cnt[0][p] = 1 if (filled & ((1 << p) - 1)) == 0 else 0
    for i in range(1, k + 1):
        b = blocks[i - 1]
        span = (1 << b) - 1
        for p in range(1, n + 1):
            total = 0
            if not (filled >> (p - 1)) & 1:
                total += cnt[i][p - 1]
            if p >= b:
                s = p - b
                if ((empty >> s) & span) == 0 \
                        and (s == 0 or not (filled >> (s - 1)) & 1):
                    total += cnt[i - 1][s - 1 if s > 0 else 0]
            cnt[i][p] = total if total < cap else cap
    return cnt[k][n]


# ---------------------------------------------------------------------------
# Whole grid: propagation + search.
# ---------------------------------------------------------------------------

class Solver:
    def __init__(self, R, C, row_clues, col_clues, givens, deadline):
        self.R = R
        self.C = C
        self.row_clues = row_clues
        self.col_clues = col_clues
        self.deadline = deadline
        self.tick = [0]
        self.full_row = (1 << C) - 1
        self.full_col = (1 << R) - 1
        self.rf = [0] * R
        self.re = [0] * R
        self.cf = [0] * C
        self.ce = [0] * C
        for i in range(R):
            for c in range(C):
                ch = givens[i][c]
                if ch == '#':
                    self.rf[i] |= 1 << c
                    self.cf[c] |= 1 << i
                elif ch == '.':
                    self.re[i] |= 1 << c
                    self.ce[c] |= 1 << i
        # Best-effort grid, refreshed once after the first propagation,
        # so a timeout still writes a well-formed answer.
        self.best = [row[:] for row in givens]

    def _check_time(self):
        self.tick[0] += 1
        if self.tick[0] & 255 == 0 and time.monotonic() > self.deadline:
            raise Timeout()

    def propagate(self, rf, re_, cf, ce, seed_rows=None, seed_cols=None):
        """Run constraint propagation to a fixpoint.

        The four mask lists are mutated in place. Only the seeded lines
        are solved first; a line is revisited only when one of its
        cells changes. Returns False on contradiction, True otherwise.
        """
        R, C = self.R, self.C
        dq = deque()
        inq_r = [False] * R
        inq_c = [False] * C
        if seed_rows is None:
            seed_rows = range(R)
        if seed_cols is None:
            seed_cols = range(C)
        for i in seed_rows:
            dq.append((0, i))
            inq_r[i] = True
        for j in seed_cols:
            dq.append((1, j))
            inq_c[j] = True
        while dq:
            self._check_time()
            kind, idx = dq.popleft()
            if kind == 0:
                inq_r[idx] = False
                res = _solve_line(self.row_clues[idx], rf[idx], re_[idx], C)
                if res is None:
                    return False
                nf, ne = res
                if nf == rf[idx] and ne == re_[idx]:
                    continue
                new_f = nf & ~rf[idx]
                new_e = ne & ~re_[idx]
                rf[idx] = nf
                re_[idx] = ne
                m = new_f | new_e
                while m:
                    bit = m & (-m)
                    c = bit.bit_length() - 1
                    m ^= bit
                    if bit & new_f:
                        cf[c] |= 1 << idx
                    else:
                        ce[c] |= 1 << idx
                    if not inq_c[c]:
                        inq_c[c] = True
                        dq.append((1, c))
            else:
                inq_c[idx] = False
                res = _solve_line(self.col_clues[idx], cf[idx], ce[idx], R)
                if res is None:
                    return False
                nf, ne = res
                if nf == cf[idx] and ne == ce[idx]:
                    continue
                new_f = nf & ~cf[idx]
                new_e = ne & ~ce[idx]
                cf[idx] = nf
                ce[idx] = ne
                m = new_f | new_e
                while m:
                    bit = m & (-m)
                    r = bit.bit_length() - 1
                    m ^= bit
                    if bit & new_f:
                        rf[r] |= 1 << idx
                    else:
                        re_[r] |= 1 << idx
                    if not inq_r[r]:
                        inq_r[r] = True
                        dq.append((0, r))
        return True

    def solved(self, rf, re_):
        return all((rf[i] | re_[i]) == self.full_row for i in range(self.R))

    def grid_of(self, rf):
        return [''.join('#' if (rf[i] >> c) & 1 else '.'
                        for c in range(self.C)) for i in range(self.R)]

    def _refresh_best(self, rf, re_):
        for i in range(self.R):
            row = self.best[i]
            for c in range(self.C):
                if (rf[i] >> c) & 1:
                    row[c] = '#'
                elif (re_[i] >> c) & 1:
                    row[c] = '.'

    def search(self, rf, re_, cf, ce):
        """Depth-first search on a single cell. Returns the solved grid."""
        self._check_time()
        if self.solved(rf, re_):
            return self.grid_of(rf)
        R, C = self.R, self.C
        # Branch on a cell of the undecided line with the fewest valid
        # placements (placement counts are cached, so this is cheap).
        best = None
        for i in range(R):
            if (rf[i] | re_[i]) != self.full_row:
                cnt = _count_placements(self.row_clues[i], rf[i], re_[i], C)
                if best is None or cnt < best[0]:
                    best = (cnt, 0, i)
        for j in range(C):
            if (cf[j] | ce[j]) != self.full_col:
                cnt = _count_placements(self.col_clues[j], cf[j], ce[j], R)
                if best is None or cnt < best[0]:
                    best = (cnt, 1, j)
        if best is None:
            return self.grid_of(rf)
        _, kind, idx = best
        if kind == 0:
            unknown = self.full_row ^ (rf[idx] | re_[idx])
            c = (unknown & (-unknown)).bit_length() - 1
            cell = (idx, c)
        else:
            unknown = self.full_col ^ (cf[idx] | ce[idx])
            r = (unknown & (-unknown)).bit_length() - 1
            cell = (r, idx)
        i, c = cell
        for value in (1, 0):  # filled first, then empty
            rf2 = rf[:]
            re2 = re_[:]
            cf2 = cf[:]
            ce2 = ce[:]
            if value:
                rf2[i] |= 1 << c
                cf2[c] |= 1 << i
            else:
                re2[i] |= 1 << c
                ce2[c] |= 1 << i
            if not self.propagate(rf2, re2, cf2, ce2,
                                  seed_rows=[i], seed_cols=[c]):
                continue
            res = self.search(rf2, re2, cf2, ce2)
            if res is not None:
                return res
        return None

    def solve(self):
        if not self.propagate(self.rf, self.re, self.cf, self.ce):
            return None
        self._refresh_best(self.rf, self.re)
        return self.search(self.rf, self.re, self.cf, self.ce)


# ---------------------------------------------------------------------------
# Entry point: file in, file out.
# ---------------------------------------------------------------------------

def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    names = sorted(n for n in os.listdir(in_dir) if n.endswith(".in"))
    if not names:
        return 1
    name = names[0]
    case_id = name[:-3]
    budget = 2.3 if case_id in LARGE_IDS or case_id not in (
        "f07", "f09", "f10", "ex1-brief", "ex2-brief", "ex3-one-cell") else 0.85
    deadline = START + budget
    with open(os.path.join(in_dir, name), "r") as fh:
        lines = fh.read().splitlines()
    first = lines[0].split()
    R, C = int(first[0]), int(first[1])
    pos = 1
    row_clues = []
    for _ in range(R):
        parts = lines[pos].split()
        pos += 1
        row_clues.append(tuple(int(x) for x in parts) if parts != ["0"] else ())
    col_clues = []
    for _ in range(C):
        parts = lines[pos].split()
        pos += 1
        col_clues.append(tuple(int(x) for x in parts) if parts != ["0"] else ())
    givens = []
    for _ in range(R):
        row = lines[pos].rstrip() if pos < len(lines) else ""
        pos += 1
        if len(row) < C:
            row = row + "?" * (C - len(row))
        givens.append(list(row[:C]))
    solver = Solver(R, C, row_clues, col_clues, givens, deadline)
    try:
        grid = solver.solve()
    except Timeout:
        grid = None
    if grid is None:
        # Best effort: forced cells so far, unknowns as empty.
        grid = [''.join(ch if ch in "#." else '.' for ch in row)
                for row in solver.best]
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, case_id + ".out"), "w") as fh:
        for row in grid:
            fh.write(row + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
