# How Reviewer Zero was developed

An overview, with a focus on testing and on how settings were chosen. Status: 29 December 2026.
The main results are in [results/README.md](results/README.md).

## The app in short

Reviewer Zero helps ML security researchers find weak spots before their reviewers do. It has four checks:

1. **Has this been done?** Searches arXiv and OpenAlex and compares the idea with the closest papers.
2. **How would I test this?** Writes an experiment plan and checks it for gaps.
3. **Is my test data fair?** Tests whether text alone can tell members from non-members.
4. **Is this label right?** Looks up finished checks of GPT-2 feature labels.

## How we worked

- **Roles.** Chris set the goal, scope, budget and models, and tried the live app. Claude Code wrote the
  code, ran the tests and proposed settings.
- **Scope first.** The [scope](scope.md) was frozen before the first line of code. It set a measurable
  target for each milestone and, for the two riskiest, a fallback in case the target was missed. Later changes, all requested
  by Chris, are listed in the [plan](plan.md).
- **Reuse.** The split check's method, the label data and parts of the paper reader come from Chris's
  earlier projects.
- **One milestone at a time.** Each one ended with its tests and a review by a separate AI agent that had
  not written the code. The findings were fixed before the next step.

| Milestone | Outcome |
|---|---|
| 1. Split check, hosted | Targets met |
| 2. Label lookup, telling words, feedback | Targets met |
| 3. Experiment planner | Targets met |
| 4. Prior work, chat, routing | Two targets missed, so the prior work check is labelled a preview |
| 5. New test cases, testers, README, CI | In progress |

## Two design rules that shaped the testing

- **Code computes every number and verdict. The language model only explains.** So most of the app can be
  tested exactly, without a model.
- **Private texts never reach a model, a log or a file.** This is tested too: a marker sentence in an
  uploaded text must appear in none of them.

## How it was tested

| Layer | What it shows | How |
|---|---|---|
| Automated tests (550) | The code does what it should, including errors, limits and privacy | Run before code is committed and by GitHub on every push, with stand-ins for the models and search services |
| Statistical test | The split check rarely raises a false alarm | 400 splits that are random by construction |
| Planted errors | The checks find what they should | A planted leak, five plans with a planted gap, 62 ways to hide text in a paper |
| Runs with real models | The model steps work on realistic input | 10 ideas for plans, 18 old and 10 new ideas for prior work (3 runs each), 20 requests for routing |
| Independent review | Mistakes that the author does not see | A separate agent per milestone |
| Live test | The hosted app works | The main functions in a real browser after a deployment |

**What this found.** Some examples:

- *Statistical test:* 24 of 400 random splits were flagged (6.0 %). About 5 % is expected, and the target
  was 2 to 8 %.
- *Review:* with many repeated texts and a sorted file, 20 of 20 random splits were flagged by mistake. The
  app now leaves out texts that occur in both groups, and 0 of 20 are flagged.
- *Real models:* 5 of 40 plan requests ended without a plan. The causes were one provider that cut answers
  off and another that sent a wrong format. After the fix, 40 of 40 worked.
- *Review:* several ways to hide instructions in a paper got past the filter. They were added to the filter
  and to the tests.

## How settings were chosen

Few settings were tuned. Most were taken over, defined in advance or chosen by judgement:

| Setting | Value | Basis |
|---|---|---|
| Split classifier | TF-IDF, ridge, 5 folds | **Taken over** unchanged from the earlier project |
| Comparison with shuffled labels | 200 shuffles | **Taken over.** The first method, a bootstrap interval, was too sure of itself |
| Significance level | p ≤ 0.05 | **Convention,** confirmed by the 400 random splits |
| "Small shift" or "clear shift" | AUC 0.60 | **Judgement, not measured.** Of the 24 false alarms, 6 were above it, all with 300 texts per group or fewer |
| Smallest group | 100 texts, warning below 300 | **Judgement** |
| Language models | DeepSeek V4 Flash, Claude Haiku 5.5 | **Requirement:** providers that keep no data. The earlier Gemini models did not meet it. Chris chose Haiku |
| Model providers | Two per model | **Measured:** one was dropped because it was slow and cut answers off |
| Randomness of the main model | Temperature 0 | **Taken over,** for answers that vary less |
| Prior work: "already done", "partly done" | 4 of 4 points, 3 of 4 points | **Defined** by the labels of the test ideas |
| Prior work: length of abstracts, papers listed | 1,500 characters, 150 | **Measured** on practice ideas (see below) |
| Prior work: papers read in full | 3 | **Scope.** Each one costs a request to arXiv, which allows one every 3 seconds |
| Visitor limits and spending caps | $1 per day for the whole app | **Budget,** agreed before the build |

## Tuning the prior work check

This check was improved step by step on test results, more than any other. That makes its numbers less
trustworthy, so the steps are listed here. The planner's prompt was also changed after its runs on the 10
sample ideas, so those results are not independent either.

1. **First version.** It was right in 15 of 27 runs on ideas that were not fully done. The model often
   called a paper a full match although something was missing.
2. **Changed comparison.** The model now has to list what a paper lacks, and code decides from that list.
   Result: 18 of 27. The search numbers did not change, because only the comparison was repeated on the
   papers already found.
3. **A better number that was not used.** Accepting 2 of 4 points as "partly done" gave 21 of 27. That
   rule was found by looking at the results, and it contradicts the definition of the labels. So it was
   dropped, and the lower number is reported.
4. **Search variants without success.** Any word instead of all words, more general queries, and search by
   meaning did not find the missing paper.
5. **Finding the cause of the remaining errors.** In 10 of 17 wrong runs, the search had found the right
   paper, but the model did not pick it for the comparison.
6. **A practice set, so that the test ideas are not used up further.** A model wrote 48 ideas from papers
   that appear in no test case. One half was for choosing a setting, the other for confirming it. The
   condition for the final change was set before its confirmation run. A first version of these ideas was
   too easy to show any difference, so they were made harder.
7. **Another model did not help.** On the old ideas, Claude Haiku picked the right paper in 32 of 37 runs
   instead of 27. On the practice ideas it was a tie, 80 to 80 of 90. Without the practice set, this would
   have looked like an improvement.
8. **Longer abstracts helped.** The app had shown the model only the first 700 characters, which cut off
   98 % of the abstracts. With 1,500 characters, a longer list and more named papers, the right paper was
   picked in 86 of 90 cases instead of 80. Naming more papers alone brought nothing.

| Whole check on the 18 old ideas, same search results | Before step 8 | After |
|---|---|---|
| "Already done" recognised | 22 of 27 | 24 of 27 |
| Verdict right on the other ideas | 18 of 27 | 18 of 27 |

The picking step got better, but how much is uncertain: the 6 improved cases come from only 5 papers, about
ten ways were tried, and the confirming half was used twice. The effect on the verdicts is small and could
be chance. The main weakness remains: ideas that were done only partly or not at all.

**The problem with these numbers.** The 18 ideas had already been used for the earlier project, and the
comparison was changed after its errors on them were known. They now only show whether something got worse.
So the final number comes from new ideas.

**Final evaluation.** Claude drafted 10 new ideas with labels, and Chris checked them. The labels were
committed before the first run, and nothing was tuned on them. Each idea ran 3 times:

| Label | Right verdict |
|---|---|
| Already done | 11 of 15 runs |
| Partly done | 6 of 9 runs |
| Nothing found | 6 of 6 runs |
| **All** | **23 of 30 runs** |

The check never called an idea "already done" by mistake in the runs that finished. It missed prior work in 5 runs, and 2 runs ended
with an error. The likely cause of these errors was found and fixed afterwards. The numbers were left as
they are.

## Testing the quality of plans (first results, judge not yet confirmed)

The first planner test only checked that a plan has a baseline, a metric, seeds and a result that would
prove it wrong. That says nothing about whether they are good. A second test
(`evals/run_plan_quality.py`) asks for more.

**Cases.** `evals/plan_cases.yaml` has 37 cases, drafted by Claude, checked by Chris and committed before the
first run (`1978c69`):

- 22 research ideas, each with a trap: something a strict reviewer would ask for and a plan can miss. For
  example, members from before a date and non-members from after it differ in more than membership.
- 8 difficult inputs, such as a vague idea, a hidden instruction or an idea in German.
- 7 change requests on a fixed plan. What was not asked for has to stay the same.

**Comparison.** Each idea is planned in three ways: the plan the app shows, the same plan before its repair
round, and a plan from the same model with a very short prompt. This shows what the app's own steps add.

**Grading.** Code checks what can be counted, such as sample size and seeds. A language model answers yes/no
questions about the traps. Its "yes" only counts with a quote that code finds in the plan.

**Can the grading model be trusted?** Two checks are planned for this:

1. *Known answers:* 11 questions about a fixed plan. It got 11 of 11 right on 30 December 2026. These questions
   are easy, so this only shows that the grading works at all.
2. *Comparison with a person:* Chris rates up to 60 random answers without seeing the model's answer or how the
   plan was made. The script then reports how often both agree, also corrected for chance (Cohen's kappa).

**Changes to the planner before the first run.** Plans now say what the seeds change, and name every part of a
change request that was not carried out. The prompt and the code were changed by an agent that had not seen the
cases, and tried out only on the 10 older sample ideas.

**Order of the steps**

| Step | Status |
|---|---|
| Script, cases and 25 tests | Done |
| Known answers | Done, 11 of 11 |
| Chris checks the cases | Done |
| 3 runs per case | Done, 111 runs for $0.23, none failed |
| Chris rates the sheet, then the comparison | Skipped for lack of time, so the trap numbers stay provisional |

**First results** (average share passed, `docs/results/plan_quality.json`):

| 22 research ideas | Fixed checks | Case rules (code) | Traps (model) |
|---|---|---|---|
| Plan the app shows | 0.97 | 0.77 | 0.45 |
| Same plan before the repair | 0.94 | 0.62 | 0.47 |
| Same model, very short prompt | 0.81 | 0.64 | 0.32 |

- **The app's plans handle more traps than a short prompt:** +0.13, with a 95 % interval from +0.05 to +0.22.
  A second judge did not confirm this, see below.
- **They still miss about half of the traps.** So "complete" does not mean "good".
- **The repair round does not help with traps:** -0.02, interval from -0.06 to +0.02. It fixes what the fixed
  checks find, and those checks are the ones it is told about.
- **Difficult inputs and change requests:** the rules checked by code held in 57 of 57 and 155 of 162 cases. All
  7 misses came from one request, a lower false positive rate that forces several other changes.
- **Not a fair comparison:** the three general questions (0.75 against 0.47). The app's prompt asks for one of
  the three things, what the seeds change, and the short prompt does not. Without it, it is 0.66 against 0.62.

**Second judge.** Gemini 3.8 Flash graded the same stored plans (`evals/second_judge.py`, $0.46). It also got the
11 known answers right. Both judges gave the same answer to 82 % of 1,213 questions (Cohen's kappa 0.64). Before
the run, less than 80 % was set as the mark for "unreliable".

| Traps handled, 22 research ideas | The app's plan | Very short prompt | Difference (95 % interval) |
|---|---|---|---|
| Claude Haiku 5.5 | 0.45 | 0.32 | +0.13 (+0.05 to +0.22) |
| Gemini 3.8 Flash | 0.52 | 0.48 | +0.04 (-0.03 to +0.11) |

- **Holds with both:** the app's plans miss about half of the traps, and the repair round does not help with them.
- **Does not hold with both:** that the app handles more traps than a short prompt. With Gemini, the lead is
  small and could be chance.
- **Gemini is more lenient:** of the 220 different answers, it said yes in 171. Nobody knows which of the two is right.
- One run per case was planned. It cost less than expected, so all three were graded. The first run alone gave
  81 % agreement and leads of +0.13 (Claude) and +0.08 (Gemini), neither clearly above chance.

No person has checked the grading, so all trap numbers stay provisional.

**Limits.** The grading model, Claude Haiku 5.5, also reviews the claims in the app's plans, so it may share
blind spots with them. The planner's prompts must not be changed after looking at these results, or the cases become a practice set.

## What is not proven yet

- How good the plans are. The first results rest on a grading model that has not been compared with a person.

- How well the prior work check does on ideas from real users. 10 drafted ideas are few.
- Whether researchers find the app useful. Two or three testers will use it in January.
- Whether the AUC limit of 0.60 is a good one.
- That the filter finds every way to hide instructions in a paper. It cannot know them all.
