# Guideline Desk

What do the guidelines say? In their own words, with the page.

You ask a question about maternal or newborn care. A local model picks passages from guidelines stored on your machine. Plain code copies them word for word, with document, year, page and licence. If the model picks nothing, the report says `NOT FOUND`.

**A lookup, not a decision tool. Not clinical advice. No patient data. Not affiliated with or endorsed by WHO or any publisher.**

## Status

> As of 10 December 2026: the tests pass on a Mac and on a Dell GB10. The 10 listed guidelines were downloaded and converted on the GB10. In a stand-in test there (`qwen3.8:27b` through Ollama, 20 questions, 5 runs each), 18 questions came out right in all 5 runs and 2 questions that have no answer got a wrong pick in 1 of 5 runs. The questions were written with AI help and not checked by a clinician. It was then run once in Portable Computer on the same GB10 with PPLX 27B: one question (oxytocin dose to prevent postpartum haemorrhage), two tool calls, three quotes, which match PDF pages 12 and 38. That run showed one quote without the sentence saying to use only one of the listed drugs. That is fixed and tested, but the stand-in test and the run were made before the fix. Then 20 questions were run in Portable Computer: see [evaluation](evaluation/README.md). Not run on Windows.

## The card and flowchart (demo)

Each lookup also writes a short card (`out/answer-….html`): the quotes, page, nearest heading and any warning, plus WHO's own tag only when nothing in the answering quotes disagrees, limits it or looks cut off. No quote or label is written by the model. The card does show the question as the model sent it. A question about preventing bleeding after birth also links a fixed flowchart. **Demo only: not checked by a clinician.**

## Try it (no model, no network)

Python 3.9 or newer. No packages to install. On Windows use `python` in place of `python3`.

```bash
git clone https://github.com/spoonie-me/guideline-desk.git
cd guideline-desk
python3 -m unittest discover -s tests
python3 tools/smoke_test.py
```

## Get the guidelines

Apart from the flowchart (see Licences), the repo ships no guideline text. `fetch.py` downloads them to your machine, 10 seconds apart. It needs `pdftotext` (Linux: `sudo apt install poppler-utils`, Mac: `brew install poppler`). Fetching on Windows is untested: you would need a Poppler build with `pdftotext` on your PATH.

```bash
python3 fetch.py --list
python3 fetch.py --all
```

A file is stored only if its licence is printed in its own first pages.

## Add it to Portable Computer

1. Settings > Local Inference: download PPLX 27B. Pick it under Local in the model menu.
2. Settings > MCP servers > Add server > Local (stdio). Name: `guideline-desk`. Command: the full path to Python. Argument: the full path to `server.py`.
3. For the real guidelines, add a second argument: the full path to the `library` folder (or set `GUIDELINE_DESK_DIR`). Without it, the made-up demo is used.
4. Optional: add `skill/guideline-desk/SKILL.md` as a skill, so the model follows the lookup steps without the long prompt below. The test runs used the prompt.

Ask: `Use only the Guideline Desk tools. Question: When is the first follow-up visit after birth? Report exactly what the tool returns. Do not search the web and do not add any text of your own.`

Perplexity asks you to confirm adding the server (the window must be in front) and again before each tool use. Read the report file in `out/` inside the folder given as the second argument. The chat answer is written by the model. The report is written by the code.

## How it works

1. Code splits each guideline into blocks of text and keeps the page and the nearest heading. Blocks that cannot stand alone (a list, a verdict, a sentence running onto the next page) are joined to what comes before.
2. A word search picks up to 20 candidate passages.
3. The model sends back only passage ids, at most 5, marked `ANSWERS` or `RELATED`.
4. Code copies those passages into the report. An id that was not offered is a `BAD PICK` and is ignored.

## What it cannot do

- It can miss the right passage. The search matches words, not meaning. `NOT FOUND` does not mean the guidelines are silent.
- The model can pick a passage that does not fit the question.
- A quote is a block of text. It can hold more than one paragraph, or only part of one. The lines around it can change its meaning. Read the page.
- A numbered list can still be separated from the sentence that introduces it. Read the page before acting on a list of options.
- The nearest heading is a guess from the layout.
- About a quarter of passages carry a "may be cut off" warning, often lists and table pieces.
- Text comes from PDF conversion. Tables and two-column pages can come out in the wrong order. Check numbers against the PDF.
- Tables are not removed. Short figure captions, contents lines, and blocks that start with a source credit are.
- It does not check for newer versions. Look at the publisher's page.
- It does not include a children's pocket book or any guideline whose own pages do not print an open licence, so newborn care has gaps.
- Guidelines from different countries can give different doses. Check which document a quote is from.
- English only.
- Older and newer guidelines can disagree. A warning is shown only for documents it has been written for.
- Patient-detail detection catches some dates, long numbers and titles with names, not all.

## What leaves the machine

Only `fetch.py` uses the network, to download from `iris.who.int` and `static.info.content.health.nz`. The server makes no network calls. It reads its own files and `corpus/`, and writes only to `out/` inside the guideline folder. It does not control what Portable Computer itself sends: keep the local model selected and decline cloud steps.

## Licences

Code: Apache 2.0. Guideline text is not part of this repo and keeps its publisher's licence. Most WHO documents listed here are CC BY-NC-SA 3.0 IGO: non-commercial, share-alike, cite the source. The New Zealand guideline is CC BY 4.0. `flowchart/pph-prevention.html` is adapted from the 2025 WHO postpartum haemorrhage guideline and is under CC BY-NC-SA 3.0 IGO, not Apache. WHO has not endorsed it. The demo guideline is invented.

Built with AI coding help.
