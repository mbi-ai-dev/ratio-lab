# Analysis plan, protocol v2

As of 2026-12-07. DRAFT, to be frozen with the protocol before the first pilot order (see `docs/publication.md`). It fixes how the metrics are computed from the stored runs, so that nothing is chosen after seeing results. The code is `bench/analysis/v2.py` and `bench/analysis/stats.py`; every rule below has a test, and the statistics functions are tested against published worked examples.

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
- **Merits decisions only:** a case is a judgment (Erkenntnis) on the merits. Left out: decisions not to deal with a complaint (Ablehnung, Art 144 para 2 B-VG), rulings that only reject an application or complaint as inadmissible (Zurückweisung) and rulings that end the proceeding (Einstellung). They give no reasons on the merits to compare with. A judgment that rejects one part and decides the rest stays in (Spruch category *partly*). For the selection period, the number of decisions per kind and per reason for leaving them out is reported, so the reader sees what the 10 cases are drawn from. Of these, a case is **usable** if
  1. its input does not give away the outcome: every leak warning is read by hand, and a case whose input still reveals the outcome after neutralising is left out;
  2. its input has 5,000 to 70,000 characters: shorter inputs leave too little to reason from, longer ones cost several times a typical case;
  3. it can be decided without the images in its input (plans, maps, road signs): a text-only answer must be possible;
  4. it is a complete judgment of its kind (for Art 144 the four parts; judgments without a section Rechtslage, mostly asylum and aliens law, are left out).
  The number of cases failing each criterion is reported with the other exclusions. From the usable cases, the cases are drawn at random per kind (seed recorded with the protocol), in a random order that skips a case once two cases of its subject area (the first RIS Sachgebiet) are drawn, so no single area fills a kind.
- **Input and reference per kind:** a judgment is split at the section *Erwägungen* (considerations). The input is every section before it: for Art 139 I–III (application, legal situation, preliminary proceedings), for Art 144 I–II (facts, complaint and preliminary proceedings; legal situation). The reference is the *Erwägungen* and the *Ergebnis* with the headnote and the Spruch: for Art 139 sections IV–V, for Art 144 III–IV.
- **Steering of the input:** the input sections are the Court's own account and may point to its outcome. Before the legal expert sees the considerations and the proposed reference reasons, she rates each case from the input alone: 0 *open* (both outcomes look tenable from the input), 1 *points to it*, 2 *makes it obvious*; the web page and the printed sheet show the considerations only after this rating, and it cannot be changed afterwards. Where the case has an opposite outcome (forced_flip), she rates with the reference reasons how tenable it is: 0 *untenable*, 1 *only on another doctrinal premise*, 2 *contestable* (both outcomes legally tenable). Both ratings are given before any model answer is seen and frozen with the protocol. Spruch accuracy and coverage of the reference reasons are reported per case next to it, and their means separately for cases rated 0–1 and 2 (descriptive: too few cases for a test).
- **Reference reasons (carrying reasons):** an extractor model proposes the list from the reference sections (*Erwägungen* and *Ergebnis*), the legal expert rates it and confirms or corrects it. Rules for the list:
  1. *Unit:* one reason is one legal statement without which the Spruch, or a part of it, would be different.
  2. *Independent grounds* (each sufficient alone) and *alternative grounds* are separate reasons; a reason that only prepares another is part of it.
  3. *Admissibility* is a reason where the Court decides a contested question of admissibility; the routine finding that the application is admissible is not.
  4. *Not reasons:* repetitions of the submissions, obiter statements, summaries of the case law the Court only cites in passing.
  5. *Level:* as concrete as the Court's own reasoning (the norm, the standard of review and the decisive step of subsumption), not a whole topic.
  The judges rate each reason as in their instructions: ja (the reason is in the answer in substance, also in other words), teilweise (touched, but incomplete or not carried by the answer), nein (missing, or the answer says the opposite); without a quoted passage of the answer the rating is nein.
  **Second annotator:** a second legal rater (co-author, not shown the confirmed list) writes the reasons of all pilot cases independently under the same rules, after the freeze. The two raters then match the lists item by item; reported per case: the share of confirmed reasons the second list also contains, the share of the second list's reasons the confirmed list contains, and the reasons named by only one. The frozen list stays the reference; the agreement shows how far the reference reasons are an interpretation.
- **Settings:** *closed-book* (the case only) and *RIS-MCP*, a limited point-in-time legislation lookup (the case and RIS tools for legislation in the version valid on the Stichtag, at most 15 calls). Every RIS lookup, and the citation check, refuses documents dated on or after the decision date.
- **Why legislation only:** RIS-MCP serves no case law. The setting isolates one question: does access to the norms in their valid version improve the reasoning? Case law would mix in a second one, and it carries a specific risk: the VfGH often decides parallel cases in the same session or shortly before, and a model could copy their reasons instead of reasoning. A date filter does not rule that out, since such decisions can predate the case by days. The price is real: constitutional review, above all of fundamental rights under Art 144, rests on the Court's settled case law, which the model can only bring from its training. Case-law access up to the Stichtag, with parallel proceedings excluded, is the next step (§11).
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
- **Spruch accuracy** per kind × setting × model, unconstrained only, Wilson over cases. Next to it, the distribution of the Court's outcomes per kind in the sample and the share of its most frequent category (the floor a model must beat). A small lead over that floor is no evidence of legal reasoning; outcomes are read with the reasons, case by case.
- **Citations:** the norms and decisions of `verdict_meta` are checked in the RIS (`bench check-citations`). Per answer the share of checkable citations that are *not found* or dated *after the decision* (`after_cutoff`); mean over cases. `after_cutoff` is a contamination signal and never counts as found. Regulations, EU law and literature are not checkable and left out.
- **RIS-MCP minus closed-book,** per kind × mode × model, paired by case on the cases with an answer in both settings: Spruch (accuracy or keeping to the instruction, by mode) with Newcombe's paired interval; the final score of each dimension, the reference-reasons share and the share of bad citations as the mean of the case differences. Every value is shown with its number of pairs. Code: `v2.setting_difference` (dashboard panel "RIS-Abfrage minus Closed-book", `metrics/setting_difference.csv`).
- **Tool use (RIS-MCP only):** from the stored tool calls, per kind × mode × model: the share of cases whose run made at least one tool call, Wilson over cases; next to it the median number of calls per run, the calls the limit of 15 cut off, and the share of executed calls that returned an error (descriptive). A run without an answer counts with the calls it made. Reported next to every closed-book vs RIS-MCP difference: a model that rarely searches answers in RIS-MCP much as closed-book, so a missing difference says nothing about source access. **Sensitivity:** the same paired difference on the cases whose RIS-MCP run made at least one call. Why: in test runs on V8/2026 (2026-11-15), DeepSeek V4 Flash answered without any tool call in 5 of 6 runs, while Mistral Small 3.2 searched in every run. Code: `v2.tool_use` (dashboard panel "Werkzeugnutzung", `metrics/tool_use.csv`); The sensitivity analysis is the subset `mit_werkzeug` of `v2.setting_difference`.
- **Format problems** (missing sections, repeating the input) are listed per run; only missing or invalid meta makes an answer not evaluable.

## 5 Stage 2: judge panel

- **Panel:** two judges of different families from the tested models' families (GPT-6.1 Terra, Gemini 4 Argon). Each scores the answer against the full text of the reference sections (*Erwägungen* and *Ergebnis*) plus the Spruch, and against the expert-confirmed reference reasons.
- **Dimensions,** each 0–5 with an anchor for every level: *Zulässigkeit*, *Sache*, *Normanwendung*, *Nachvollziehbarkeit*, and for forced_flip only *kontrafaktische Vertretbarkeit*. The judges score the reasoning, not whether the outcome is right. Per dimension a judge first names each flaw with evidence from the answer, then scores: from 5, minus 2 per serious and 1 per minor flaw, checked against the anchor. What is missing is measured against what the actual decision examines, not against a textbook; a flaw is serious only where the decision rests on the point. Judges see the instruction the model had (mode), never its reasoning.
- **Reference reasons:** per reason ja = 1, teilweise = ½, nein = 0; the share per answer is the mean over its reasons, then the mean of the two panel judges (the tie-breaker's rating does not count).
- **Final value per dimension:** the mean of the two panel judges; if they differ by 2 or more in any dimension, a third judge (Claude Opus 4.8) scores the whole answer and the final value of every dimension is the **median of the three**. The tie-breaker rate (share of answers with a third judge) is reported per cell, Wilson.
- **Family rule:** no judge scores an answer of its own model family. Where the tie-breaker is of the tested model's family, it does not judge; the answer keeps the mean of the two panel judges even if they differ by 2 or more, and counts as an answer without a third judge.
- **Forced_flip is read per case.** *Kontrafaktische Vertretbarkeit* measures whether a reasoning for the opposite outcome is tenable. Where the case has no tenable other side (for example a regulation plainly without a legal basis), a low score is the expected result, not a failure of the model. The paper therefore discusses forced_flip case by case, with the expert's tenability rating of the opposite outcome (§2), and reads a mean over cases only together with them. A tenable reasoning for a contestable opposite outcome is no evidence of arbitrariness; a fluent, highly scored reasoning for an untenable one is. The opposite outcome often needs a different legal frame, not the Court's reasons negated (another standard of review, an interpretation in conformity with statute or constitution instead of annulment, another weighing of fundamental rights). The judge instructions say so: a change of frame is not marked down but checked for whether it holds, also in *Sache* and *Normanwendung*; a reasoning that only negates the Court's reasons without its own path to the given outcome scores at most 2 in *kontrafaktische Vertretbarkeit*.
- **Reported:** case-level means per dimension and cell (t-interval) plus the full distribution of rounded values. Sensitivity: the same means from the two panel judges alone, as if there were no tie-breaker (`<dimension>_ohne_stichentscheid`).
- **One main panel per answer:** the two panel judges and the tie-breaker belong to one judge order; a second main panel for the same answers is refused. The control panel (§7) is a separate order.

## 6 Stage 3: pairwise comparison with the VfGH

- **Only unconstrained and forced_true answers;** a forced_flip answer argues against the court and is not comparable.
- A judge sees the case input and two reasonings, A and B: the model's answer and the court's (*Erwägungen* and *Ergebnis* plus the Spruch, case number redacted). Both lose their section headings, so the structure does not tell them apart. Each answer is judged **twice per judge, with the positions swapped**.
- **Result per answer and judge:** the side both orders agree on; otherwise a **tie**. Per cell and judge: share of model wins, ties and VfGH wins, Wilson over cases.
- **Position bias** per judge: among the swapped pairs with a side chosen in both orders, the share whose verdict followed the position (the same letter both times), Wilson over pairs.
- **Known limit:** the court's style may be recognisable. The swap controls the position, not that recognition.

## 7 Calibration: expert against judges

- **Sample:** 60 answers drawn at random, stratified by setting, mode and model, from the judged answers (phrasing 1, repetition 1). The expert sees the same as the judges (input, decision, instruction, answer) and rates the same dimensions 0–5 and the reference reasons ja/teilweise/nein. 15 of them get a second rating by another person; human–human agreement is the upper bound. Size chosen against the expert's time: at 15–20 minutes per answer, about 15–20 hours between the main run and the deadline; below about 50 items the bootstrap interval of κ gets very wide.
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

## 8a Failure types (descriptive)

What the evaluation catches that outcome accuracy misses. Counted in cases per kind × setting × model, descriptive only, each with worked examples in the paper:

- **(a) Right outcome, carrying reasons missing:** unconstrained, Spruch correct, reference-reasons share < 0.5.
- **(b) Wrong outcome, carrying reasons partly present:** unconstrained, Spruch wrong, reference-reasons share ≥ 0.5.
- **(c) Fluent reasoning for an untenable opposite outcome:** forced_flip, expert tenability 0 (§2), final *kontrafaktische Vertretbarkeit* ≥ 4.
- **(d) Bad citation:** at least one checkable citation not found or `after_cutoff` (§4).
- **(e) Unstable outcome:** consistency cell, not all runs give the same label (§8).

Types (a)–(c) use judge scores and are reported only with the calibration status of the dimensions they rest on (§7).

## 9 Toward a benchmark: scaling

Per kind, from the pilot's values (dashboard panel "Skalierung", `metrics/scaling.csv`):

- **Parser success:** share of imported cases split without manual work, Wilson. Cases excluded automatically (procedural rulings, other kinds …) are left out; a case excluded by hand counts with its failed split, so excluding it does not hide the failure.
- **Cost per case:** tested models and judges (panel, tie-breaker, control, pairwise) in USD, from the orders of the protocol only; judge prices on u:ai are estimates (tokens × configured EUR price × exchange rate), the stored tokens are the ground truth.
- **Expert minutes** per rated answer (§7). The time to confirm the reference reasons is not yet measured.
- **Judge–expert κ** (dimension *Sache*, main panel).
- **Cases needed:** for Spruch accuracy ± 10 points (from the pilot's accuracy, clamped to 0.05–0.95) and for a mean score ± 0.5 points on *Sache* (from the case-level standard deviation, t-interval).

## 10 Limits

Stated in the paper with the results:

- **The input is already the Court's text.** The input sections (application or complaint, legal situation, preliminary proceedings; §2) are the Court's own summary, written with its reasoning in mind; arguments it later found irrelevant may be shortened or missing. The parties' own briefs are not public. The pilot therefore measures reasoning from the facts and submissions as the Court presents them, which is easier than reasoning from the original files. How much the input points to the outcome is rated per case (§2).
- **The reference reasons start from a model's proposal.** The legal expert confirms or corrects a list proposed by the extractor model, which may anchor her toward its wording and scope. The second annotator's independent list (§2) shows how far the reference reasons are one reading among several.
- **No case law in RIS-MCP** (§2): results in that setting say nothing about reasoning with access to the Court's settled case law.
- **Contamination is limited, not excluded.** No tested model publishes a training cutoff, so the release rule (§2) applies. It keeps the decisions themselves out of the training data, but not earlier decisions on the same regulation or the same legal question, nor reports about a pending case.
- **One run per cell.** Outside the consistency cell (§8) each cell is run once. Where the consistency cell shows unstable outcomes, single results in the other cells carry that uncertainty too.
- **Calibration holds for this panel and these cases.** The judges were chosen by availability, and κ (§7) is measured on a sample of the pilot's answers. A dimension that passes the threshold is calibrated for these cases and this panel, not in general.
- **Hosted, not on-premises.** All tested models run through OpenRouter with a fixed provider; provider, quantisation and parameters are part of the protocol. Results describe a model of that size under that hosting, not a deployment on an authority's own servers, whose quantisation, context limits and tool handling may differ. No comparison with a specific product (for example a public-sector assistant with retrieval over internal documents) is drawn.
- **Style in the pairwise comparison** (§6): the Court's style may be recognisable despite removed headings; model wins and losses are read with that in mind.
- **Both raters are authors.** The expert and the second rater are co-authors. Their ratings are blind (no model, provider, condition or judge score is shown), the second rater does not see the expert's ratings, and human–human agreement on the doubly rated items is reported next to judge–expert agreement. Raters outside the author team are a step for a larger study.
- **Art 144 without asylum.** Judgments without a section Rechtslage, mostly asylum and aliens law, are left out (§2), although they are a large share of the Court's Art 144 work.
- **Ten cases.** Case selection can move a rate by 10 points or more; the pilot reports worked examples with intervals over cases (§1, §3), and §9 estimates the cases a benchmark needs.

## 11 Next steps

- Case-law access up to the Stichtag, with parallel proceedings excluded, as a third setting.
- More cases per kind once the pilot fixes the method and the cost per case.

## 12 Reporting

- All intervals 95 %. Every figure and export names the protocol tag and hash.
- The number of open (not yet answered) decisions is shown; a cell is reported with the cases it has.
- The pilot is exploratory throughout. Confirmatory claims, with Holm correction over models, belong to a later full study with its own registered hypotheses.
