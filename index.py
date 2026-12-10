"""Split guideline text into passages and rank them for a question. Plain code, no model, no network."""
import hashlib
import math
import re
from collections import Counter

PAGE = re.compile(r"^\[\[page (\d+)\]\]$")
NUMBERED = re.compile(r"^(?:(?:Chapter|CHAPTER|Section|SECTION|Part|PART|Annex|ANNEX)\s+\d+|\d+(?:\.\d+)*\.?)\s+[A-Z]")
CREDIT = re.compile(r"^(?:sources?:|(?:reproduced|adapted) (?:with permission|from:))", re.I)
CAPTION = re.compile(r"^(?:Fig\.|Figure)\s*\d")
# A line with any of these can carry a verdict or a dose. It is never treated as a header, footer or heading.
CARRIES = re.compile(r"(?i)\b(?:not|no|never|avoid|stop|only|unless|except|recommended|mg|mcg|ml|iu|kg|units?|hours?|"
                     r"days?|weeks?|minutes?|daily|dose)\b|[µμ%<>≤≥]|\d\s*g\b")
BULLET = re.compile(r"^(?:[\u25a0•▪●◦–—·*-]\s|\(?[a-z]\)\s|\(?[ivx]+\)\s)")
FOLIO = re.compile(r"\d{1,4}|(?=[ivxl])x{0,3}l?x{0,3}(?:ix|iv|v?i{0,3})")
ENDS = re.compile(r"[.!?)\]”\"'][\d,–-]*$")
MAX_WORDS = 250
MAX_JOINED = 600  # words. Tables have no full stops and would otherwise join without end
HEADING_REACH = 2  # pages. An older heading is more likely wrong than useful
STOP = set("a an and are as at be been by can do does for from has have how i if in is it its may not of on or "
           "should that the their there these this to was we were what when which who will with would".split())


def clean(line):
    return " ".join(line.split())


def pages(text):
    """[(page number, [lines])]. Text before the first marker counts as page 1."""
    found = [(1, [])]
    for line in text.splitlines():
        marker = PAGE.match(line.strip())
        if marker:
            found.append((int(marker.group(1)), []))
        else:
            found[-1][1].append(clean(line))
    return [(number, lines) for number, lines in found if any(lines)]


def edges(lines):
    """Positions of the first and last printed line of a page."""
    full = [i for i, line in enumerate(lines) if line]
    return {full[0], full[-1]} if full else set()


def running_lines(all_pages):
    """Headers and footers: the same line (digits ignored) first or last on many pages."""
    seen = Counter()
    for _, lines in all_pages:
        seen.update({re.sub(r"\d+", "#", lines[i]) for i in edges(lines) if not CARRIES.search(lines[i])})
    limit = max(4, len(all_pages) * 35 // 100)
    return {line for line, count in seen.items() if count >= limit}


def without_furniture(lines, drop):
    """Take out running headers, footers and page numbers, only where they stand apart at the edge of a page."""
    lines = list(lines)
    for _ in range(2):  # a footer and a page number can both sit there
        for i in edges(lines):
            alone = (i == 0 or not lines[i - 1]) and (i == len(lines) - 1 or not lines[i + 1])
            if alone and (re.sub(r"\d+", "#", lines[i]) in drop or FOLIO.fullmatch(lines[i])):
                lines[i] = ""
    return lines


def blocks(lines):
    block = []
    for line in lines:
        if line:
            block.append(line)
        elif block:
            yield block
            block = []
    if block:
        yield block


def join(block):
    """Join printed lines. A line ending in a hyphen keeps the hyphen: we never guess how a word was broken."""
    text = block[0]
    for line in block[1:]:
        text += line if re.search(r"\w-$", text) else " " + line
    return text


def is_heading(block):
    text = join(block)
    words = text.split()
    # "9.2 A drug name. (Strong recommendation)" is a recommendation, not a heading.
    if len(block) > 2 or len(words) > 14 or text[-1] in ".,;:" or CARRIES.search(text) or re.search(r"\.\s*\(.*\)$", text):
        return False
    return bool(NUMBERED.match(text)) or (len(words) <= 9 and text[0].isupper() and not re.search(r"\d", text))


# A sentence that opens a list, possibly followed by words from a table's side columns.
LIST_OPEN = re.compile(r":(\s+(Not recommended|Context-specific recommendation|Recommended|Updated|Revalidated|Edited))*$")
FIRST_SUB_ITEM = re.compile(r"^\d+\.1(?!\d)")
SUB_ITEM = re.compile(r"^(\d+)\.(\d+)\s+[A-Z]")


def next_in_list(previous, text):
    """True if text is item N.M of a list whose opening words and item N.(M-1) are in previous."""
    item = SUB_ITEM.match(text)
    if not item or int(item.group(2)) < 2:
        return False
    before = rf"(?<![\d.]){item.group(1)}\.{int(item.group(2)) - 1}(?![\d.])"
    return bool(re.search(rf":.*{before}", previous))


def belongs_to(previous, text):
    """True if this block cannot be read without the one before it."""
    return (text[0].islower() or text[0] == "(" or len(text.split()) < 4 or bool(BULLET.match(text))
            or not ENDS.search(previous))


def split_long(text):
    """Only plain prose is split. A list stays with the words that introduce it."""
    if len(text.split()) <= MAX_WORDS or ":" in text or "•" in text:
        return [text]
    parts, current = [], []
    for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z(])", text):
        if current and sum(len(s.split()) for s in current) + len(sentence.split()) > MAX_WORDS:
            parts.append(" ".join(current))
            current = []
        current.append(sentence)
    return parts + [" ".join(current)]


def units(text):
    """Blocks of one document with page range and nearest heading, joined where one needs the other."""
    all_pages = pages(text)
    drop = running_lines(all_pages)
    out, numbered, heading, open_unit = [], ("", 0), ("", 0), False
    for page, lines in all_pages:
        for block in blocks(without_furniture(lines, drop)):
            whole = join(block)
            # Third-party credits and figure captions are left out (their reuse terms can differ).
            caption = CAPTION.match(whole) and not ENDS.search(whole) and len(whole.split()) < 30
            if CREDIT.match(block[0]) or caption or re.search(r"\.{5,}", whole):
                continue
            previous = out[-1] if open_unit else None
            near = previous and page - previous["end_page"] <= 1
            unfinished = near and not ENDS.search(previous["text"])
            if is_heading(block) and not (unfinished and previous["text"].endswith(":")):
                if NUMBERED.match(whole):
                    numbered, heading = (whole, page), ("", 0)
                else:
                    heading = (whole, page)
                open_unit = False
                continue
            # "7.1" keeps the "7. ... only one of the following:" above it, across a table's side column.
            between = []
            if FIRST_SUB_ITEM.match(whole) and out:
                # The side column's label can be its own short block between the two.
                label = len(out) > 1 and len(out[-1]["text"].split()) <= 12 and not ENDS.search(out[-1]["text"])
                lead = out[-2] if label else out[-1]
                if page - lead["end_page"] <= 1 and LIST_OPEN.search(lead["text"]):
                    between = [out.pop()["text"]] if label else ([] if open_unit or not heading[0] else [heading[0]])
                    previous, near, open_unit = lead, True, True
            if next_in_list(out[-1]["text"] if out else "", whole) and page - out[-1]["end_page"] <= 1:
                previous, near = out[-1], True
                between = [heading[0]] if not open_unit and heading[0] else []
                open_unit = True
            if (near and (between or next_in_list(previous["text"], whole) or belongs_to(previous["text"], whole))
                    and len(previous["text"].split()) + len(whole.split()) <= MAX_JOINED):
                previous["text"] = join([previous["text"], *between, whole])
                previous["end_page"] = page
            else:
                path = " > ".join(h for h, seen in (numbered, heading) if h and page - seen <= HEADING_REACH)
                out.append({"page": page, "end_page": page, "text": whole, "heading": path})
                open_unit = True
    return out


def passages(doc_id, text):
    """Every passage of one document, in order. The same text gives the same ids."""
    out, seen = [], Counter()
    for unit in units(text):
        parts = split_long(unit["text"])
        for number, part in enumerate(parts, 1):
            digest = hashlib.sha256(f"{doc_id}|{unit['page']}|{part}".encode()).hexdigest()[:8]
            seen[digest] += 1
            out.append({"id": f"{doc_id}-p{unit['page']}-{digest}" + (f"-{seen[digest]}" if seen[digest] > 1 else ""),
                        "doc": doc_id, "page": unit["page"], "end_page": unit["end_page"], "text": part,
                        "heading": unit["heading"],
                        "fragment": bool(BULLET.match(part)) or part[0].islower() or not ENDS.search(part),
                        "part": f"{number} of {len(parts)}" if len(parts) > 1 else ""})
    return out


def stem(word):
    for end, replacement in (("ies", "y"), ("ing", ""), ("ed", ""), ("es", "e"), ("s", "")):
        if word.endswith(end) and len(word) - len(end) >= 3 and not (end == "s" and word.endswith("ss")):
            return word[:-len(end)] + replacement
    return word


def terms(text):
    return [stem(w) for w in re.findall(r"[a-z0-9]+", text.lower().replace("æ", "ae")) if w not in STOP]


class Index:
    """BM25 ranking. Passages with identical text are shown once, newest document first."""

    def __init__(self, items, years):
        unique = {}
        for item in sorted(items, key=lambda p: -years.get(p["doc"], 0)):
            key = " ".join(item["text"].split())  # only truly identical words are merged
            if key in unique:
                if item["doc"] != unique[key]["doc"] and item["doc"] not in unique[key]["also_in"]:
                    unique[key]["also_in"].append(item["doc"])
            else:
                unique[key] = dict(item, also_in=[])
        self.items = list(unique.values())
        self.counts = [Counter(terms(p["text"] + " " + p["heading"])) for p in self.items]
        self.lengths = [sum(c.values()) for c in self.counts]
        self.average = sum(self.lengths) / max(1, len(self.lengths))
        self.frequency = Counter(t for c in self.counts for t in c)

    def search(self, question, limit=20):
        wanted, total, scored = set(terms(question)), len(self.items), []
        for position, (count, length) in enumerate(zip(self.counts, self.lengths)):
            score = 0.0
            for term in wanted & count.keys():
                rarity = math.log(1 + (total - self.frequency[term] + 0.5) / (self.frequency[term] + 0.5))
                score += rarity * count[term] * 2.2 / (count[term] + 1.2 * (0.25 + 0.75 * length / self.average))
            if score:
                scored.append((-score, position))
        return [self.items[position] for _, position in sorted(scored)[:limit]]
