"""How the offline Docs sync scales with the document: CPU seconds per phase, by size.

    python tools/doc_bench.py                         # 100, 500 and 2,000 blocks
    python tools/doc_bench.py --sizes 300 3000 --repeats 3

A document of n blocks (prose of three runs, a heading every 25, list items, a small
table every 50) is built in `doc_world`, adopted (`fuzz_docs.bootstrap`), its file
edited in three paragraphs, and synced back (`fuzz_docs.sync_once`); then a second sync
of the settled file must write nothing. One line per size:

    bootstrap  the adopt: a read, a named range per block, the settle's read
    read       `doc_world.read_ir`: `documents.get` and `doc_ir.from_document`
    plan       `doc_merge.plan` of the three-paragraph edit (production alone)
    sync       the whole sync of that edit: read, plan, write, settle
    noop       the second sync, which must plan 0 requests
    requests   what the plan of the edit asks, and what the no-op sync sent

`plan` is all production code; the other phases also pay for the reference world
(`doc_world`), which is the instrument's cost and bounds how large a document the fuzz
can draw. This is the offline counterpart of `docs_bench`, which times the live calls.

Times are `time.process_time` (this process's CPU, not the wall clock) and the minimum
of `--repeats`, each on a fresh world: the minimum is the only robust statistic on a
machine doing something else. Measure two versions **interleaved** in one sitting.
"""

from __future__ import annotations

import argparse
import copy
import random
import sys
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .. import doc_merge
from ..doc_ir import Block, Ir
from . import doc_world
from . import fuzz_docs

WORDS = ("the quick brown fox jumps over a lazy dog while measuring documents "
         "carefully").split()


def document(n: int) -> list[Block]:
    """n blocks, the same ones for the same n."""
    rng = random.Random(1)
    blocks: list[Block] = []
    for i in range(n):
        text = " ".join(rng.choice(WORDS) for _ in range(rng.randint(8, 60))) + f" #{i}"
        if i % 25 == 0:
            blocks.append(fuzz_docs._h(f"Section {i}"))
        elif i % 25 in (5, 6, 7):
            blocks.append(fuzz_docs._i(text[:40] + f" {i}", 0))
        elif i % 50 == 20:
            blocks.append(fuzz_docs._t([[f"a{i}", "b"], ["1", "2"], ["3", "4"]]))
        else:
            blocks.append({"kind": "paragraph", "runs": [
                {"text": text[:20]}, {"text": "bold bit", "bold": True},
                {"text": text[20:]}]})
    return blocks


@dataclass(frozen=True, kw_only=True)
class Edited:
    """A world adopted from `document(n)`, its base, and the file with three paragraphs
    edited (the second, the middle and the last), whose keys are `keys`."""
    world: doc_world.World
    base: Ir
    ours: Ir
    keys: list[str]


def prepared(n: int) -> Edited:
    """`document(n)` adopted and its file edited, untimed (the test's way in)."""
    world = doc_world.build([{"blocks": document(n)}], "bench")
    return edited(world, fuzz_docs.bootstrap(world))


def edited(world: doc_world.World, ir: Ir) -> Edited:
    base, ours = copy.deepcopy(ir), copy.deepcopy(ir)
    prose = [b for b in ours["blocks"] if b["kind"] == "paragraph"]
    keys: list[str] = []
    for block in (prose[1], prose[len(prose) // 2], prose[-1]):
        runs = block.get("runs", [])
        runs[0]["text"] = "EDITED " + runs[0]["text"]
        keys.append(block.get("key", ""))
    return Edited(world=world, base=base, ours=ours, keys=keys)


@dataclass(frozen=True, kw_only=True)
class Row:
    """One size's minimum CPU seconds per phase, and the request counts."""
    blocks: int
    bootstrap: float
    read: float
    plan: float
    sync: float
    noop: float
    planned: int
    noop_requests: int


def timed(clock: Callable[[], float], work: Callable[[], None]) -> float:
    start = clock()
    work()
    return clock() - start


def once(n: int, clock: Callable[[], float]) -> Row:
    """Every phase once, on a fresh world."""
    world = doc_world.build([{"blocks": document(n)}], "bench")
    adopt: list[Ir] = []
    t_boot = timed(clock, lambda: adopt.append(fuzz_docs.bootstrap(world)))
    job = edited(world, adopt[0])
    read: list[Ir] = []
    t_read = timed(clock, lambda: read.append(doc_world.read_ir(world, job.ours, job.base)))
    plans: list[doc_merge.Plan] = []
    t_plan = timed(clock, lambda: plans.append(doc_merge.plan(
        copy.deepcopy(job.base), copy.deepcopy(job.ours), read[0])))
    live: list[Ir] = []
    t_sync = timed(clock, lambda: live.append(
        fuzz_docs.sync_once(world, job.ours, job.base, Counter())[1]))
    sent: list[int] = []
    t_noop = timed(clock, lambda: sent.append(fuzz_docs.sync_once(
        world, copy.deepcopy(live[0]), copy.deepcopy(live[0]), Counter())[0]["requests"]))
    return Row(blocks=n, bootstrap=t_boot, read=t_read, plan=t_plan, sync=t_sync,
               noop=t_noop, planned=len(plans[0].requests) + len(plans[0].structure),
               noop_requests=sent[0])


def bench(n: int, repeats: int, clock: Callable[[], float]) -> Row:
    rows = [once(n, clock) for _ in range(max(1, repeats))]
    return Row(blocks=n, bootstrap=min(r.bootstrap for r in rows),
               read=min(r.read for r in rows), plan=min(r.plan for r in rows),
               sync=min(r.sync for r in rows), noop=min(r.noop for r in rows),
               planned=rows[0].planned, noop_requests=max(r.noop_requests for r in rows))


def line(row: Row) -> str:
    return (f"n={row.blocks:<6} bootstrap={row.bootstrap:7.2f}  read={row.read:6.2f}  "
            f"plan={row.plan:6.2f}  sync={row.sync:6.2f}  noop={row.noop:6.2f}  "
            f"requests={row.planned}  noop_requests={row.noop_requests}")


def main(argv: Sequence[str] | None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--sizes", type=int, nargs="+", default=[100, 500, 2000])
    ap.add_argument("--repeats", type=int, default=1)
    args = ap.parse_args(argv)
    sizes: list[int] = args.sizes
    repeats: int = args.repeats
    for n in sizes:
        print(line(bench(n, repeats, time.process_time)), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(None))
