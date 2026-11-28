"""Two ways a plain beamer list came out wrong, on pages taken from pdflatex PDFs (the geometry of
the reproducers of a lists hunt, trimmed to what matters):

- an enumerate of ten items or more: beamer right-aligns the labels, so "10." starts 5 pt left
  of "9."; by their left edges the 10th item began a box of its own (and the outer level of the
  list's numbers), Slides would number it from 1 again, so every number on the slide became
  literal "N.<TAB>" text (`numbers_flush`, `joins_box`, `build_boxes`);
- a \\url hyperref broke after a '/': the line join wrote a space inside the address
  (`link_continues`, `runs_reaching`)."""

from beamer2slides import ir
from beamer2slides.classify import classify_page, literal_list_numbers
from beamer2slides.raw_types import RawLink, RawPage, RawSpan

W, H = 362.83, 272.13
Word = tuple[str, str, str, float, float, float, float]
"""(text, font, colour, x0, x1, top, baseline)"""
BLUE = "#3333b3"
BLACK = "#000000"


def spans(words: list[Word], size: float) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": color, "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + size], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, color, x0, x1, top, base) in enumerate(words)]


def page(words: list[RawSpan], links: list[RawLink]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": [], "drawings": [],
            "links": links, "frame_label": None}


def bodies(slide: ir.Slide) -> list[ir.TextElement]:
    return [e for e in slide["elements"] if e["kind"] == "text" and e["role"] == "body"]


def text_of(p: ir.Paragraph) -> str:
    return "".join(r["text"] for r in p["runs"])


NAMES = ["One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve"]


def test_a_list_of_twelve_numbers_is_one_numbered_list():
    # \small\begin{enumerate} \item One ... \item Twelve: "9." at 36.96..44.70, "10." at 31.98..44.70
    words: list[Word] = []
    for i, name in enumerate(NAMES):
        base = 50.39 + i * 17.933
        x0 = 36.96 if i < 9 else 31.98
        words.append((f"{i + 1}.", "CMSS10", BLUE, x0, 44.7, base - 7.78, base))
        words.append((name, "CMSS10", BLACK, 50.16, 50.16 + 4.0 * len(name), base - 7.78, base))
    slide = classify_page(page(spans(words, 9.963), []), 9.963)
    boxes = bodies(slide)
    assert len(boxes) == 1  # (it was 1-9 and 10-12)
    paragraphs = boxes[0]["paragraphs"]
    assert [text_of(p) for p in paragraphs] == NAMES  # (no literal "10.\t")
    assert all(p["bullet"] is not None and p["bullet"]["kind"] == "number" for p in paragraphs)
    assert {p["level"] for p in paragraphs} == {0}


def test_a_list_counted_on_keeps_its_numbers_and_its_nested_item_in_one_box():
    # \setcounter{enumi}{7} before \item Eighth item, \item Ninth item (an itemize nested under
    # it), \item Tenth item, \item Eleventh item; footnotesize, the default theme.
    words: list[Word] = [
        ("8.", "SFSS0900", BLUE, 20.11, 27.26, 97.75, 104.82), ("Eighth", "SFSS0900", BLACK, 32.71, 57.87, 97.75, 104.82),
        ("item", "SFSS0900", BLACK, 60.95, 77.88, 97.75, 104.82),
        ("9.", "SFSS0900", BLUE, 20.11, 27.26, 113.69, 120.76), ("Ninth", "SFSS0900", BLACK, 32.71, 54.25, 113.69, 120.76),
        ("item", "SFSS0900", BLACK, 57.33, 74.26, 113.69, 120.76),
        ("10.", "SFSS0900", BLUE, 15.5, 27.25, 144.57, 151.65), ("Tenth", "SFSS0900", BLACK, 32.71, 55.16, 144.57, 151.65),
        ("item", "SFSS0900", BLACK, 58.22, 75.15, 144.57, 151.65),
        ("11.", "SFSS0900", BLUE, 15.5, 27.25, 159.52, 166.59),
        ("Eleventh", "SFSS0900", BLACK, 32.71, 65.68, 159.52, 166.59), ("item", "SFSS0900", BLACK, 68.76, 85.69, 159.52, 166.59)]
    nested: list[Word] = [("▶", "MSAM10", BLUE, 41.34, 49.08, 125.25, 135.21), ("a", "SFSS1000", BLACK, 54.55, 59.33, 128.85, 136.7),
                          ("nested", "SFSS1000", BLACK, 62.65, 89.19, 128.85, 136.7),
                          ("bullet", "SFSS1000", BLACK, 92.51, 115.56, 128.85, 136.7)]
    raw = spans(words, 8.966)
    for i, s in enumerate(spans(nested, 9.963)):
        s["id"] = f"p0s{len(raw) + i}"
        raw.append(s)
    slide = classify_page(page(raw, []), 8.966)
    boxes = bodies(slide)
    assert len(boxes) == 1
    assert [p["level"] for p in boxes[0]["paragraphs"]] == [0, 0, 1, 0, 0]
    # Slides would number from 1: the numbers stay literal, as they were, in the one box
    literal_list_numbers([slide])
    paragraphs = bodies(slide)[0]["paragraphs"]
    assert [text_of(p) for p in paragraphs] == ["8.\tEighth item", "9.\tNinth item", "a nested bullet",
                                                "10.\tTenth item", "11.\tEleventh item"]
    assert [p["level"] for p in paragraphs] == [0, 0, 1, 0, 0]


URL = "https://github.com/example-organisation/some-repository/blob/main/docs/getting-started.md"


def test_a_wrapped_url_is_one_address():
    # \item Code: \url{https://github.com/example-organisation/some-repository/blob/main/docs/getting-started.md} here.
    words: list[Word] = [
        ("▶", "MSAM10", BLUE, 36.22, 44.7, 93.66, 104.57), ("Code:", "CMSS10", BLACK, 50.16, 76.38, 97.29, 105.81),
        ("https://github.com/example-organisation/", "CMTT10", BLACK, 81.26, 310.84, 97.81, 105.81),
        ("some-repository/blob/main/docs/getting-started.md", "CMTT10", BLACK, 50.16, 331.79, 111.36, 119.36),
        ("here.", "CMSS10", BLACK, 50.16, 72.22, 124.39, 132.91)]
    links: list[RawLink] = [{"bbox": [80.26, 97.24, 335.48, 109.23], "uri": URL},
                            {"bbox": [49.17, 110.79, 332.79, 122.78], "uri": URL}]
    slide = classify_page(page(spans(words, 10.909), links), 10.909)
    runs = [r for e in bodies(slide) for p in e["paragraphs"] for r in p["runs"] if r["link"] == URL]
    assert "".join(r["text"] for r in runs) == URL  # (it was ".../example-organisation/ some-repository/...")


def test_a_wrapped_link_of_words_keeps_its_space():
    # \href{https://example.org/readpaper}{\texttt{read paper}} wrapped after "read": the words
    # joined are in its address, but no piece of an address
    link = "https://example.org/readpaper"
    words: list[Word] = [
        ("▶", "MSAM10", BLUE, 36.22, 44.7, 93.66, 104.57), ("Then", "CMSS10", BLACK, 50.16, 72.0, 97.29, 105.81),
        ("the", "CMSS10", BLACK, 75.6, 90.6, 97.29, 105.81), ("next", "CMSS10", BLACK, 94.2, 113.4, 97.29, 105.81),
        ("one,", "CMSS10", BLACK, 117.0, 136.4, 97.29, 105.81), ("we", "CMSS10", BLACK, 140.0, 153.1, 97.29, 105.81),
        ("will", "CMSS10", BLACK, 156.7, 172.4, 97.29, 105.81), ("need", "CMSS10", BLACK, 176.0, 198.2, 97.29, 105.81),
        ("to", "CMSS10", BLACK, 201.8, 211.1, 97.29, 105.81), ("study", "CMSS10", BLACK, 214.7, 238.7, 97.29, 105.81),
        ("and", "CMSS10", BLACK, 242.3, 259.6, 97.29, 105.81), ("then", "CMSS10", BLACK, 263.2, 283.7, 97.29, 105.81),
        ("read", "CMTT10", BLACK, 287.3, 310.2, 97.81, 105.81),
        ("paper", "CMTT10", BLACK, 50.16, 78.8, 111.36, 119.36), ("now.", "CMSS10", BLACK, 83.0, 104.0, 111.36, 119.36)]
    links: list[RawLink] = [{"bbox": [286.3, 97.24, 311.2, 109.23], "uri": link},
                            {"bbox": [49.17, 110.79, 79.8, 122.78], "uri": link}]
    slide = classify_page(page(spans(words, 10.909), links), 10.909)
    runs = [r for e in bodies(slide) for p in e["paragraphs"] for r in p["runs"] if r["link"] == link]
    assert "".join(r["text"] for r in runs).split() == ["read", "paper"]
