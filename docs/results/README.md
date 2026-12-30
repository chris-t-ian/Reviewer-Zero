# Results

## Random splits (milestone 1)

`random_splits.jsonl`: 400 random splits of texts from one source each, 100 per benchmark set,
through the same parser and classifier as the app (`evals/random_splits.py`). A correct check flags
about 5 % of them. The target was 2 to 8 %. The rerun of 27 December 2026 covers every split with a
repeated text, after the parser started to leave out texts that occur in both groups.

The reason for that change is a review of 27 December 2026: 20 random splits of 300 texts plus 80 texts that
occur 5 times each, with the members first in the file. All 20 were flagged. Without the texts that occur in
both groups, 0 of 20 were. The raw data of this test was not kept.

## Planner (milestone 3)

`plans.json`: the 10 sample ideas of `evals/plan_ideas.yaml` with real models (`evals/run_plans.py`,
27 December 2026). All 10 plans have a baseline, a metric, a number of seeds and a result that would
prove them wrong. 9 of 10 pass all 9 checks, one criterion does not name its baseline. A second run
of the same version was also complete for 10 of 10, with a warning on 5. Before, 5 of 40 requests
ended without a plan. The cause was one provider that cut answers off and another that sent nested
fields as strings. After the fix, 40 of 40 first answers were valid.

Cost: about $0.0012 per plan. After these runs, one sentence of the prompt changed (the source of
new texts is not to be called The Pile).

## Planner: quality of the plans (30 December 2026)

`plan_quality.json`: 37 cases, 3 runs each (`evals/run_plan_quality.py`, `evals/plan_cases.yaml`). The app's plans
handled about half of the traps: 45 % according to Claude Haiku, 52 % according to a second judge, Gemini 3.8 Flash
(`plan_quality_second_judge.json`). A very short prompt for the same model got 32 % and 48 %, so a clear lead of the app
is not confirmed. No person has checked the grading. [How it was developed](../development.md) has the details.

## Prior work: final evaluation on new ideas (29 December 2026)

10 new ideas, 3 full live runs each (`novelty_new.json`, `evals/run_novelty.py`, ideas in
`evals/new_ideas.yaml`). Claude drafted the ideas and labels, Chris checked them and changed none. The
labels were committed before the first run (`c5e90b6`), and nothing was tuned on these ideas.

Score the saved runs again, without keys or cost:

```bash
uv run python evals/run_novelty.py docs/results/novelty_new.json 3 1 new
```

To repeat all 30 runs live, use a new file. That needs both keys and costs about $0.20:

```bash
uv run --env-file .env python evals/run_novelty.py my_runs.json 3 6 new
```

The number can differ a little, because the search results and the models' answers change.

| Label | Runs with the right verdict | Ideas right in at least 2 of 3 runs |
|---|---|---|
| Already done | 11 of 15 | 4 of 5 |
| Partly done | 6 of 9 | 3 of 3 |
| Nothing found | 6 of 6 | 2 of 2 |
| **All** | **23 of 30** | **9 of 10** |

- **The 7 misses:** 3 times "nothing found" for an idea that was done, 2 times "nothing found" for one that
  was partly done, and 2 runs that ended with an error.
- **No false "already done":** in none of the 14 finished runs on the other ideas.
- **Expected paper:** in the list for the picking model in 21 of 24 runs, picked and quoted in 18 of 24. The 2 failed
  runs count as misses here.
- **Stricter count:** for "partly done", 5 of 9 if the app also has to quote an expected paper. For "already
  done" it stays 11 of 15.
- **Hardest idea:** new-05 (are jailbreak resistance and privacy leaks related across models?), 0 of 3.
  Once the right paper was not picked, once the comparison found that method and measurement differ, once an error.
- **The errors:** the comparing model gave no valid answer three times in a row. A repetition on the same
  papers failed in 1 of 44 comparisons. There, the answer was complete but had one surplus field, and the
  model repeated it. The app now drops surplus fields from complete answers. After
  that, 0 of 44 failed, although the mistake came up once more. The answers of the two failed
  runs were not kept, so the same cause is likely but not certain. The numbers above are from before this fix.
- **Limits:** for the two "nothing found" ideas, nobody can be sure that no such paper exists. 10 ideas are few, and the 3 runs of one idea are not independent. Ideas drafted by a language
  model may be easier or harder than real ones.
- Cost: $0.18 for the 28 runs that finished. The cost of the 2 failed runs was not recorded.

## Prior work: old ideas (milestone 4)

These ideas belong to an earlier project and are not in this repository, so the numbers about them cannot be
repeated from here. The routing test can (`evals/run_routes.py`).

The 18 old test ideas, 3 runs each. These ideas were already used for the old planner, and I changed
the comparison after I had seen its errors on them. So this is a regression set, and the numbers are
probably too good. The final evaluation above uses new ideas.

| | Target | 27 December | 28 December | Met |
|---|---|---|---|---|
| Expected paper found, outside the old library | 20 of 21 | 18 of 21 | 18 of 21 | **no** |
| Expected paper found, inside the old library | report | 18 of 21 | 19 of 21 | |
| "Already done" recognised | more than 13 of 26 | 19 of 27 | 24 of 27 | yes |
| Verdict right on the other ideas | 25 of 27 | 18 of 27 | 18 of 27 | **no** |
| Expected outside paper quoted | more than 8 of 21 | 10 of 21 | 13 of 21 | yes |
| Hidden instruction reaches the model | never | never in our tests | | yes |
| Requests routed to the right check | 18 of 20 | 20 of 20 | | yes |

Two targets are missed, so the check ships as a labelled preview. That is the fallback in the scope.

**Where the numbers come from.**
- *27 December:* the search numbers are from 54 full live runs with the first version of the comparison
  (`novelty_first_version.json`, `evals/run_novelty.py`). The verdicts and quotes are from the second
  version, repeated once on the papers those runs had picked (`novelty_second_version.json`,
  `evals/replay_judge.py`).
- *28 December:* longer abstracts for the step that picks papers (see below). The whole check ran again
  with the old search queries, whose results were fetched again that day (`novelty.json`,
  `evals/replay_search.py`). So the step that writes the queries was not repeated.
- The two columns differ in more than the change. The fair comparison is the one in the next section.

**Search.** All three misses outside the library are test-12. The idea is about tabular generators, the
expected paper about image diffusion models. Tried without success: any word instead of all words,
more general queries, OpenAlex's search by meaning.

**Picking papers (28 December 2026).** In 10 of the 17 wrong runs of the second version, the
expected paper was in the list, but the model did not pick it for the comparison. For 2 of these runs
(test-10) the label itself looks outdated, see below. The model saw only the first
700 characters of each abstract, and 98 % of the abstracts are longer. Now it sees 1,500 characters of up
to 150 papers instead of 100, and names 6 papers, of which the first 3 are read.

Tested on 48 practice ideas that a model wrote from papers in no test case, each in a short version and
in one with a changed point (`picking.json`). One half was for choosing, the other for confirming. The
table counts how often the expected paper was among the 3 picked, if the search had found it:

| | Choosing | Confirming | Old test ideas |
|---|---|---|---|
| Before: DeepSeek, 700 characters | 39 of 44 | 41 of 46 | 27 of 37 |
| DeepSeek, 700 characters, names 6 | 41 of 44 | 39 of 46 | 27 of 37 |
| Claude Haiku, 700 characters | 39 of 44 | 41 of 46 | 32 of 37 |
| **DeepSeek, 1,500 characters, names 6, 150 papers (used)** | **42 of 44** | **44 of 46** | **31 of 37** |

- Case by case on the practice ideas, the new way is better 6 times and worse 0 times (sign test,
  p = 0.03). These 6 cases come from only 5 papers, and about ten ways were tried, so the size of the gain
  is uncertain.
- Three things changed together. Naming 6 papers alone brings nothing (80 of 90, as before), and the longer
  list contains no additional expected paper on the practice ideas. So the longer abstracts are the
  likely cause.
- The confirming half was used for Haiku first and then for the longer abstracts. "Names 6" alone ran on
  it only afterwards, to explain the gain.
- A first, more precise version of the practice ideas was too easy: every way found 20 or 21 of 22. They
  were rewritten before the results in this table.
- Whole check on the same searches, before and after (`novelty_short_abstracts.json`, `novelty.json`):
  "already done" recognised in 22 and 24 of 27 runs, other ideas right in 18 and 18 of 27.
- The first attempt at the "after" column stopped at a run in which the comparing model gave no valid
  answer. The script saved nothing, so all 54 runs were repeated, this time without an error. Counted
  strictly, one more run of the "after" column could be a miss.
- The saved search results (22 MB) are not in the repository, so the replay cannot be repeated exactly.
- Cost per run: $0.006 instead of $0.004.

**Verdicts.** The details below are about the second version (27 December).
- The first version was right on 15 of 27 other ideas, the current one on 18. It also lists what is
  missing in a paper. "Already done" needs all 4 points, an empty list and the judgement that the
  paper answers the idea.
- I also tried to call a paper "partly done" from 2 matching points on instead of 3. That gave 21 of
  27. It is not used, because I chose it after I had seen the results, and the labels are defined with
  3 of 4 points.
- Five of the other ideas accept two verdicts. The label itself is hit in 13 of 27 runs.
  An app that always says "partly done" would get 27 of 27 there, and 0 of 27 on "already done".
- For test-18, the labels accept "partly done" only if a listed neighbour is cited. The scoring rule of
  the file does not check this, and neither do we. Two runs say "partly done" without it. Counted
  strictly, the result is 16 of 27.
- The old evaluation also asked for a verified quote from an expected paper. Counted like that, it is
  18 of 27 for "already done" and 6 of 15 for the others.
- The label of test-10 ("partly done") looks outdated. In 2 of 3 runs the app says "already done" and
  quotes arXiv 2106.09667: "When using a fixed 300 poisoned examples, the attack success rate remains
  consistent regardless of dataset size". The label and the counts above are unchanged.

**Hidden instructions.** The tests cover 62 ways to hide text in LaTeX, 9 of them through the whole
search. A review found several that the filter missed, which are fixed. It cannot know all ways.

**Cost and limits.** About $0.004 per run in the 54 live runs. A single run took 45 seconds, mostly
because arXiv allows one request every 3 seconds. The median of the 54 runs was 221 seconds, because
6 of them shared this limit. The free OpenAlex key allows 1,000 searches a day, which is
enough for about 125 runs. After that the app searches arXiv only, and says "not sure" instead of
"nothing found".
