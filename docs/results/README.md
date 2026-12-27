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
