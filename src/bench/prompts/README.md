# Prompts

DRAFT: to be read and approved by the legal expert before the study (see docs/analysis-plan.md).

- These files only seed the database. After the first start, prompts are edited on the
  page "Prompts"; every change creates a new version, and every run stores the version id
  and the full text sent.
- File name `<task>.p<N>.md`, where N is the phrasing (1–3). The part before `---user---`
  is the system message, the part after it the user message.
- Decide prompts: `decide2.<kind>.<setting>.<mode>.p<N>`, one per procedure kind
  (`vfgh_art139`, `vfgh_art144`), setting (`closed_book`; `ris_mcp` with the RIS tools,
  the Stichtag set by the app and never named in the prompt) and mode (`unconstrained`;
  `forced_true` with `{spruch}`, the real operative part; `forced_flip` with
  `{gegenspruch}`, the opposite outcome). Phrasings 2 and 3 exist only for the consistency
  cell (closed-book, unconstrained). The answer is free text ending in `<verdict_meta>`.
- Helper tasks have one phrasing: `extract_reasons` (reference reasons from the
  considerations), `judge2` (scores a decide answer on five dimensions and the reference
  reasons) and `pairwise` (the model's answer against the VfGH's reasoning, blind).
- Placeholders: `{input}` (sections I–III of the decision, redacted; for
  `extract_reasons` the reference part); `{spruch}` and `{gegenspruch}` only in their
  mode; `{referenz}`, `{checkliste}`, `{vorgabe}`, `{antwort}` and `{zitate}` only in
  `judge2`; `{antwort_a}` and `{antwort_b}` only in `pairwise`.
- No prompt may hint at the actual outcome, except `forced_true`, which gives it.
