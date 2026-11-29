"""`convert` draws classify's debug overlays only when asked (`--debug`); `classify` always does.
Each page rendered again at 3 px/pt with the boxes drawn on it was 10-20% of an offline convert,
for pictures a conversion never reads (and before pages were released, the first stage of a
photo deck to pass 3 GB)."""

import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from beamer2slides import __main__ as cli

from .test_page_release import PAGES, deck_pdf


@pytest.mark.parametrize("debug", [False, True])
def test_classify_pdf_draws_the_debug_overlays_only_when_asked(tmp_path: Path, debug: bool) -> None:
    path = tmp_path / "deck.pdf"
    path.write_bytes(deck_pdf())
    cli.classify_pdf(path, tmp_path / "out", "last", "off", None, debug)
    assert (tmp_path / "out" / "deck.json").exists()
    drawn = sorted(p.name for p in (tmp_path / "out" / "debug").glob("*.png"))
    assert drawn == ([f"slide-{k + 1:03}.png" for k in range(PAGES)] if debug else [])


@pytest.mark.parametrize(("command", "flags", "debug"), [
    ("convert", [], False), ("convert", ["--debug"], True), ("classify", [], True)])
def test_convert_asks_for_debug_overlays_by_its_flag_and_classify_always(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: str, flags: list[str], debug: bool) -> None:
    asked: list[bool] = []

    def classified(pdf: Path, out: Path, overlays: str, check: str, tex: Path | None, draw: bool) -> None:
        asked.append(draw)
        raise SystemExit(0)   # (no conversion: only what was asked for)

    def no_preflight(out: Path, source: Path, new_deck: bool, force: bool) -> Callable[[], None]:
        return lambda: None   # (convert asks Drive about the folder's deck meanwhile: not here)
    monkeypatch.setattr(cli, "classify_pdf", classified)
    monkeypatch.setattr("beamer2slides.emit.preflight_in_background", no_preflight)
    monkeypatch.setattr(sys, "argv", ["beamer2slides", command, str(tmp_path / "deck.pdf"), "--out",
                                      str(tmp_path / "out"), *flags])
    with pytest.raises(SystemExit):
        cli.main()
    assert asked == [debug]
