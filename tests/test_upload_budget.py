"""The .pptx emit and sync upload stays under what Drive converts (`emit_upload`): 60 camera photos
made a 298 MB .pptx, and Drive converts one to Slides only up to 100 MB, refusing it after the whole
upload. Past `PICTURE_BUDGET` the largest pictures go up at the size they are shown at, a photograph
as a JPEG; under it the .pptx is today's, byte for byte."""

import io
import json
import zipfile
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from beamer2slides import emit, emit_pptx, emit_state, emit_upload, snapshot
from beamer2slides.emit_metrics import SLIDE_W
from beamer2slides.emit_pptx import build_pptx, fitted_pptx, pptx_pictures
from beamer2slides.emit_upload import PptxTooLarge, fit_pictures, fit_warning
from beamer2slides.google_auth import use_services
from beamer2slides.google_types import Presentation
from beamer2slides.json_types import JsonObject
from beamer2slides.typing_compat import override

from . import sync_work
from .test_deck_pictures import EMU, image, page
from .test_emit_timeline import PID, World, WorldBuilder, WorldDrive, WorldSlides, deck_in, measuring

WHITE: dict[str, object] = {"color": "#ffffff"}
PAGE_H = SLIDE_W * 3 / 4


def noisy(size: tuple[int, int], seed: int) -> Image.Image:
    """A photograph as far as a compressor is concerned: smooth colour fields under grain."""
    rng = np.random.default_rng(seed)
    small = Image.fromarray(rng.integers(0, 255, (6, 8, 3), dtype=np.uint8)).resize(size, Image.Resampling.BICUBIC)
    grain = rng.integers(-14, 14, (size[1], size[0], 1), dtype=np.int16)
    return Image.fromarray(np.clip(np.asarray(small).astype(np.int16) + grain, 0, 255).astype(np.uint8))


def photo(path: Path, size: tuple[int, int], seed: int) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    noisy(size, seed).save(path, "JPEG", quality=95)
    return str(path)


def picture_page(files: list[str], box: tuple[float, float]) -> dict[str, object]:
    """A BLANK slide showing each of `files` in a `box` (slide pt) of its own."""
    return {"layout": "BLANK", "fill": None, "templates": False,
            "pictures": [{"file": f, "bbox": [10.0 * i, 10.0, 10.0 * i + box[0], 10.0 + box[1]], "alt": None,
                          "title": ""} for i, f in enumerate(files)]}


def members(buf: io.BytesIO) -> dict[str, bytes]:
    """A .pptx's parts (the zip's own dates are the clock's, so two builds differ there alone)."""
    with zipfile.ZipFile(buf) as z:
        return {n: z.read(n) for n in z.namelist()}


def media(buf: io.BytesIO) -> list[Image.Image]:
    return [Image.open(io.BytesIO(data)) for name, data in members(buf).items() if name.startswith("ppt/media/")]


def test_a_deck_under_budget_goes_up_as_it_is(tmp_path: Path) -> None:
    files = [photo(tmp_path / "figures" / f"p{i}.jpg", (1200, 900), i) for i in range(3)]
    pages = [picture_page(files, (180.0, 135.0))]
    shown = pptx_pictures(SLIDE_W, PAGE_H, pages, WHITE, None)
    total = sum(Path(f).stat().st_size for f in files)
    fit = fit_pictures(shown, tmp_path / "upload", total)
    assert fit.files == {} and fit.shrunk == () and fit.before == fit.after == total
    assert fit_warning(fit, total) is None
    assert not (tmp_path / "upload").exists()
    assert members(fitted_pptx(SLIDE_W, PAGE_H, [], pages, WHITE, None, fit)) == \
        members(build_pptx(SLIDE_W, PAGE_H, [], pages, WHITE, None))


def test_the_largest_photos_go_up_at_the_size_they_are_shown_at(tmp_path: Path) -> None:
    sizes = [(2000, 1500), (1600, 1200), (1200, 900), (800, 600)]
    files = [photo(tmp_path / "figures" / f"p{i}.jpg", size, i) for i, size in enumerate(sizes)]
    pages = [picture_page(files, (180.0, 135.0))]
    shown = pptx_pictures(SLIDE_W, PAGE_H, pages, WHITE, None)
    assert shown == {f: (180.0, 135.0) for f in files}
    bytes_of = [Path(f).stat().st_size for f in files]
    # room for all but half the largest: that one alone is written smaller
    budget = sum(bytes_of) - bytes_of[0] // 2
    fit = fit_pictures(shown, tmp_path / "upload", budget)
    assert [s.file for s in fit.shrunk] == [files[0]]
    assert fit.after <= budget < fit.before
    # 180 pt of a 720 pt slide at 3200 px across: 800 x 600, a JPEG
    (s,) = fit.shrunk
    assert (s.width, s.height, s.jpeg) == (800, 600, True) and s.to.suffix == ".jpg"
    buf = fitted_pptx(SLIDE_W, PAGE_H, [], pages, WHITE, None, fit)
    assert len(buf.getbuffer()) <= budget + 100_000
    parts = members(buf)
    carried = sorted(data for n, data in parts.items() if n.startswith("ppt/media/") and n.endswith(".jpg"))
    assert carried == sorted([s.to.read_bytes(), *(Path(f).read_bytes() for f in files[1:])]), \
        "the other photos go in byte for byte"
    said = fit_warning(fit, budget)
    assert said is not None and said.startswith("warning:")
    assert "p0.jpg" in said and "800 x 600 JPEG" in said and "p1.jpg" not in said
    # a smaller budget takes them all, largest first, and never makes one larger than it was
    everything = fit_pictures(shown, tmp_path / "upload", sum(bytes_of) // 4)
    assert [x.file for x in everything.shrunk][:3] == files[:3]
    assert all(x.after < x.before for x in everything.shrunk)


def test_a_full_page_photo_background_goes_up_as_a_jpeg_and_a_transparent_picture_never(tmp_path: Path) -> None:
    ground = tmp_path / "backgrounds" / "bg-001.png"
    ground.parent.mkdir(parents=True)
    noisy((1000, 750), 7).save(ground, "PNG")        # render's background: the photo baked in
    cut = tmp_path / "figures" / "cut.png"
    cut.parent.mkdir(parents=True)
    rgba = noisy((1600, 1200), 8).convert("RGBA")
    rgba.putalpha(Image.new("L", rgba.size, 128))
    rgba.save(cut, "PNG")
    pages = [{**picture_page([str(cut)], (180.0, 135.0)), "fill": {"picture": ground}}]
    shown = pptx_pictures(SLIDE_W, PAGE_H, pages, WHITE, None)
    assert shown[str(ground)] == (SLIDE_W, PAGE_H)
    fit = fit_pictures(shown, tmp_path / "upload", 1_500_000)   # (the first step: both written smaller, at 3200 px across)
    made = {s.file: s for s in fit.shrunk}
    # the page shown 3200 px across is not made larger than its 1000 px: only re-encoded
    assert (made[str(ground)].width, made[str(ground)].jpeg) == (1000, True)
    assert (made[str(cut)].width, made[str(cut)].height, made[str(cut)].jpeg) == (800, 600, False)
    kinds = sorted((img.format, img.mode) for img in media(fitted_pptx(SLIDE_W, PAGE_H, [], pages, WHITE, None, fit)))
    assert kinds == [("JPEG", "RGB"), ("PNG", "RGBA")]


def test_what_does_not_fit_even_smaller_is_refused_before_the_upload(tmp_path: Path,
                                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    files = [photo(tmp_path / "figures" / f"p{i}.jpg", (1200, 900), i) for i in range(2)]
    pages = [picture_page(files, (360.0, 270.0))]
    shown = pptx_pictures(SLIDE_W, PAGE_H, pages, WHITE, None)
    with pytest.raises(PptxTooLarge, match="Drive converts to Slides"):
        fit_pictures(shown, tmp_path / "upload", 1000)
    # and a .pptx over Drive's limit whatever its pictures say (the XML of a very long deck)
    fit = fit_pictures(shown, tmp_path / "upload", 10**9)
    monkeypatch.setattr(emit_pptx, "PPTX_LIMIT", 1000)
    with pytest.raises(PptxTooLarge, match="Drive converts to Slides"):
        fitted_pptx(SLIDE_W, PAGE_H, [], pages, WHITE, None, fit)


class Importing(World):
    """The world, keeping each .pptx imported into it."""

    def __init__(self) -> None:
        super().__init__(False)
        self.uploads: list[bytes] = []

    @override
    def imported(self, pptx: bytes) -> None:
        self.uploads.append(pptx)
        super().imported(pptx)


def converted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, budget: int) -> tuple[Importing, emit_state.EmitState]:
    world = Importing()
    monkeypatch.setattr(emit, "measure_places", measuring(world, True))
    monkeypatch.setattr(emit, "PICTURE_BUDGET", budget)
    deck = deck_in(tmp_path)
    noisy((800, 600), 3).save(tmp_path / "backgrounds" / "bg-001.png")   # a full-page photo
    with use_services(WorldBuilder(world)):
        built, refused = emit.build_deck(WorldSlides(world), WorldDrive(world), deck, tmp_path, "T", PID, True)
    assert refused == []
    return world, built.state


def test_convert_uploads_smaller_and_says_so(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                             capsys: pytest.CaptureFixture[str]) -> None:
    # (the theme cut a decoration of its own out of the photo: a PNG with holes, which a PNG written
    # again would not make smaller than `WORTH`, and goes in as it is)
    world, state = converted(tmp_path, monkeypatch, 1_500_000)
    assert state.uploaded is not None and list(state.uploaded) == ["backgrounds/bg-001.png"]
    up = state.uploaded["backgrounds/bg-001.png"]
    assert up.startswith(f"{emit_upload.UPLOAD_FOLDER}/") and up.endswith(".jpg")
    assert (tmp_path / up).read_bytes() in members(io.BytesIO(world.uploads[-1])).values()
    assert "uploaded smaller" in capsys.readouterr().out
    # emit.json keeps it, and reads it back
    emit_state.write(tmp_path, state)
    assert json.loads((tmp_path / "emit.json").read_text(encoding="utf-8"))["uploaded"] == state.uploaded
    assert emit_state.read(tmp_path) == state


def test_convert_under_budget_records_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world, state = converted(tmp_path, monkeypatch, emit_upload.PICTURE_BUDGET)
    assert state.uploaded is None
    emit_state.write(tmp_path, state)
    assert "uploaded" not in json.loads((tmp_path / "emit.json").read_text(encoding="utf-8"))
    assert not (tmp_path / emit_upload.UPLOAD_FOLDER).exists()
    assert (tmp_path / "backgrounds" / "bg-001.png").read_bytes() in members(io.BytesIO(world.uploads[-1])).values()


def test_the_base_signs_the_file_that_went_up(tmp_path: Path) -> None:
    """A picture uploaded smaller is signed from what went up (`snapshot.upload_signatures`)."""
    (tmp_path / "figures").mkdir()
    (tmp_path / "upload").mkdir()
    noisy((400, 300), 1).save(tmp_path / "figures" / "f.png")
    noisy((200, 150), 1).save(tmp_path / "upload" / "f.jpg")
    deck: JsonObject = {"slides": [{"background": "backgrounds/b.png",
                                    "elements": [{"kind": "image", "file": "figures/f.png"}]}]}
    uploaded = {"figures/f.png": "upload/f.jpg"}
    assert snapshot.uploaded_files(deck, tmp_path, uploaded) == [tmp_path / "upload" / "f.jpg",
                                                                 tmp_path / "backgrounds" / "b.png"]
    pres = Presentation(pageSize={"width": {"magnitude": 160 * EMU, "unit": "EMU"},
                                  "height": {"magnitude": 120 * EMU, "unit": "EMU"}},
                        slides=[page("S1", [image("A", None, (40, 30), None)], True)])
    written = [snapshot.WrittenSlide(object_id=snapshot.ObjectId("S1"), objects=((snapshot.ObjectId("A"),),),
                                     groups=(), table_margins={})]
    files = snapshot.converted_files(deck, tmp_path, written, pres, uploaded)
    assert files == {"A": tmp_path / "upload" / "f.jpg", "S1": tmp_path / "backgrounds" / "b.png"}
    sigs = snapshot.upload_signatures(pres, files, {})
    assert sigs["A"] == snapshot.signature((tmp_path / "upload" / "f.jpg").read_bytes())
    assert snapshot.converted_files(deck, tmp_path, written, pres, {})["A"] == tmp_path / "figures" / "f.png"


def test_sync_stages_its_pictures_under_the_budget_too(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from beamer2slides.emit import DeckPlan
    from .test_guard import FakeSlides, a_drive

    ground = tmp_path / "backgrounds" / "bg-001.png"
    ground.parent.mkdir(parents=True)
    noisy((800, 600), 5).save(ground)
    staged: JsonObject = {"slides": [{"objectId": "s", "pageProperties": {"pageBackgroundFill": {
        "stretchedPictureFill": {"contentUrl": "https://staged"}}}}]}
    me = sync_work.bare_sync()
    me.drive, me.slides, me.pid = a_drive(), FakeSlides(staged), "P1"
    me.plan = DeckPlan.__new__(DeckPlan)
    deck: JsonObject = {"slides": [{"size": [720, 540], "elements": []}]}
    me.plan.deck, me.plan.page_width = deck, 720.0
    me.ours_out = tmp_path
    monkeypatch.setattr(emit_upload, "PICTURE_BUDGET", 500_000)
    assert me.stage(sync_work.staged([], (), {str(ground): "background"}), None, None) == "NEW1"
    assert me.urls == {str(ground): "https://staged"}
    up = me.uploaded[str(ground)]
    assert up.parent == tmp_path / emit_upload.UPLOAD_FOLDER and up.suffix == ".jpg"
    assert any("uploaded smaller" in w for w in me.warnings)
