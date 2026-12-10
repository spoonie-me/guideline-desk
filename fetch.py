#!/usr/bin/env python3
"""Download the guidelines listed in sources.json and turn them into text. The only file here that uses the network.

  python3 fetch.py --list                 show the documents, download nothing
  python3 fetch.py ID [ID ...]            download these
  python3 fetch.py --all                  download all of them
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


def layout_to_text(xhtml):
    """Rebuild text from pdftotext word positions. Plain pdftotext output deletes line-end hyphens ('4-' '6')."""
    root = ElementTree.fromstring(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", xhtml))
    out = []
    for number, page in enumerate((e for e in root.iter() if local(e.tag) == "page"), 1):
        chunks = []
        for block in (e for e in page.iter() if local(e.tag) == "block"):
            lines, bottom = [], None
            for line in (e for e in block if local(e.tag) == "line"):
                top, low = float(line.get("yMin")), float(line.get("yMax"))
                if bottom is not None and top - bottom > 0.45 * (low - top):  # visible gap: new paragraph
                    lines.append("")
                words = " ".join(w.text for w in line if local(w.tag) == "word" and w.text)
                lines.append(words)
                bottom = low
            chunks.append("\n".join(lines))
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--into", default=str(HERE / "library"))
    args = parser.parse_args()
    sources = {s["id"]: s for s in json.loads((HERE / "sources.json").read_text(encoding="utf-8"))}
    unknown = [i for i in args.ids if i not in sources]
    if unknown:
        sys.exit(f"unknown id {unknown}. Use --list")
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
    print(f"Folder: {library}\nSet GUIDELINE_DESK_DIR to that folder when you add the server.")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
