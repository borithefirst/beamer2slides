"""The scale benchmark's document syncs as a sync should: an edit of three paragraphs is
planned for those three alone, and the sync after it writes nothing. Not a timing test
(timings flake); `devtools/doc_bench.py` measures those."""

from __future__ import annotations

import copy
from collections import Counter

from beamer2slides import doc_merge
from beamer2slides.devtools import doc_bench, doc_world, fuzz_docs


def test_a_three_paragraph_edit_plans_those_three_and_the_next_sync_writes_nothing() -> None:
    job = doc_bench.prepared(300)
    assert len(set(job.keys)) == 3 and all(job.keys)
    theirs = doc_world.read_ir(job.world, job.ours, job.base)
    plan = doc_merge.plan(copy.deepcopy(job.base), copy.deepcopy(job.ours), theirs)
    assert plan.requests and not plan.structure
    touched = {b.get("key", "") for b in plan.blocks if b.get("origin")}
    assert touched == set(job.keys)

    before = {b.get("key", ""): b for b in theirs["blocks"]}
    _, live, _ = fuzz_docs.sync_once(job.world, job.ours, job.base, Counter())
    changed = {key for b in live["blocks"]
               if (key := b.get("key", "")) and before.get(key, {}).get("runs") != b.get("runs")}
    assert changed == set(job.keys)

    sent: Counter[str] = Counter()
    report, _, _ = fuzz_docs.sync_once(job.world, copy.deepcopy(live), copy.deepcopy(live), sent)
    assert report["requests"] == 0
    assert not sent
