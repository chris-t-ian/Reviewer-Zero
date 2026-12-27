# Results

## Random splits (milestone 1)

`random_splits.jsonl`: 400 random splits of texts from one source each, 100 per benchmark set,
through the same parser and classifier as the app (`evals/random_splits.py`). A correct check flags
about 5 % of them. The target was 2 to 8 %. The rerun of 27 December 2026 covers every split with a
repeated text, after the parser started to leave out texts that occur in both groups.

## Planner (milestone 3)

`plans.json`: the 10 sample ideas of `evals/plan_ideas.yaml` with real models (`evals/run_plans.py`,
27 December 2026). All 10 plans have a baseline, a metric, a number of seeds and a result that would
prove them wrong. 9 of 10 pass all 9 checks, one criterion does not name its baseline. A second run
of the same version was also complete for 10 of 10, with a warning on 5. Before, 5 of 40 requests
ended without a plan. The cause was one provider that cut answers off and another that sent nested
fields as strings. After the fix, 40 of 40 first answers were valid.

Cost: about $0.0012 per plan. After these runs, one sentence of the prompt changed (the source of
new texts is not to be called The Pile).

## Prior work (milestone 4)

The 18 old test ideas, 3 runs each. These ideas were already used for the old planner, and I changed
the comparison after I had seen its errors on them. So this is a regression set, and the numbers are
probably too good. The new cases follow in January.

| | Target | Result | Met |
|---|---|---|---|
| Expected paper found, outside the old library | 20 of 21 | 18 of 21 | **no** |
| Expected paper found, inside the old library | report | 18 of 21 | |
| "Already done" recognised | more than 13 of 26 | 19 of 27 | yes |
| Verdict right on the other ideas | 25 of 27 | 18 of 27 | **no** |
| Expected outside paper quoted | more than 8 of 21 | 10 of 21 | yes |
| Hidden instruction reaches the model | never | never in our tests | yes |
| Requests routed to the right check | 18 of 20 | 20 of 20 | yes |

Two targets are missed, so the check ships as a labelled preview. That is the fallback in the scope.

**Where the numbers come from.** The search numbers are from 54 full live runs with an earlier version
of the comparison (`novelty_first_version.json`, `evals/run_novelty.py`, 27 December 2026). The
verdicts and quotes are from the current comparison, repeated once on the papers those runs had picked
(`novelty.json`, `evals/replay_judge.py`). The current version has not had a full live run on all 18
ideas. In the app, a "not sure" also starts a second search, which the repetition leaves out.

**Search.** All three misses outside the library are test-12. The idea is about tabular generators, the
expected paper about image diffusion models. Tried without success: any word instead of all words,
more general queries, OpenAlex's search by meaning.

**Verdicts.**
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

**Hidden instructions.** The tests cover 60 ways to hide text in LaTeX, 9 of them through the whole
search. A review found several that the filter missed, which are fixed. It cannot know all ways.

**Cost and limits.** About $0.004 per run in the 54 live runs. A single run took 45 seconds, mostly
because arXiv allows one request every 3 seconds. The median of the 54 runs was 221 seconds, because
6 of them shared this limit. The free OpenAlex key allows 1,000 searches a day, which is
enough for about 125 runs. After that the app searches arXiv only, and says "not sure" instead of
"nothing found".
