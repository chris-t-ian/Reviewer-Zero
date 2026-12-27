# Results

## Random splits (milestone 1)

`random_splits.jsonl`: 400 random splits of texts from one source each, 100 per benchmark set,
through the same parser and classifier as the app (`evals/random_splits.py`). A correct check flags
about 5 % of them. The target was 2 to 8 %. The rerun of 27 December 2026 covers every split with a
repeated text, after the parser started to leave out texts that occur in both groups.
