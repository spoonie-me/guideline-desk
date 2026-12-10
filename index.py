"""Split guideline text into passages and rank them for a question. Plain code, no model, no network."""
import hashlib
import math
import re
from collections import Counter

PAGE = re.compile(r"^\[\[page (\d+)\]\]$")
NUMBERED = re.compile(r"^(?:(?:chapter|section|part|annex)\s+\d+|\d+(?:\.\d+)*\.?)\s+[A-Z]", re.I)
CREDIT = re.compile(r"^(?:source|reproduced (?:from|with)|adapted (?:from|with))\b", re.I)
CAPTION = re.compile(r"^(?:fig\.|figure)\s*\d", re.I)
MAX_WORDS = 250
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


def running_lines(all_pages):
    """Headers and footers: the same line (digits ignored) at the top or bottom of many pages."""
    seen = Counter()
    for _, lines in all_pages:
        full = [line for line in lines if line]
        seen.update({re.sub(r"\d+", "#", line) for line in full[:2] + full[-2:]})
    limit = max(4, len(all_pages) // 5)
    return {line for line, count in seen.items() if count >= limit}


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
    if len(block) > 2 or len(words) > 14 or text[-1] in ".,;:":
        return False
    return bool(NUMBERED.match(text)) or (len(words) <= 9 and text[0].isupper() and not re.search(r"\d", text))


def split_long(text):
    if len(text.split()) <= MAX_WORDS:
        return [text]
    parts, current = [], []
    for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z(•])", text):
        if current and sum(len(s.split()) for s in current) + len(sentence.split()) > MAX_WORDS:
            parts.append(" ".join(current))
            current = []
        current.append(sentence)
    return parts + [" ".join(current)]


def passages(doc_id, text):
    """Every passage of one document, in order. The same text gives the same ids."""
    all_pages = pages(text)
    drop = running_lines(all_pages)
    out, seen, numbered, heading = [], Counter(), "", ""
    for page, lines in all_pages:
        kept = [line for line in lines if re.sub(r"\d+", "#", line) not in drop and not re.fullmatch(r"[\divxlc]+", line)]
        for block in blocks(kept):
            whole = join(block)
            # Third-party credits and figure captions are left out (their reuse terms can differ).
            if CAPTION.match(whole) or any(CREDIT.match(line) for line in block) or re.search(r"\.{5,}", whole):
                continue
            if is_heading(block):
                if NUMBERED.match(whole):
                    numbered, heading = whole, ""
                else:
                    heading = whole
                continue
            if len(whole.split()) < 4:
                continue
            parts = split_long(whole)
            for number, part in enumerate(parts, 1):
                digest = hashlib.sha256(f"{doc_id}|{page}|{part}".encode()).hexdigest()[:8]
                seen[digest] += 1
                out.append({"id": f"{doc_id}-p{page}-{digest}" + (f"-{seen[digest]}" if seen[digest] > 1 else ""),
                            "doc": doc_id, "page": page, "text": part,
                            "heading": " > ".join(h for h in (numbered, heading) if h),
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
            key = " ".join(re.findall(r"[a-z0-9<>=≤≥.%]+", item["text"].lower()))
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
