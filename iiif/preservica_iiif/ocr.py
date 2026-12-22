"""OCR with word positions (ALTO XML or hOCR), placed on IIIF canvases.

Each page's OCR becomes lines of words, each word with its box in the canvas's pixels, so a search
can highlight it on the image and the full text can sit beside the image as annotations.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import PurePosixPath

OCR_SUFFIXES = {".xml", ".alto", ".hocr", ".html", ".htm", ".xhtml"}


@dataclass
class Word:
    text: str
    x: float
    y: float
    w: float
    h: float


@dataclass
class Page:
    kind: str                         # alto | hocr
    width: float                      # the page's size in the OCR's own units
    height: float
    lines: list[list[Word]] = field(default_factory=list)

    def scaled(self, canvas_width: int, canvas_height: int) -> "Page":
        """The same words in canvas pixels. ALTO's units (pixels, mm10, inch1200) don't matter:
        the page's own WIDTH and HEIGHT give the scale."""
        sx = canvas_width / self.width if self.width else 1.0
        sy = canvas_height / self.height if self.height else sx
        lines = [[Word(w.text, round(w.x * sx), round(w.y * sy), max(1, round(w.w * sx)), max(1, round(w.h * sy)))
                  for w in line] for line in self.lines]
        return Page(self.kind, canvas_width, canvas_height, lines)

    def text(self) -> str:
        return "\n".join(" ".join(w.text for w in line) for line in self.lines if line)


def is_candidate(filename: str) -> bool:
    return PurePosixPath(filename).suffix.lower() in OCR_SUFFIXES


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _num(value, default=0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def parse_alto(data: bytes) -> Page:
    root = ET.fromstring(data)
    page_el = next((e for e in root.iter() if _local(e.tag) == "Page"), None)
    width = _num(page_el.get("WIDTH")) if page_el is not None else 0.0
    height = _num(page_el.get("HEIGHT")) if page_el is not None else 0.0
    lines: list[list[Word]] = []
    for line in root.iter():
        if _local(line.tag) != "TextLine":
            continue
        words: list[Word] = []
        for el in line:
            if _local(el.tag) == "String" and el.get("CONTENT"):
                words.append(Word(el.get("CONTENT"), _num(el.get("HPOS")), _num(el.get("VPOS")),
                                  _num(el.get("WIDTH")), _num(el.get("HEIGHT"))))
            elif _local(el.tag) == "HYP" and words and words[-1].text.endswith("-"):
                words[-1].text = words[-1].text[:-1]
        if words:
            lines.append(words)
    if not width and lines:   # no Page size: use the text's extent
        width = max(w.x + w.w for line in lines for w in line)
        height = max(w.y + w.h for line in lines for w in line)
    return Page("alto", width, height, lines)


BBOX = re.compile(r"bbox\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)")


class _Hocr(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.page = (0.0, 0.0)
        self.lines: list[list[Word]] = []
        self.word: list | None = None   # [text, x, y, w, h]
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        box = BBOX.search(a.get("title") or "")
        if "ocr_page" in classes and box:
            self.page = (float(box.group(3)), float(box.group(4)))
        if {"ocr_line", "ocrx_line", "ocr_header", "ocr_caption", "ocr_textfloat"} & set(classes):
            self.lines.append([])
        if "ocrx_word" in classes and box:
            x0, y0, x1, y1 = (float(box.group(i)) for i in range(1, 5))
            self.word = ["", x0, y0, x1 - x0, y1 - y0]
            self.depth = 1
        elif self.word is not None:
            self.depth += 1

    def handle_endtag(self, tag):
        if self.word is None:
            return
        self.depth -= 1
        if self.depth == 0:
            text = self.word[0].strip()
            if text:
                if not self.lines:
                    self.lines.append([])
                self.lines[-1].append(Word(text, *self.word[1:]))
            self.word = None

    def handle_data(self, data):
        if self.word is not None:
            self.word[0] += data


def parse_hocr(data: bytes) -> Page:
    p = _Hocr()
    p.feed(data.decode("utf-8", "replace"))
    lines = [line for line in p.lines if line]
    width, height = p.page
    if not width and lines:
        width = max(w.x + w.w for line in lines for w in line)
        height = max(w.y + w.h for line in lines for w in line)
    return Page("hocr", width, height, lines)


def parse(filename: str, data: bytes) -> Page | None:
    """The page's words, or None if the file isn't ALTO or hOCR (or has no words)."""
    if not is_candidate(filename):
        return None
    head = data[:4096].decode("utf-8", "replace")
    try:
        if re.search(r"<alto\b", head) or "standards/alto" in head:
            page = parse_alto(data)
        elif re.search(r"class=['\"]ocr_(page|line|carea|par)", data[:200_000].decode("utf-8", "replace")):
            page = parse_hocr(data)
        else:
            return None
    except ET.ParseError:
        return None
    return page if page.lines else None


def stem(filename: str) -> str:
    """'p0001_access.tif' and 'p0001.xml' share the stem 'p0001'."""
    s = PurePosixPath(filename).stem.lower()
    return re.sub(r"[._-](access|preservation|master|ocr|alto|hocr|text|txt|img|image)$", "", s)


def pair(images: list, ocr_files: list) -> dict[int, object]:
    """Match OCR files to page images (0-based image index -> OCR file). In order of trust: the same
    content object; the same file-name stem; otherwise page order, but only when the counts match."""
    out: dict[int, object] = {}
    by_co: dict[str, list] = {}
    for f in ocr_files:
        by_co.setdefault(f.content_object, []).append(f)
    for i, img in enumerate(images):
        if by_co.get(img.content_object):
            out[i] = by_co[img.content_object][0]
    if len(out) == len(images):
        return out
    by_stem = {stem(f.filename): f for f in ocr_files}
    for i, img in enumerate(images):
        if i not in out and stem(img.filename) in by_stem:
            out[i] = by_stem[stem(img.filename)]
    if not out and len(ocr_files) == len(images):
        out = dict(enumerate(sorted(ocr_files, key=lambda f: f.filename)))
    return out
