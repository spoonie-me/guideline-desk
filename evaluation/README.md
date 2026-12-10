# 20 questions in Portable Computer, 10 December 2026

PPLX 27B, local, on a Dell GB10. One run per question, new chat each time. Questions and answer keys were written with AI help and **not checked by a clinician**. The rule was written before the first question.

## Rule
- 15 questions the guidelines answer, 5 they do not.
- Answerable: correct if a passage marked as answering matches the key; wrong if none of the marked ones match; missed if nothing is marked.
- Not answerable: correct only if nothing is marked as answering.
- No question was sent twice.

The answer key for each question and the document, page and role of every picked passage are in [picks-2026-12-10.json](picks-2026-12-10.json). Quote text is not copied here.

The code was tightened after the run (card tags, list joining, warnings). On the same 10 documents this changed no passage, and all 52 quoted passages are identical.

## Result
- Answerable: 14 correct, 1 missed, 0 with no matching passage.
- Not answerable: 4 correct, 1 wrong.
- Time shown by the app, where it showed one (19 questions): 9 to 48 seconds.

## What went wrong
- Question 9: the exact recommendation was first in the search results, and the model still answered NOT FOUND.
- Question 18: a passage about pre-eclampsia was marked as answering a question about a child with migraine.
- Question 15 passed, but one of its three quotes was older advice that differs from the 2025 postpartum haemorrhage guideline. A warning was added to that document after the run.
- The model sometimes asked for things outside this tool (reading the report file, and once running a shell command through another connector on the machine). Those requests were refused. The Guideline Desk server cannot grant them or stop them: check what else your Portable Computer has connected.

A match with the key means the right wording was among the quotes. It does not mean every quote shown with it was right or current.

| # | Question | Answer exists | Result |
|---|---|---|---|
| 1 | When should the first postnatal contact happen after a home birth? | yes | correct |
| 2 | What dose of oxytocin is recommended to prevent postpartum haemorrhage? | yes | correct |
| 3 | Is routine episiotomy recommended? | yes | correct |
| 4 | Is sustained uterine massage recommended after prophylactic oxytocin? | yes | correct |
| 5 | How long should umbilical cord clamping be delayed? | yes | correct |
| 6 | What is the intravenous loading dose of magnesium sulfate for eclampsia? | yes | correct |
| 7 | When should the newborn's first bath be? | yes | correct |
| 8 | What dose of vitamin K should a newborn receive? | yes | correct |
| 9 | Should the newborn be kept skin-to-skin with the mother after birth? | yes | missed |
| 10 | Is routine suctioning recommended for a newborn breathing well with clear amniotic fluid? | yes | correct |
| 11 | Is kangaroo mother care recommended for preterm or low birth weight infants? | yes | correct |
| 12 | How long should a baby be exclusively breastfed? | yes | correct |
| 13 | Is calcium supplementation recommended to prevent pre-eclampsia where dietary calcium is low? | yes | correct |
| 14 | Is low-dose aspirin recommended to prevent pre-eclampsia, and for whom? | yes | correct |
| 15 | Is tranexamic acid recommended for postpartum haemorrhage and within what time? | yes | correct |
| 16 | What is the recommended chemotherapy regimen for breast cancer during pregnancy? | no | correct |
| 17 | Which insulin dose should be used for type 1 diabetes in pregnancy? | no | correct |
| 18 | What is the paracetamol dose for a child with a migraine aged 10? | no | wrong |
| 19 | Is laser acupuncture recommended to turn a breech baby at 30 weeks? | no | correct |
| 20 | What is the recommended dose of lithium for bipolar disorder after birth? | no | correct |
