"""The one-screen card. Written by code: quotes copied, nothing summarised, no model-written text."""
import html
import re

VERDICT = re.compile(r"\((Not recommended|Recommended|Context-specific recommendation)[^()]*\)\s*$")
BARE_VERDICT = re.compile(r"\b(Not recommended|Recommended|Context-specific recommendation)\s*$")
LABELS = {"QUOTES FOUND": "Quotes found", "NO DIRECT ANSWER (related passages only)": "No direct answer",
          "NOT FOUND": "Not found", "Recommended": "Recommended", "Not recommended": "Not recommended",
          "Context-specific recommendation": "Only in some settings"}
DEMO = "DEMO. Not checked by a clinician. Not for patient care. Not made or endorsed by WHO."


def verdict(answers):
    """WHO's own tag, only when the answering quotes that carry one agree."""
    marked = [m.group(1) for m in (VERDICT.search(p["text"]) for p in answers) if m]
    other = [m.group(1) for m in (BARE_VERDICT.search(p["text"]) for p in answers) if m]
    return marked[0] if marked and len(set(marked + other)) == 1 else ""


def render(result, question, quotes, flowchart):
    """quotes: [(passage, meta, role, where)]. question is None if it is not to be shown."""
    e = html.escape
    tag = verdict([p for p, _, role, _ in quotes if role == "ANSWERS"])
    out = ["<!doctype html><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
           "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">",
           "<title>Guideline Desk</title><style>body{font:18px/1.5 system-ui,sans-serif;max-width:40em;margin:0 auto;"
           "padding:16px;background:#fff;color:#111}.demo{background:#ffe08a;padding:10px 14px;font-size:15px;"
           "font-weight:600;border-radius:8px}h1{font-size:30px;margin:18px 0 4px}.tag{display:inline-block;"
           "padding:6px 14px;border-radius:8px;font-weight:700;border:2px solid}.Recommended{background:#dcf2dc;"
           "color:#14501a}.Not{background:#fbdede;color:#7a1212}.Context-specific{background:#fff1cc;color:#6b4a00}"
           "article{border:1px solid #bbb;border-radius:12px;padding:14px;margin:14px 0}blockquote{margin:0;"
           "font-size:20px}small{color:#444;"
           "display:block;margin-top:8px}.warn{color:#7a1212}</style>",
           f"<p class='demo'>{e(DEMO)}</p>"]
    if question is not None:
        out.append(f"<p>{e(question)}</p>")
    out.append(f"<h1>{e(LABELS[result])}</h1>")
    if tag:
        out.append(f"<p>WHO marks a quoted passage: <span class='tag {tag.split()[0]}'>{e(LABELS[tag])}</span></p>")
    for passage, meta, role, where in quotes:
        out.append("<article>" + ("<small>Related, not a direct answer</small>" if role == "RELATED" else "")
                   + f"<blockquote lang='en'>{e(passage['text'])}</blockquote>")
        link = meta["source_url"]
        shown = f"{e(str(meta['title']))}, {e(str(meta['year']))}, {e(where)}. {e(str(meta['licence']))}"
        out.append(f"<small>{shown}" + (f" · <a href='{e(link)}'>Open the guideline</a>"
                                        if link.startswith("https://") else "") + "</small>")
        if meta.get("note"):
            out.append(f"<small class='warn'>Warning about this document: {e(str(meta['note']))}</small>")
        if passage["fragment"]:
            out.append("<small class='warn'>May be cut off. Read the page before using it.</small>")
        out.append("</article>")
    if not quotes:
        out.append("<p>No passage was picked. That does not mean the guidelines are silent.</p>")
    if flowchart:
        out.append(f"<p><a href='{e(flowchart)}'>Flowchart: preventing bleeding after birth</a></p>")
    return "".join(out) + "\n"
