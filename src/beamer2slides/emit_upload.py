"""The pictures a .pptx carries into Slides, held under what Drive converts (`fit_pictures`).

Drive converts an uploaded .pptx to Slides only up to 100 MB, and says so only after the whole
upload, as an HttpError. A bare `\\includegraphics` goes in byte for byte (`render.image_file`), so
60 camera photos (4000 x 3000 JPEGs of 3.4 MB, each shown once full page and once beside a list)
made a 298 MB .pptx, and 15 of them 74.6 MB: 51 MB of photos and 23 MB of 2000 px PNG backgrounds,
the full-page photo baked into each. So the pictures are totalled before the .pptx is built, and
past `PICTURE_BUDGET` the largest are written again at the size they are shown at (`SHRINK_STEPS`),
a photograph as a JPEG; under it every file goes in as it is. What still does not fit is refused
(`PptxTooLarge`) before anything is uploaded. The 60 photos' deck (120 slides): a .pptx of 312.8 MB
became 88.2 MB, 85 of its pictures written smaller in 18 s.

emit (`build_deck`) and sync (`Sync.stage`, its staging deck) fit what they upload here; a
picture's signature is made from the file that went up (`emit_state.EmitState.uploaded`,
`Sync.uploaded`).
"""

import hashlib
import io
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from .emit_metrics import SLIDE_W

if TYPE_CHECKING:
    from PIL import Image

PPTX_LIMIT = 100 * 10**6
"""The largest .pptx Drive converts to Slides: "Up to 100 MB for presentations converted to Google
Slides" (support.google.com/drive/answer/37603, read 2026-11-29; counted in 10^6 bytes, the
smaller reading)."""

PICTURE_BUDGET = 90 * 10**6
"""What the pictures of one .pptx may total, below `PPTX_LIMIT` by what else it carries: photos15's
.pptx (78.2 MB) came out smaller than its pictures (78.6 MB), the zip deflating the PNGs more than
30 slides' XML and the default template add; 10 MB is left for a long deck's XML."""

UPLOAD_FOLDER = "upload"
"""Where the pictures written smaller go, under the out folder (emit) or sync's `ours` folder."""

SHRINK_STEPS: tuple[tuple[float, int], ...] = ((3200.0, 90), (1600.0, 80))
"""How a picture is written smaller, in turn while the pictures are over budget: (pixels across the
slide, JPEG quality). 1600 px is the slide as Slides' largest thumbnail draws it (getThumbnail
LARGE); 3200 px keeps a full-screen picture sharp at twice that. On photos15 the first step alone
brings the pictures from 78.6 MB to 8.9 MB (a photo shown 168 pt of a 363 pt page: 4000 x 3000 to
1485 x 1113, 3.4 to 0.3 MB; a full-page photo background stays 2000 x 1500, PNG 1.8 MB to JPEG 0.27 MB)."""

PHOTO_COLOURS = 4096
"""A picture with this many colours or more among `PHOTO_SAMPLE` x `PHOTO_SAMPLE` of its pixels is a
photograph, written as a JPEG; fewer is a rendered page or figure (anti-aliased text is a few
hundred), kept lossless as a PNG. photos15's full-page photo background: 24,018; 23_raster_images'
photos 35,386 to 54,191; the most of 43 rendered backgrounds and figure crops of 28_display_math,
23_raster_images, 09_metropolis_fira and 04_theme_blocks (math, themes, a plot): 791."""

PHOTO_SAMPLE = 256

WORTH = 0.9
"""A picture written smaller goes in only at this share of what it replaces or less: render's PNG of
a grainy photo with the footline cut out (a theme decoration, kept a PNG for its holes) written
again at its own size came out 1.0 MB of 1.0 MB, not worth losing the author's file for."""


class PptxTooLarge(RuntimeError):
    """The deck's pictures do not fit in a .pptx Drive converts, even written smaller."""


@dataclass(frozen=True, kw_only=True)
class Shrunk:
    """A picture written smaller for the upload: the file the deck names, the one uploaded for it,
    their sizes in bytes and the new one's pixels."""
    file: str
    to: Path
    before: int
    after: int
    width: int
    height: int
    jpeg: bool


@dataclass(frozen=True, kw_only=True)
class UploadFit:
    """What `fit_pictures` decided: `files` maps each picture written smaller (by its name as the
    pages give it) to the file uploaded in its place, none when everything fits as it is;
    `before` / `after`: what the pictures total, in bytes (identical files counted once, as the
    .pptx stores them)."""
    files: Mapping[str, Path]
    shrunk: tuple[Shrunk, ...]
    before: int
    after: int


@dataclass(frozen=True, kw_only=True)
class _Picture:
    files: tuple[str, ...]
    """Every name these bytes go by."""
    size: int
    shown: tuple[float, float]
    """The largest box it is shown in, slide pt (a slide is `SLIDE_W` wide)."""
    digest: str


def _megabytes(n: int) -> str:
    return f"{n / 10**6:.1f} MB"


def _pictures(shown: Mapping[str, tuple[float, float]]) -> list[_Picture]:
    """`shown`'s files grouped by their bytes: the .pptx stores identical files once (python-pptx
    names an image part by its SHA-1)."""
    by_digest: dict[str, tuple[list[str], int, float, float]] = {}
    for file, (w, h) in shown.items():
        data = Path(file).read_bytes()
        digest = hashlib.sha1(data).hexdigest()
        names, size, sw, sh = by_digest.get(digest, ([], len(data), 0.0, 0.0))
        by_digest[digest] = ([*names, file], size, max(sw, w), max(sh, h))
    return [_Picture(files=tuple(names), size=size, shown=(sw, sh), digest=digest)
            for digest, (names, size, sw, sh) in by_digest.items()]


def photographic(path: Path) -> bool:
    """Whether a picture is a photograph a JPEG may carry: opaque, and a JPEG already or of
    `PHOTO_COLOURS` colours or more. A picture with any transparent pixel never is."""
    from PIL import Image

    with Image.open(path) as img:
        if img.format == "JPEG":
            return True
        rgba = img.convert("RGBA")
    alpha = rgba.getchannel("A").getextrema()
    if not isinstance(alpha, tuple) or alpha[0] != 255:
        return False
    sample = rgba.convert("RGB").resize((PHOTO_SAMPLE, PHOTO_SAMPLE), Image.Resampling.NEAREST)
    return sample.getcolors(PHOTO_COLOURS - 1) is None   # (None: more colours than it was asked to count)


def in_rgb(img: "Image.Image", mode: Literal["RGB", "RGBA"]) -> tuple["Image.Image", bytes | None]:
    """`img`'s pixels in `mode`, and the ICC profile they are then in (the image itself carries none:
    a PNG is saved with its `info`'s). An RGB picture keeps its own (Adobe RGB, Display P3: its
    pixels stay in it); a grey or CMYK one's is applied on the way to sRGB, and none is carried
    (untagged reads as sRGB). A grey JPEG with sgray.icc and a CMYK one with default_cmyk.icc written
    smaller came out RGB JPEGs still tagged GRAY / CMYK, which lcms refused for their own pixels
    ("cannot build transform"), the CMYK one converted with no profile at all; a grey PNG came out
    an RGBA PNG tagged GRAY. A profile PIL cannot read, one of another colour space than the
    pixels', or no transform to sRGB: the plain conversion, and no profile."""
    from PIL import ImageCms

    def bare(pixels: "Image.Image", icc: bytes | None) -> tuple["Image.Image", bytes | None]:
        pixels.info.pop("icc_profile", None)
        return pixels, icc

    icc = img.info.get("icc_profile")
    if not isinstance(icc, bytes) or not icc:
        return bare(img.convert(mode), None)
    space = icc[16:20]   # (the header's data colour space)
    if space == b"RGB " and img.mode in ("RGB", "RGBA", "P", "PA"):
        return bare(img.convert(mode), icc)
    own = {b"GRAY": "L", b"CMYK": "CMYK"}.get(space)
    if own is None or img.mode not in (own, f"{own}A"):
        return bare(img.convert(mode), None)
    try:
        srgb = ImageCms.profileToProfile(img.convert(own), ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                                         ImageCms.createProfile("sRGB"), outputMode="RGB")
    except (OSError, ImageCms.PyCMSError):
        return bare(img.convert(mode), None)
    if srgb is None:
        return bare(img.convert(mode), None)
    if mode == "RGBA":
        srgb.putalpha(img.getchannel("A") if "A" in img.getbands() else 255)
    return bare(srgb, None)   # (profileToProfile tags its result with the sRGB profile)


def _shrink(picture: _Picture, page_px: float, quality: int, folder: Path) -> Shrunk:
    """`picture` written at `page_px` pixels across the slide (never larger than it is), as a
    JPEG of `quality` when `photographic`, else a PNG. Named by the original's digest and the new
    size, so identical files stay one."""
    from PIL import Image

    source = Path(picture.files[0])
    jpeg = photographic(source)
    with Image.open(source) as img:
        w, h = img.size
        scale = min(1.0, max(picture.shown[0] * page_px / SLIDE_W / w, picture.shown[1] * page_px / SLIDE_W / h))
        size = (max(1, round(w * scale)), max(1, round(h * scale)))
        pixels, icc = in_rgb(img, "RGB" if jpeg else "RGBA")
    if size != (w, h):
        pixels = pixels.resize(size, Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    if jpeg and icc is not None:
        pixels.save(buf, "JPEG", quality=quality, icc_profile=icc)
    elif jpeg:
        pixels.save(buf, "JPEG", quality=quality)
    elif icc is not None:
        pixels.save(buf, "PNG", compress_level=9, icc_profile=icc)
    else:
        pixels.save(buf, "PNG", compress_level=9)
    folder.mkdir(parents=True, exist_ok=True)
    to = folder / f"{picture.digest[:20]}-{size[0]}x{size[1]}{f'-q{quality}.jpg' if jpeg else '.png'}"
    to.write_bytes(buf.getvalue())
    return Shrunk(file=picture.files[0], to=to, before=picture.size, after=len(buf.getvalue()),
                  width=size[0], height=size[1], jpeg=jpeg)


def fit_pictures(shown: Mapping[str, tuple[float, float]], folder: Path, budget: int) -> UploadFit:
    """The pictures of a .pptx (`shown`: each file and the largest box it is shown in, slide pt;
    `emit_pptx.pptx_pictures`) held under `budget` bytes: while they total more, the largest is
    written smaller into `folder` (`SHRINK_STEPS`, a step at a time over every picture), and a
    version only goes in when it is `WORTH` what it replaces or less. A picture shown only in boxes
    with no area goes in as it is: its box says no size, and it was written 1 x 1. Under budget
    nothing is written, and the .pptx is today's byte for byte. Raises `PptxTooLarge` when the last
    step does not fit either, the files it wrote into `folder` removed first."""
    pictures = _pictures(shown)
    before = sum(p.size for p in pictures)
    total = before
    made: dict[str, Shrunk] = {}   # digest -> the version that goes in
    for page_px, quality in SHRINK_STEPS:
        for p in sorted(pictures, key=lambda p: -(made[p.digest].after if p.digest in made else p.size)):
            if total <= budget:
                break
            if p.shown[0] <= 0 or p.shown[1] <= 0:
                continue
            now = made[p.digest].after if p.digest in made else p.size
            smaller = _shrink(p, page_px, quality, folder)
            if p.digest in made and made[p.digest].to == smaller.to:
                continue   # (a PNG already at its own size: the next step writes it alike)
            if smaller.after > WORTH * now:
                smaller.to.unlink()
                continue
            if p.digest in made and made[p.digest].to != smaller.to:
                made[p.digest].to.unlink()
            made[p.digest] = smaller
            total -= now - smaller.after
    if total > budget:
        for written in made.values():
            written.to.unlink()
        largest = sorted(pictures, key=lambda p: -p.size)[:3]
        raise PptxTooLarge(
            f"the deck's pictures total {_megabytes(before)}, and {_megabytes(total)} even written at "
            f"{SHRINK_STEPS[-1][0]:.0f} px across the slide: more than the {_megabytes(budget)} a .pptx "
            f"Drive converts to Slides can carry ({_megabytes(PPTX_LIMIT)} in all). The largest: "
            + ", ".join(f"{Path(p.files[0]).name} ({_megabytes(p.size)})" for p in largest)
            + ". Convert the PDF in parts (fewer pages each), or use smaller pictures in the source.")
    by_digest = {p.digest: p for p in pictures}
    return UploadFit(files={f: s.to for d, s in made.items() for f in by_digest[d].files},
                     shrunk=tuple(made.values()), before=before, after=total)


def fit_warning(fit: UploadFit, budget: int) -> str | None:
    """What `fit_pictures` made smaller, in a warning; None when it changed nothing."""
    if not fit.shrunk:
        return None
    named = sorted(fit.shrunk, key=lambda s: -s.before)
    listed = ", ".join(f"{Path(s.file).name} {_megabytes(s.before)} -> {s.width} x {s.height} "
                       f"{'JPEG' if s.jpeg else 'PNG'} {_megabytes(s.after)}" for s in named[:5])
    more = f" and {len(named) - 5} more" if len(named) > 5 else ""
    return (f"warning: the deck's pictures total {_megabytes(fit.before)}, over the {_megabytes(budget)} "
            f"a .pptx Drive converts to Slides may carry; {len(named)} uploaded smaller, at the size "
            f"they are shown at ({_megabytes(fit.after)} in all): {listed}{more}")
