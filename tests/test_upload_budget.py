"""The .pptx emit and sync upload stays under what Drive converts (`emit_upload`): 60 camera photos
made a 298 MB .pptx, and Drive converts one to Slides only up to 100 MB, refusing it after the whole
upload. Past `PICTURE_BUDGET` the largest pictures go up at the size they are shown at, a photograph
as a JPEG; under it the .pptx is today's, byte for byte."""

import io
import json
import struct
import zipfile
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageCms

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
    assert list((tmp_path / "upload").iterdir()) == [], "what it wrote before refusing is gone"
    # and a .pptx over Drive's limit whatever its pictures say (the XML of a very long deck)
    fit = fit_pictures(shown, tmp_path / "upload", 10**9)
    monkeypatch.setattr(emit_pptx, "PPTX_LIMIT", 1000)
    with pytest.raises(PptxTooLarge, match="Drive converts to Slides"):
        fitted_pptx(SLIDE_W, PAGE_H, [], pages, WHITE, None, fit)


def s15(x: float) -> bytes:
    return struct.pack(">i", round(x * 65536))


D50 = s15(0.9642) + s15(1.0) + s15(0.8249)


def icc_profile(kind: bytes, space: bytes, pcs: bytes, tags: list[tuple[bytes, bytes]]) -> bytes:
    """A version 2 ICC profile of `tags` (signature, body), as lcms reads it: 128 header bytes, the
    tag table, the bodies at 4-byte offsets."""
    start = 128 + 4 + 12 * len(tags)
    table, data = b"", b""
    for sig, body in tags:
        body += b"\0" * (-len(body) % 4)
        table += sig + struct.pack(">II", start + len(data), len(body))
        data += body
    head = (struct.pack(">I", start + len(data)) + b"\0" * 4 + struct.pack(">I", 0x02100000) + kind + space + pcs
            + b"\0" * 12 + b"acsp" + b"\0" * 28 + D50 + b"\0" * 48)
    return head + struct.pack(">I", len(tags)) + table + data


def described(name: str) -> bytes:
    text = name.encode() + b"\0"
    return b"desc" + b"\0" * 4 + struct.pack(">I", len(text)) + text + b"\0" * 78


WHITE_POINT = b"XYZ " + b"\0" * 4 + D50
LINEAR_GREY = icc_profile(b"mntr", b"GRAY", b"XYZ ", [
    (b"desc", described("linear grey")), (b"wtpt", WHITE_POINT), (b"kTRC", b"curv" + b"\0" * 8)])
"""A grey profile whose tone curve is linear: grey 128 is sRGB 188 (a naive copy: 128)."""


def grey_ink() -> bytes:
    """A CMYK profile (a lut8 on a 2-point grid to Lab) in which every ink only darkens, staying
    neutral: full cyan is sRGB grey 171 (a naive conversion: (0, 255, 255))."""
    matrix = s15(1) + s15(0) * 3 + s15(1) + s15(0) * 3 + s15(1)
    grid = b"".join(bytes((round(255 * (1 - 0.3 * (c + m + y)) * (1 - k)), 128, 128))
                    for c in (0, 1) for m in (0, 1) for y in (0, 1) for k in (0, 1))
    lut = b"mft1" + b"\0" * 4 + bytes((4, 3, 2, 0)) + matrix + bytes(range(256)) * 4 + grid + bytes(range(256)) * 3
    return icc_profile(b"prtr", b"CMYK", b"Lab ", [(b"desc", described("grey ink")), (b"wtpt", WHITE_POINT),
                                                   (b"A2B0", lut)])


def colour_space(img: Image.Image) -> bytes | None:
    """The colour space `img`'s ICC profile says, from its header (b"GRAY", b"CMYK"...)."""
    icc = img.info.get("icc_profile")
    return icc[16:20] if isinstance(icc, bytes) and icc else None


def shrunk_alone(tmp_path: Path, file: Path) -> Image.Image:
    """`file`, shown 180 x 135 pt, written smaller (a budget one byte under it)."""
    fit = fit_pictures({str(file): (180.0, 135.0)}, tmp_path / "upload", file.stat().st_size - 1)
    (s,) = fit.shrunk
    return Image.open(s.to)


@pytest.mark.parametrize(("mode", "kind", "pixel", "profile", "srgb"), [
    ("L", "JPEG", 128, LINEAR_GREY, (188, 188, 188)),
    ("CMYK", "JPEG", (255, 0, 0, 0), grey_ink(), (171, 171, 171)),
    ("L", "PNG", 128, LINEAR_GREY, (188, 188, 188)),
], ids=["grey-jpeg", "cmyk-jpeg", "grey-png"])
def test_a_grey_or_cmyk_picture_goes_up_in_srgb_through_its_profile(
        tmp_path: Path, mode: str, kind: str, pixel: int | tuple[int, int, int, int], profile: bytes,
        srgb: tuple[int, int, int]) -> None:
    """A grey JPEG with sgray.icc and a CMYK one with default_cmyk.icc written smaller came out RGB
    JPEGs still tagged GRAY / CMYK, which lcms refused for their own pixels; the CMYK one was
    converted with no profile at all. A grey PNG came out an RGBA PNG tagged GRAY."""
    file = tmp_path / "figures" / f"scan-{mode}.{kind.lower()}"
    file.parent.mkdir(parents=True)
    Image.new(mode, (1200, 900), pixel).save(file, kind, icc_profile=profile)
    out = shrunk_alone(tmp_path, file)
    assert (out.format, out.mode, out.size) == (kind, "RGB" if kind == "JPEG" else "RGBA", (800, 600))
    assert colour_space(out) is None, "no profile of another colour space than its pixels'"
    got = out.getpixel((400, 300))
    assert isinstance(got, tuple) and all(abs(a - b) <= 3 for a, b in zip(got[:3], srgb, strict=True)), got


def test_an_rgb_profile_stays_with_its_pixels_a_png_too(tmp_path: Path) -> None:
    """An RGB picture's own profile is the one its pixels stay in, written smaller as a JPEG or a PNG."""
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    photo_file = tmp_path / "figures" / "p.jpg"
    photo_file.parent.mkdir(parents=True)
    noisy((1200, 900), 4).save(photo_file, "JPEG", quality=95, icc_profile=profile)
    stripes = np.repeat(np.arange(8, dtype=np.uint8) * 30, 200)   # (8 colours: a figure, kept a PNG)
    figure = tmp_path / "figures" / "f.png"
    Image.fromarray(np.broadcast_to(stripes[None, :, None], (1200, 1600, 3)).copy()).save(
        figure, "PNG", icc_profile=profile)
    for file, kind in ((photo_file, "JPEG"), (figure, "PNG")):
        out = shrunk_alone(tmp_path, file)
        assert out.format == kind and out.info.get("icc_profile") == profile, kind


def test_a_picture_shown_in_no_area_goes_in_as_it_is(tmp_path: Path) -> None:
    """A box with no area says no size: the picture was written 1 x 1."""
    unseen = photo(tmp_path / "figures" / "unseen.jpg", (2000, 1500), 1)
    seen = photo(tmp_path / "figures" / "seen.jpg", (1200, 900), 2)
    shown = {unseen: (0.0, 0.0), seen: (180.0, 135.0)}
    before = sum(Path(f).stat().st_size for f in shown)
    fit = fit_pictures(shown, tmp_path / "upload", before - 1)
    assert [(s.file, s.width, s.height) for s in fit.shrunk] == [(seen, 800, 600)]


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
