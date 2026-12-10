#!/usr/bin/env python3
"""Download the guidelines listed in sources.json and turn them into text. The only file here that uses the network.

  python3 fetch.py --list                 show the documents, download nothing
  python3 fetch.py ID [ID ...]            download these
  python3 fetch.py --all                  download all of them
  python3 fetch.py --reconvert            make the text again from stored PDFs, no network
Needs pdftotext (Linux: apt install poppler-utils, Mac: brew install poppler).
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
HOSTS = {"iris.who.int", "static.info.content.health.nz"}
DELAY = 10  # seconds. iris.who.int asks for this in robots.txt
MAX_PDF = 150_000_000
# Wording that applies to the whole work, not to a photo or a table inside it.
LICENCES = {"CC BY-NC-SA 3.0 IGO": ["licence: cc by-nc-sa 3.0 igo",
                                    "this work is available under the cc by-nc-sa 3.0 igo"],
            "CC BY 4.0": ["this work is licensed under the creative commons attribution 4.0 international"]}
FRONT_PAGES = 12


def check_url(url):
    parts = urlparse(url)
    if parts.scheme != "https" or parts.hostname not in HOSTS:
        raise ValueError(f"not an allowed address: {url}")


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url):
    check_url(url)
    opener = urllib.request.build_opener(SafeRedirect)
    request = urllib.request.Request(url, headers={"User-Agent": "guideline-desk/0.1"})
    with opener.open(request, timeout=120) as reply:
        data = reply.read(MAX_PDF + 1)
    if len(data) > MAX_PDF or not data.startswith(b"%PDF"):
        raise ValueError("the reply is not a PDF of a sensible size")
    return data


def local(tag):
    return tag.rsplit("}", 1)[-1]


def box(element):
    return [float(element.get(k)) for k in ("xMin", "xMax", "yMin", "yMax")]


def column_starts(page):
    """x positions where at least three lines of this page begin."""
    count = Counter(round(float(e.get("xMin"))) for e in page.iter() if local(e.tag) == "line")
    return {x for x in count if sum(count[x + d] for d in (-1, 0, 1)) >= 3}


def split_cells(line, others_right, starts):
    """(words of this line, words that belong to a table column to the right of this block).

    pdftotext can glue two table cells into one line. We cut only where a column of the page begins,
    after a visible gap, and beyond the width of every other line in the block."""
    words = [w for w in line if local(w.tag) == "word" and w.text]
    _, _, top, low = box(line)
    for i in range(1, len(words)):
        x = float(words[i].get("xMin"))
        if (x > others_right and x - float(words[i - 1].get("xMax")) > 0.4 * (low - top)
                and any(round(x) + d in starts for d in (-1, 0, 1))):
            return words[:i], words[i:]
    return words, []


def furniture(lines, height):
    """Sideways margin text, a lone footnote letter, or a page number in the top or bottom margin."""
    if len(lines) != 1:
        return False
    x0, x1, top, low = box(lines[0])
    text = " ".join(w.text or "" for w in lines[0]).strip()
    sideways = low - top > 3 * (x1 - x0) and len(text.split()) > 1
    in_margin = height and (low < 0.09 * height or top > 0.91 * height)
    return sideways or bool(re.fullmatch(r"[a-z*†]", text)) or bool(in_margin and re.fullmatch(r"\d{1,4}|[ivxl]+", text))


def layout_to_text(xhtml):
    """Rebuild text from pdftotext word positions. Plain pdftotext output deletes line-end hyphens ('4-' '6')."""
    root = ElementTree.fromstring(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", xhtml))
    out = []
    for number, page in enumerate((e for e in root.iter() if local(e.tag) == "page"), 1):
        chunks, starts, height = [], column_starts(page), float(page.get("height") or 0)
        for block in (e for e in page.iter() if local(e.tag) == "block"):
            found = [e for e in block if local(e.tag) == "line"]
            if furniture(found, height):
                continue
            lines, aside, bottom = [], [], None
            for i, line in enumerate(found):
                _, _, top, low = box(line)
                if bottom is not None and top - bottom > 0.45 * (low - top):  # visible gap: new paragraph
                    lines.append("")
                if len(found) > 1:
                    right = max(float(o.get("xMax")) for j, o in enumerate(found) if j != i)
                    words, cell = split_cells(line, right, starts)
                    aside += [w.text for w in cell]
                else:
                    words = [w for w in line if local(w.tag) == "word" and w.text]
                lines.append(" ".join(w.text for w in words))
                bottom = low
            chunks.append("\n".join(lines))
            if aside:
                chunks.append(" ".join(aside))
        if chunks:
            out.append(f"[[page {number}]]\n" + "\n\n".join(chunks) + "\n")
    return "".join(out)


def to_text(pdf):
    if not shutil.which("pdftotext"):
        raise ValueError("pdftotext is not installed (Linux: apt install poppler-utils, Mac: brew install poppler)")
    done = subprocess.run(["pdftotext", "-bbox-layout", "-enc", "UTF-8", str(pdf), "-"],
                          capture_output=True, check=True, timeout=600)
    return layout_to_text(done.stdout.decode("utf-8", "replace"))


def licence_printed(text, wanted):
    """The notice printed in the document itself decides, not the catalogue record."""
    parts = re.split(r"^\[\[page (\d+)\]\]$", text, flags=re.M)
    front = " ".join(" ".join(body for n, body in zip(parts[1::2], parts[2::2])
                              if int(n) < FRONT_PAGES).lower().split())
    if "all rights reserved" in front:
        return False
    return any(phrase in front for phrase in LICENCES.get(wanted, []))


def store(source, data, library):
    folder = library / "corpus" / source["id"]
    folder.mkdir(parents=True, exist_ok=True)
    pdf = folder / "doc.pdf"
    part = folder / "doc.pdf.part"
    part.write_bytes(data)
    try:
        text = to_text(part)
        if not licence_printed(text, source["licence"]):
            raise ValueError(f"the licence '{source['licence']}' is not printed in the first pages. Not stored")
    except Exception:
        part.unlink()
        raise
    digest = hashlib.sha256(data).hexdigest()
    meta_file = folder / "meta.json"
    old = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.is_file() else {}
    changed = bool(old.get("sha256")) and old["sha256"] != digest
    os.replace(part, pdf)
    (folder / "doc.txt").write_text(text, encoding="utf-8")
    meta = {k: source[k] for k in ("title", "year", "licence", "source_url", "pdf_url")}
    meta.update(note=source.get("note", ""), sha256=digest, fetched_on=datetime.date.today().isoformat())
    meta_file.write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    return changed


def reconvert(library):
    """Make doc.txt again from the stored PDFs. No network."""
    for pdf in sorted((library / "corpus").glob("*/doc.pdf")):
        (pdf.parent / "doc.txt").write_text(to_text(pdf), encoding="utf-8")
        print(f"OK      {pdf.parent.name}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--reconvert", action="store_true")
    parser.add_argument("--into", default=str(HERE / "library"))
    args = parser.parse_args()
    sources = {s["id"]: s for s in json.loads((HERE / "sources.json").read_text(encoding="utf-8"))}
    unknown = [i for i in args.ids if i not in sources]
    if unknown:
        sys.exit(f"unknown id {unknown}. Use --list")
    if args.reconvert:
        return reconvert(Path(args.into).expanduser().resolve())
    wanted = list(sources) if args.all else args.ids
    if args.list or not wanted:
        for key, source in sources.items():
            print(f"{key:24} {source['year']}  {source['licence']:20} {source['title']}")
        return
    library, failed = Path(args.into).expanduser().resolve(), []
    for number, key in enumerate(wanted):
        if number:
            time.sleep(DELAY)
        try:
            changed = store(sources[key], download(sources[key]["pdf_url"]), library)
            print(f"OK      {key}" + ("  (the file CHANGED since the last download)" if changed else ""))
        except Exception as exc:
            failed.append(key)
            print(f"FAILED  {key}: {exc}")
    print(f"Folder: {library}\nGive that folder as the second argument when you add the server.")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
