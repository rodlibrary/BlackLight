"""Recognize OCR files and turn them into plain text.

Preservica can hold a page's text as a plain .txt file, as ALTO XML (text with word positions and,
usually, a confidence score per word), or as hOCR (the same in HTML). Which one a collection has
depends on how it was digitized, so the packager looks for all three.
"""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import PurePosixPath

TEXT_SUFFIXES = {".txt"}
ALTO_SUFFIXES = {".alto", ".xml"}
HOCR_SUFFIXES = {".hocr", ".html", ".htm", ".xhtml"}

# Which kind wins when an item has several: ALTO and hOCR carry word confidence (so the dataset can
# report likely error rates) and the plain text is usually made from them. A collection whose .txt
# files were corrected by hand should use --prefer txt.
PREFERENCE = ("alto", "hocr", "txt")


@dataclass
class PageText:
    text: str
    kind: str                       # txt | alto | hocr
    words: int
    confidence: float | None = None  # mean word confidence, 0 to 1, when the OCR records it


def kind_from_name(filename: str) -> str | None:
    """A first guess from the file name; ALTO and hOCR are confirmed from the content."""
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix in TEXT_SUFFIXES:
        return "txt"
    if suffix in ALTO_SUFFIXES:
        return "alto?"
    if suffix in HOCR_SUFFIXES:
        return "hocr?"
    return None


def kind_from_content(data: bytes) -> str | None:
    head = data[:4096].decode("utf-8", "replace")
    if re.search(r"<alto\b", head) or "standards/alto" in head:
        return "alto"
    if re.search(r"class=['\"]ocr_(page|line|carea|par)", data[:200_000].decode("utf-8", "replace")):
        return "hocr"
    return None


def decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def normalize(text: str) -> str:
    """Unix line ends, no trailing spaces, at most one blank line in a row."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in text.split("\n")]
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return out + "\n" if out else ""


def word_count(text: str) -> int:
    return len(re.findall(r"\w+", text))


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def alto_text(data: bytes) -> PageText:
    """ALTO (any version): String CONTENT in reading order, a line per TextLine, a blank line per
    TextBlock; HYP hyphenation joined; mean of the WC (word confidence) attributes."""
    root = ET.fromstring(data)
    blocks: list[str] = []
    confidences: list[float] = []
    for block in root.iter():
        if _local(block.tag) != "TextBlock":
            continue
        lines = []
        for line in block.iter():
            if _local(line.tag) != "TextLine":
                continue
            parts: list[str] = []
            for el in line:
                name = _local(el.tag)
                if name == "String":
                    parts.append(el.get("CONTENT", ""))
                    if el.get("WC"):
                        try:
                            confidences.append(float(el.get("WC")))
                        except ValueError:
                            pass
                elif name == "SP":
                    parts.append(" ")
                elif name == "HYP":
                    if parts and parts[-1].endswith("-"):   # some OCR keeps the hyphen in CONTENT as well
                        parts[-1] = parts[-1][:-1]
                    parts.append("\u00ad")   # soft hyphen: joined with the next line below
            lines.append("".join(parts).strip())
        blocks.append("\n".join(x for x in lines if x))
    text = "\n\n".join(b for b in blocks if b)
    text = re.sub("\u00ad\n", "", text).replace("\u00ad", "-")
    text = normalize(text)
    conf = round(sum(confidences) / len(confidences), 3) if confidences else None
    return PageText(text=text, kind="alto", words=word_count(text), confidence=conf)


class _HocrParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines: list[list[str]] = []
        self.in_word = 0
        self.word = ""
        self.confidences: list[float] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if "ocr_line" in classes or "ocrx_line" in classes or "ocr_header" in classes:
            self.lines.append([])
        if "ocrx_word" in classes:
            self.in_word += 1
            self.word = ""
            m = re.search(r"x_wconf\s+(\d+(?:\.\d+)?)", a.get("title") or "")
            if m:
                self.confidences.append(float(m.group(1)) / 100)
        elif self.in_word:
            self.in_word += 1

    def handle_endtag(self, tag):
        if self.in_word:
            self.in_word -= 1
            if self.in_word == 0 and self.word.strip():
                if not self.lines:
                    self.lines.append([])
                self.lines[-1].append(self.word.strip())

    def handle_data(self, data):
        if self.in_word:
            self.word += data


def hocr_text(data: bytes) -> PageText:
    parser = _HocrParser()
    parser.feed(decode_text(data))
    text = normalize("\n".join(" ".join(words) for words in parser.lines if words))
    conf = round(sum(parser.confidences) / len(parser.confidences), 3) if parser.confidences else None
    return PageText(text=html.unescape(text), kind="hocr", words=word_count(text), confidence=conf)


def page_text(filename: str, data: bytes) -> PageText | None:
    """Plain text from one OCR file, or None if it isn't one."""
    guess = kind_from_name(filename)
    if guess is None:
        return None
    if guess == "txt":
        text = normalize(decode_text(data))
        return PageText(text=text, kind="txt", words=word_count(text))
    kind = kind_from_content(data)
    try:
        if kind == "alto":
            return alto_text(data)
        if kind == "hocr":
            return hocr_text(data)
    except ET.ParseError:
        return None
    return None
