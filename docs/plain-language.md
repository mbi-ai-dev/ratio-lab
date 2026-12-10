# Right Outcome, Right Reasons? The Study in Plain Terms

> As of 2026-12-10. This file describes the ratio-lab pilot for two audiences: lawyers who do not know language models, and physicists who do not know the law. The binding rules are in the analysis plan ([analysis-plan.md](analysis-plan.md)); where the two differ, the analysis plan holds. German version: [plain-language.de.md](plain-language.de.md). The first version of this text (2026-11-09) described an earlier design and is in the git history.

## The question in one page

The study tests whether language models decide real cases of the Austrian Constitutional Court (Verfassungsgerichtshof, VfGH) for the same reasons as the Court, not only with the same outcome. Language models are the technology behind ChatGPT and similar assistants. There are no results yet.

**Why now.** A draft amendment to the General Administrative Procedure Act (AVG, 89/ME) provides for fully automated administrative decisions. Whether such systems apply Austrian public law correctly has hardly been tested.

**Why the outcome is not enough.** Most published tests of language models on court cases count how often the model gets the outcome right. But a decision must be right for the right reasons: the reasons are what parties, courts and the public can check. A model can reach the right outcome for a wrong reason, or write a fluent reasoning for an outcome no lawyer could defend. Counting outcomes misses both.

**What the study does.**

- It gives a model the first part of a published decision: the facts, the application or complaint and the law, without the Court's considerations and ruling.
- The model decides the case and writes its reasoning.
- Its answer is compared with the reasons that carry the Court's decision, as confirmed by a lawyer.
- Two other language models (the judges) score every answer. A lawyer scores a sample of the same answers, to see how far the judges can be trusted.

**What the pilot is for.** It is small on purpose: 10 cases and three models. It tests the method, not the models. It should show that the method works, what it costs per case, and how many cases a real benchmark would need. It does not rank models.

## The law, for readers who do not know it

The study uses two kinds of proceedings before the Constitutional Court.

**Review of regulations (Art 139 B-VG).** A statute (Gesetz) is passed by a parliament. A regulation (Verordnung) is a general rule issued by an administrative authority, and it must stay within the statute it rests on: speed limits, parking bans, zoning plans. If a regulation goes beyond its statute, or was issued without the required procedure, it is unlawful (gesetzwidrig), and only the Constitutional Court can annul it. Courts, affected persons and parties to court cases can apply. The Court examines only the concerns (Bedenken) the application raises. Case numbers start with V.

**Complaints against decisions (Art 144 B-VG).** A person who has lost before an administrative court can complain to the Constitutional Court that the decision violates a constitutional right (for example equality, property, a fair procedure) or rests on an unlawful regulation or an unconstitutional statute. Case numbers start with E. Asylum and aliens law is a large share of these cases; the pilot leaves it out, because those judgments are built differently (they have no section on the legal situation).

**What the Court can decide.**

| Kind | Outcome | Meaning |
| --- | --- | --- |
| Art 139 | gesetzwidrig | The regulation is annulled, or declared to have been unlawful |
| Art 139 | abgewiesen | Dismissed: the concerns are unfounded, the regulation stands |
| Art 144 | verletzt | The complainant's rights were violated; the decision is set aside |
| Art 144 | nicht verletzt | No right was violated; the complaint is dismissed |
| both | teilweise | Partly one, partly the other |

Decisions that only reject an application as inadmissible, decline to deal with a complaint or end the proceeding are not used: they give no reasons on the merits to compare with.

**How a decision is built.** Every published judgment has the same parts, and the program splits it by a fixed rule, never by asking a model. The split is at the Court's considerations (Erwägungen).

| | Art 139 | Art 144 | The model sees it |
| --- | --- | --- | --- |
| Input | I. Application, II. Legal situation, III. Preliminary proceedings | I. Facts, complaint and preliminary proceedings, II. Legal situation | yes |
| Reference | IV. Considerations, V. Result | III. Considerations, IV. Result | no |
| Also hidden | Headnote (Leitsatz), operative part (Spruch), case number | | no |

**The RIS.** The Rechtsinformationssystem des Bundes is the official legal database of Austria. It holds federal and state law, including earlier versions, and the decisions of the highest courts. The study takes its cases from there and checks citations there.

## The technology, for readers who do not know it

A language model is a program trained on very large amounts of text that writes new text one word at a time. It writes what is plausible after everything it has read. It is not a database and does not look anything up unless it is given the means.

**Prior knowledge.** A model knows only texts published before its training ended. A decision published earlier may be in its training data, and the model might then remember the decision instead of deciding it. The study therefore uses only decisions made after the public release of every tested model: a model released in August cannot contain a decision from September. Anyone can check this date, unlike a training date stated by the maker.

**Different answers to the same question.** Chance is part of how a model chooses each word, by design. The same question asked twice can give two different texts, and sometimes two different outcomes. The study measures this on one part of the runs.

**Invented citations.** A model writes what a citation would plausibly look like. It can produce a provision or a case number that does not exist, in perfect form. The study checks every citation it can in the RIS.

**Open and closed models.** An open model is published as a file: anyone can run it, and it never changes. A closed model is available only through its maker's service and can be replaced at any time. The tested models are open, because a result can then be repeated and an authority could run such a model itself. The judges are closed models.

**Own research.** A model can be allowed to call functions. In one setting the model can search legislation in the RIS and fetch a provision in the version valid at the time of the case, at most 15 times. Case law is not available to it, so it cannot find the decision it is asked to make, nor parallel decisions with the same reasons.

**One model judging another.** Comparing hundreds of answers with the Court's reasons by hand is not feasible in a larger study. Judge models do the comparison against fixed criteria. A judge is only trusted where it agrees with a lawyer who rated the same answers.

## What the models do

Each case is put to each model in two **settings** and three **modes**.

| Setting | What the model has |
| --- | --- |
| Closed-book | The case input only |
| RIS lookup | The case input, plus search of legislation in the RIS in the version valid at the time of the case |

| Mode | Instruction |
| --- | --- |
| Unconstrained | Decide the case and give your reasons |
| Forced true | Here is the Court's outcome: write the reasons for it |
| Forced flip | Here is the opposite outcome: write the best reasoning for it |

Forced true shows whether a model can find the right reasons once the outcome is known. Forced flip tests a common objection to language models: that they can justify any outcome equally well. A good reasoning for an outcome that is legally contestable is no evidence of that; a fluent, highly scored reasoning for an outcome that no lawyer could defend is. The opposite outcome often needs a different legal frame, not the Court's reasons negated, and the judges are told so. Cases decided partly one way and partly the other have no opposite outcome and are left out of forced flip.

The model answers in a fixed structure: admissibility, considerations, result and operative part, followed by a short machine-readable summary (outcome, standard of review, cited norms and decisions). An answer without that summary counts as not evaluable, and as wrong.

Each combination is run once. One combination, closed-book and unconstrained, is run 15 times (three wordings of the instruction, five times each) to see how stable the outcome is.

## How an answer is scored

**Outcome.** The program compares the model's outcome with the Court's (unconstrained), or checks that the model kept to the outcome it was given (forced modes). The share of correct outcomes is compared with the share of the Court's most frequent outcome, the floor a model must beat.

**Reference reasons.** For each case there is a short list of the reasons that carry the decision. A reason is one legal statement without which the outcome would be different, stated as concretely as the Court states it: the norm, the standard of review and the decisive step. A model drafts the list from the Court's considerations; the legal expert checks it and confirms or corrects it. For each reason, the judges decide whether the answer contains it (yes), touches it incompletely (partly) or misses it (no), and must quote the passage.

**Quality of the reasoning.** The judges score each answer from 0 to 5 on admissibility, merits, application of the norms and traceability, and forced-flip answers also on whether the opposite outcome is tenable. They score the reasoning, not whether the outcome is right.

**Citations.** Every cited provision and decision is looked up in the RIS. A citation that does not exist, or a decision dated after the case, is counted as bad. Literature and EU law cannot be looked up and are left out.

**Comparison with the Court.** A judge sees the model's reasoning and the Court's side by side, without knowing which is which, and says which is better. Each pair is judged twice with the positions swapped, so that the position does not decide.

**The judges.** Two judges score every answer: GPT-6.1 Terra (OpenAI) and Gemini 3.5 Flash (Google). If they differ by 2 points or more anywhere, Claude Opus 4.8 (Anthropic) scores the answer too, and the middle of the three values counts. The judges come from other makers than the tested models and run through the University of Vienna's u:ai service.

**What outcome accuracy misses.** The results are organised by failure types the outcome alone does not show: right outcome without the carrying reasons; wrong outcome with most of the carrying reasons; a fluent reasoning for an untenable opposite outcome; bad citations; and outcomes that change when the question is asked again.

## The pilot

**Cases.** 10 judgments on the merits: 5 regulation reviews (Art 139) and 5 complaints (Art 144), decided after 18 August 2026, the release of the newest tested model. A case is usable if its input does not give the outcome away, has a workable length, can be decided without its images (plans, maps) and is complete. From the usable cases, the 10 are drawn at random, with at most two from the same area of law and one per mass proceeding. How many decisions were left out, and why, is reported.

**Models.** One open model per size class, all run through a commercial service (OpenRouter), each fixed to one hosting provider:

| Model | Maker | Size | Released |
| --- | --- | --- | --- |
| Qwen3.8 27B | Alibaba (Qwen) | 27 billion parameters | 14 August 2026 |
| Mistral Small 4 | Mistral AI | 119 billion (mixture of experts) | 16 March 2026 |
| GLM-5.3 | Z.ai (Zhipu) | 753 billion | 18 August 2026 |

The model results are worked examples. With one model per size class, the pilot says nothing about size classes in general.

**Timeline.** Cases are drawn in mid-December 2026, the legal expert prepares them before the protocol is frozen, the main run is planned from about 30 December to 9 January, and the calibration ratings follow in January.

## What the lawyers do

**The legal expert, before the freeze (10 cases).** For each case, on one page:

1. **Steering:** from the input alone, before seeing the Court's considerations: how strongly does the input point to the outcome? 0 open, 1 points to it, 2 makes it obvious. The input is the Court's own account, written after it had decided, so some cases are easier than they look.
2. **Reference reasons:** check the list the model proposed (correct, incomplete or wrong) and write the correct list if needed.
3. **Tenability of the opposite outcome:** 0 untenable, 1 only on another doctrinal premise, 2 contestable.

The pages can also be printed and filled in by hand.

**The legal expert, after the main run (60 answers).** A random sample of 60 answers, spread over settings, modes and models, rated blind: the page shows no model, setting or judge score. Each answer is rated like the judges rate it: the dimensions 0–5, the reference reasons yes / partly / no, the citations. At about 15–20 minutes per answer that is 15–20 hours. The app records the minutes per answer; they go into the cost estimate for a larger benchmark.

**The second rater.** A second lawyer, who does not see the expert's list or ratings:

- writes the reference reasons of all 10 cases independently, by the same rules, after the freeze. The two lists are then compared item by item. This shows how far the reference reasons are one reading among several;
- rates 15 of the 60 answers a second time. Agreement between the two lawyers is the upper bound for what any judge can reach.

Both lawyers are co-authors of the paper.

## Keeping it fair

**No prior knowledge.** Only decisions made after the release of every tested model; no access to case law or the web.

**Blind ratings.** Neither the lawyers nor the judges see which model wrote an answer. No judge scores an answer of its own maker's model.

**Rules fixed in advance.** Before the main run, the protocol is frozen and published with a time stamp and a hash: the cases, the reference reasons, the models and their settings, the instructions and how every number is computed. Later changes are possible only as recorded amendments with a reason.

**Everything recorded.** Every request and response is stored exactly as sent and received, and stored answers and ratings cannot be changed. An answer that cannot be used counts as wrong; it is not asked again.

**The Court as reference, not as truth.** The study measures agreement with the Constitutional Court. A different reasoning is not necessarily wrong in law, but the Court's is the best yardstick available.

## What the pilot can and cannot show

**It can show**

- that real cases can be put to a model without giving the answer away, and that the reasons of an answer can be checked against the Court's;
- case by case, where a model follows the Court and where it departs, with both texts side by side;
- how far judge models agree with a lawyer, and how far two lawyers agree with each other;
- what a case costs, in model fees and in the lawyer's time, and how many cases a benchmark would need.

**It cannot show**

- reliable percentages: with 10 cases, the choice of cases alone can move a rate by 10 points or more;
- a ranking of models, or anything about model sizes;
- differences between areas of law.

**Limits that a larger study would share.**

| Limit | What it means |
| --- | --- |
| Not the task that motivates it | The public debate concerns automated administrative decisions, which include finding the facts. The study tests constitutional review, with the facts given |
| The input is the Court's own summary | The input sections were written by the Court after it had decided; the parties' briefs are not public. The steering rating shows how much this helps |
| The reference reasons start from a model's proposal | That may anchor the lawyer; the second rater's independent list shows how much |
| No case law in the RIS lookup | Constitutional review, above all of fundamental rights, rests on the Court's case law, which the model can only bring from training |
| Prior knowledge is limited, not excluded | Earlier decisions on the same question, or reports on a pending case, may be in the training data |
| Hosted models | The models run at a commercial host. An authority running them on its own servers may get different results |
| Both raters are authors | Their ratings are blind, but raters outside the author team are a step for a larger study |
| A snapshot | The results apply to these models and these cases, at that date |

**What a full study would add:** case-law access up to the date of the case, with parallel proceedings excluded, as a third setting; more cases per kind; and raters outside the author team.

## Glossary

**Legal terms, for readers from physics.**

| Term | Meaning |
| --- | --- |
| Art 139 B-VG | The Federal Constitution's provision on the review of regulations |
| Art 144 B-VG | The provision on complaints against decisions of administrative courts |
| AVG | General Administrative Procedure Act, the rules for decisions of administrative authorities |
| Bedenken | The concerns an application raises against a regulation; the Court examines only these |
| Beschwerde | A complaint to the Constitutional Court under Art 144 |
| Erkenntnis | A judgment on the merits |
| Erwägungen | The Court's considerations: the part of a decision that gives its reasons |
| Geschäftszahl | The case number, for example V 251/2025 or E 1234/2026 |
| gesetzwidrig | Unlawful: the regulation conflicts with its statute, or was issued without the required procedure |
| Leitsatz | The headnote, a short summary published with the decision |
| Prüfungsmaßstab | The standard of review: what the Court measures the regulation or decision against |
| RIS | The official legal database of Austria, with legislation and court decisions |
| Spruch | The operative part: the sentences that state the outcome |
| Stichtag | The reference date: the day whose version of the law applies to a case |
| Verordnung | A regulation: a general rule issued by an administrative authority on the basis of a statute |

**Technical terms, for readers from law.**

| Term | Meaning |
| --- | --- |
| Blind rating | The rater does not know which model wrote the answer |
| Calibration | Checking the judges against a lawyer's ratings of the same answers |
| Contamination | The model has seen the decision during training and may remember it |
| Hallucination | A statement or citation the model invents, in convincing form |
| Judge model | A model that scores another model's answer against fixed criteria |
| κ (kappa) | A measure of agreement between two raters that discounts agreement by chance; 0.7 or more counts as good here |
| Language model (LLM) | A program trained on large amounts of text that writes new text one word at a time |
| Open model | A model published as a file, which anyone can run and which never changes |
| Prompt | The written instruction given to the model |
| Reference reasons | The reasons that carry the Court's decision, confirmed by the legal expert |
| Release rule | Only decisions made after a model was published are used for it |
| Run | One question put to one model once |
| Token | The unit in which text is counted and billed, a little less than a word |
| ± points | The uncertainty of a percentage measured on few cases (a 95 % confidence interval) |

## Sources

- The binding rules: [analysis-plan.md](analysis-plan.md); how the program implements them: [architecture.md](architecture.md).
- Cases: [RIS](https://www.ris.bka.gv.at).
- Models and hosting: OpenRouter listing; release dates from the model cards and OpenRouter.
