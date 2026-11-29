"""`convert` draws classify's debug overlays only when asked (`--debug`); `classify` always does.
Each page rendered again at 3 px/pt with the boxes drawn on it was 10-20% of an offline convert,
for pictures a conversion never reads (and before pages were released, the first stage of a
photo deck to pass 3 GB)."""

import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from beamer2slides import __main__ as cli
from beamer2slides.debug import clear_debug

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


def test_a_run_without_overlays_takes_an_earlier_runs_away(tmp_path: Path) -> None:
    """A convert without --debug into a folder an earlier classify drew in left that run's
    overlays, which the playground and the visual hunt show as this run's."""
    path = tmp_path / "deck.pdf"
    path.write_bytes(deck_pdf())
    out = tmp_path / "out"
    cli.classify_pdf(path, out, "last", "off", None, True)
    assert len(list((out / "debug").glob("slide-*.png"))) == PAGES
    cli.classify_pdf(path, out, "last", "off", None, False)
    assert not (out / "debug").exists()


def test_a_debug_run_of_fewer_pages_leaves_none_of_the_earlier_runs_after_them(tmp_path: Path) -> None:
    path = tmp_path / "deck.pdf"
    path.write_bytes(deck_pdf())
    out = tmp_path / "out"
    (out / "debug").mkdir(parents=True)
    (out / "debug" / f"slide-{PAGES + 5:03}.png").write_bytes(b"an earlier, longer deck's page")
    cli.classify_pdf(path, out, "last", "off", None, True)
    assert sorted(p.name for p in (out / "debug").iterdir()) == [f"slide-{k + 1:03}.png" for k in range(PAGES)]


def test_only_the_debug_pictures_are_ever_removed(tmp_path: Path) -> None:
    """What the person keeps in debug/ stays, and so does the folder holding it."""
    debug = tmp_path / "out" / "debug"
    (debug / "notes").mkdir(parents=True)
    for name in ("slide-001.png", "slide-2.png", "notes.txt", "page-001.png"):
        (debug / name).write_bytes(b"x")
    clear_debug(debug, ())
    assert sorted(p.name for p in debug.iterdir()) == ["notes", "notes.txt", "page-001.png", "slide-2.png"]


def test_nothing_is_removed_through_a_link(tmp_path: Path) -> None:
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "slide-001.png").write_bytes(b"not ours")
    debug = tmp_path / "out" / "debug"
    debug.mkdir(parents=True)
    linked = tmp_path / "linked"
    try:
        (debug / "slide-002.png").symlink_to(elsewhere / "slide-001.png")
        linked.symlink_to(elsewhere, target_is_directory=True)
    except OSError:
        pytest.skip("this system makes no symbolic links (Windows without the privilege)")
    clear_debug(debug, ())
    assert [p.name for p in debug.iterdir()] == ["slide-002.png"]
    clear_debug(linked, ())
    assert (elsewhere / "slide-001.png").read_bytes() == b"not ours"


def test_the_agents_inspect_without_debug_images_takes_an_earlier_runs_away(tmp_path: Path) -> None:
    from beamer2slides.agent import AgentContext
    from beamer2slides.agent.deck_tools import deck_inspect

    (tmp_path / "talk.pdf").write_bytes(deck_pdf())
    drawn = deck_inspect(AgentContext.offline(tmp_path), pdf="talk.pdf", checks=False, debug_images=True)
    assert drawn.ok and len(list((tmp_path / "out" / "talk" / "debug").glob("slide-*.png"))) == PAGES
    again = deck_inspect(AgentContext.offline(tmp_path), pdf="talk.pdf", checks=False, debug_images=False)
    assert again.ok and not (tmp_path / "out" / "talk" / "debug").exists()
