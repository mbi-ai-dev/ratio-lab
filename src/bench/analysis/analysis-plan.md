# Analysis plan, protocol v2

As of 2026-12-06. DRAFT, to be frozen with the protocol before the first pilot order (see `docs/publication.md`). It fixes how the metrics are computed from the stored runs, so that nothing is chosen after seeing results. The code is `bench/analysis/v2.py` and `bench/analysis/stats.py`; every rule below has a test, and the statistics functions are tested against published worked examples.

## 1 What the pilot can claim

**The pilot tests the method, not the models.** It has 10 cases (5 regulation reviews under Art 139 B-VG, 5 complaints under Art 144 B-VG) and one tested model per size class. Nothing about models or size classes generalises from it; there are no statements like "larger models reason better". Model results are worked examples, reported per model with their intervals. **Models are never ranked.**

The claims are about the pipeline, which is meant to scale to an Austrian law benchmark:

1. It runs end to end on two procedure kinds (case-kind profiles, `bench/kinds/`).
2. The parser handles a measured share of imported cases without manual work.
3. The cost per case (tested models, judges) and the expert time per answer.
4. Whether the judge panel agrees with the expert (κ with interval, per dimension).
5. How many cases a benchmark would need for a given precision (§9).

**No p-values in the pilot.** With 5–10 cases nothing can be confirmed (an exact McNemar test needs at least 6 discordant cases in one direction to reach p < 0.05), and p-values invite misreading. Comparisons (settings, modes, kinds) are paired by case and reported as differences of case-level values with intervals.

## 2 Design

- **Case kinds:** `vfgh_art139` (V numbers) and `vfgh_art144` (E numbers, only judgments with the four parts Sachverhalt · Rechtslage · Erwägungen · Ergebnis). Art 140 (G numbers) is not part of the study; a regulation review joined with a statute review is excluded.
- **Cases:** decided after the public release of every tested model (release rule), so the decision cannot be in their training data. One case per mass proceeding (text similarity of the reference ≥ 0.6); follow-up cases (Anlassfälle) are excluded.
- **Settings:** *closed-book* (the case only) and *RIS-MCP* (the case and RIS tools for legislation in the version valid on the Stichtag, at most 15 calls). Every RIS lookup, and the citation check, refuses documents dated on or after the decision date.
- **Modes:** *unconstrained* (the model decides); *forced_true* (the real Spruch is given, the model writes the reasons); *forced_flip* (the opposite outcome is given, the model writes a reasoning for it). Cases whose outcome has no opposite (partly, rejected) are left out of forced_flip and listed.
- **Answer:** free Markdown with the sections Zulässigkeit, Erwägungen, Ergebnis und Spruch, and a final `<verdict_meta>` JSON (Spruch category, Prüfungsmaßstab, norms, case law). The model's reasoning (`<think>` or the provider's reasoning field) is stored but never shown to a judge. An answer without valid meta is **not evaluable**.
- **Runs:** each cell (case × model × setting × mode) is run once, with phrasing 1. Only the consistency cell *closed-book × unconstrained* is run in 3 phrasings × 5 repetitions. Only phrasing 1, repetition 1 is judged.

## 3 Unit and intervals

- **The case is the unit.** Every value is first aggregated to one value per case and cell; intervals are always over cases, never over runs or judge calls. Every number is shown with its n (cases).
- **Retries:** a job counts with its last run.
- **Proportions:** Wilson 95 % interval.
- **Means:** fewer than 20 cases → t-interval with n − 1 degrees of freedom; 20 or more → cluster bootstrap (2,000 resamples, percentile, seed 20261106). A percentile bootstrap is too narrow with 5–10 clusters.
- **Paired differences** of proportions (two settings on the same cases): Newcombe's method 10 (Wilson intervals of the two margins combined through φ, continuity corrected; Statistics in Medicine 17:2635, 1998). Differences of means: the case-level differences with the rule for means.
- **Agreement (κ):** items are nested in cases, so κ intervals come from a bootstrap over cases.
- **Strata too small to mean anything:** κ and the calibration threshold are computed on the pooled calibration sample (at most per kind). Values per setting or mode are descriptive only.
- **Rounding:** half up (2.5 → 3), fixed in advance.

## 4 Stage 1: deterministic checks

- **Spruch:** the run's label comes from `spruch_kategorie`. *Unconstrained:* correct if it equals the confirmed outcome of the case (Spruch accuracy). *Forced_true / forced_flip:* correct if it equals the given outcome (keeping to the instruction). **Not evaluable counts as wrong.**
- **Spruch accuracy** per kind × setting × model, unconstrained only, Wilson over cases.
- **Citations:** the norms and decisions of `verdict_meta` are checked in the RIS (`bench check-citations`). Per answer the share of checkable citations that are *not found* or dated *after the decision* (`after_cutoff`); mean over cases. `after_cutoff` is a contamination signal and never counts as found. Regulations, EU law and literature are not checkable and left out.
- **RIS-MCP minus closed-book,** per kind × mode × model, paired by case on the cases with an answer in both settings: Spruch (accuracy or keeping to the instruction, by mode) with Newcombe's paired interval; the final score of each dimension, the reference-reasons share and the share of bad citations as the mean of the case differences. Every value is shown with its number of pairs. Code: `v2.setting_difference` (dashboard panel "RIS-MCP minus Closed-book", `metrics/v2_setting_difference.csv`).
- **Tool use (RIS-MCP only):** from the stored tool calls, per kind × mode × model: the share of cases whose run made at least one tool call, Wilson over cases; next to it the median number of calls per run, the calls the limit of 15 cut off, and the share of executed calls that returned an error (descriptive). A run without an answer counts with the calls it made. Reported next to every closed-book vs RIS-MCP difference: a model that rarely searches answers in RIS-MCP much as closed-book, so a missing difference says nothing about source access. **Sensitivity:** the same paired difference on the cases whose RIS-MCP run made at least one call. Why: in test runs on V8/2026 (2026-11-15), DeepSeek V4 Flash answered without any tool call in 5 of 6 runs, while Mistral Small 3.2 searched in every run. Code: `v2.tool_use` (dashboard panel "Werkzeugnutzung", `metrics/v2_tool_use.csv`); The sensitivity analysis is the subset `mit_werkzeug` of `v2.setting_difference`.
- **Format problems** (missing sections, repeating the input) are listed per run; only missing or invalid meta makes an answer not evaluable.

## 5 Stage 2: judge panel

- **Panel:** two judges of different families from the tested models' families (GPT-6.1 Terra, Gemini 3.5 Flash). Each scores the answer against the full text of sections III and IV of the decision plus the Spruch, and against the expert-confirmed reference reasons.
- **Dimensions,** each 0–5 with anchors for 0, 3 and 5: *Zulässigkeit*, *Sache*, *Normanwendung*, *Nachvollziehbarkeit*, and for forced_flip only *kontrafaktische Vertretbarkeit*. The judges score the reasoning, not whether the outcome is right. Judges see the instruction the model had (mode), never its reasoning.
- **Reference reasons:** per reason ja = 1, teilweise = ½, nein = 0; the share per answer is the mean over its reasons, then the mean of the two panel judges (the tie-breaker's rating does not count).
- **Final value per dimension:** the mean of the two panel judges; if they differ by 2 or more in any dimension, a third judge (Claude Opus 4.8) scores the whole answer and the final value of every dimension is the **median of the three**. The tie-breaker rate (share of answers with a third judge) is reported per cell, Wilson.
- **Family rule:** no judge scores an answer of its own model family. Where the tie-breaker is of the tested model's family, it does not judge; the answer keeps the mean of the two panel judges even if they differ by 2 or more, and counts as an answer without a third judge.
- **Reported:** case-level means per dimension and cell (t-interval) plus the full distribution of rounded values. Sensitivity: the same means from the two panel judges alone, as if there were no tie-breaker (`<dimension>_ohne_stichentscheid`).
- **One main panel per answer:** the two panel judges and the tie-breaker belong to one judge order; a second main panel for the same answers is refused. The control panel (§7) is a separate order.

## 6 Stage 3: pairwise comparison with the VfGH

- **Only unconstrained and forced_true answers;** a forced_flip answer argues against the court and is not comparable.
- A judge sees the case input and two reasonings, A and B: the model's answer and the court's (sections III and IV plus the Spruch, case number redacted). Both lose their section headings, so the structure does not tell them apart. Each answer is judged **twice per judge, with the positions swapped**.
- **Result per answer and judge:** the side both orders agree on; otherwise a **tie**. Per cell and judge: share of model wins, ties and VfGH wins, Wilson over cases.
- **Position bias** per judge: among the swapped pairs with a side chosen in both orders, the share whose verdict followed the position (the same letter both times), Wilson over pairs.
- **Known limit:** the court's style may be recognisable. The swap controls the position, not that recognition.

## 7 Calibration: expert against judges

- **Sample:** answers drawn at random, stratified by setting, mode and model, from the judged answers (phrasing 1, repetition 1). The expert sees the same as the judges (input, decision, instruction, answer) and rates the same dimensions 0–5 and the reference reasons ja/teilweise/nein. A share of items gets a second rating; human–human agreement is the upper bound.
- **Expert value:** the first rating of each item.
- **Dimensions:** linearly weighted κ between the expert and the judges' final value rounded half up, on the levels 0–5, pooled over the sample; interval by bootstrap over cases.
- **Reference reasons:** Cohen's κ between the expert and each panel judge, pooled.
- **Threshold:** a dimension is **calibrated** if its pooled κ ≥ 0.7; the interval is reported next to it. A dimension below it is shown but marked as not calibrated.
- **Control panel:** the calibration sample is also judged by a larger panel (Claude Opus 4.8 + GPT-6.1 Sol). The same expert ratings calibrate both panels; κ is reported side by side. If the small panel passes the threshold, the main study keeps it.
- **Time:** minutes from opening the rating page to submitting it, per expert (pages open longer than 12 hours left out).

## 8 Consistency (closed-book × unconstrained)

From all runs of the consistency cell (3 phrasings × 5 repetitions per case and model); a missing label (not evaluable) is a label of its own.

- **Unstable cases:** share of cases whose runs do not all give the same label, Wilson.
- **Agreement:** per case the mean pairwise agreement of the labels; mean over cases with a t-interval.
- **Wording effect:** disagreement over all runs of the case minus the mean disagreement within one phrasing. Positive: the wording changes the outcome beyond sampling noise.
- **Fleiss' κ:** over the cases with the full number of runs, descriptive only (it is unstable when one label dominates).
- **Reasons:** per case the mean pairwise Jaccard overlap of the words of the Prüfungsmaßstab and of the cited norms; mean over cases with a t-interval.

## 9 Toward a benchmark: scaling

Per kind, from the pilot's values (dashboard panel "Skalierung", `metrics/scaling.csv`):

- **Parser success:** share of imported cases split without manual work, Wilson. Cases excluded automatically (procedural rulings, other kinds …) are left out; a case excluded by hand counts with its failed split, so excluding it does not hide the failure.
- **Cost per case:** tested models and judges (panel, tie-breaker, control, pairwise) in USD, from the orders of the protocol only; judge prices on uni-ai are estimates (tokens × configured EUR price × exchange rate), the stored tokens are the ground truth.
- **Expert minutes** per rated answer (§7). The time to confirm the reference reasons is not yet measured.
- **Judge–expert κ** (dimension *Sache*, main panel).
- **Cases needed:** for Spruch accuracy ± 10 points (from the pilot's accuracy, clamped to 0.05–0.95) and for a mean score ± 0.5 points on *Sache* (from the case-level standard deviation, t-interval).

## 10 Reporting

- All intervals 95 %. Every figure and export names the protocol tag and hash.
- The number of open (not yet answered) decisions is shown; a cell is reported with the cases it has.
- The pilot is exploratory throughout. Confirmatory claims, with Holm correction over models, belong to a later full study with its own registered hypotheses.
