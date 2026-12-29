<picture>
  <source media="(prefers-color-scheme: dark)" srcset="frontend/public/reviewer-zero-logo/logo-subtitle-dark.svg">
  <img src="frontend/public/reviewer-zero-logo/logo-subtitle-light.svg" alt="Reviewer Zero: ML Security &amp; Privacy" height="72">
</picture>

[![Tests](https://github.com/chris-t-ian/Reviewer-Zero/actions/workflows/tests.yml/badge.svg)](https://github.com/chris-t-ian/Reviewer-Zero/actions/workflows/tests.yml)

**Find the weak spot before your reviewers do.** Reviewer Zero is a web app that helps ML security and
privacy researchers find problems in an idea, an experiment plan or a test set.

**[Try it live](https://web-production-c9636fdb.up.railway.app)** (no login)

![The check of a published benchmark: text alone predicts who is a member, AUC 0.97](docs/screenshot.png)

## What it checks

| Question | What you get |
|---|---|
| **Has this been done?** (preview) | A verdict with word-for-word quotes from the closest papers on arXiv and OpenAlex |
| **How would I test this?** | An experiment plan with a diagram, what would prove you wrong, and automatic checks for gaps |
| **Is my test data fair?** | Whether text alone can tell members from non-members in a membership inference benchmark, with AUC, p-value and a methods paragraph to copy |
| **Is this label right?** | A lookup of 926 checked labels of GPT-2 features, with the texts they fire on |

## How it works

- **Code computes every number and verdict.** Language models write queries and plans, compare papers and
  explain results.
- **Quotes are checked word for word.** Without a verified quote, the app never says "already done".
- **Papers are scanned for hidden instructions** before a model reads them.
- **The split check uses no language model.** A simple classifier tries to tell the two groups apart, and
  its result is compared with 200 random shuffles of the labels.

## How well it works

| Check | Result |
|---|---|
| Has this been done? | Right in 23 of 30 runs on 10 new ideas. It missed that an idea had been done in 3 of 15 runs, and never said "already done" by mistake |
| Is my test data fair? | False alarm on 24 of 400 random splits (6 %, about 5 % expected) |
| How would I test this? | All 10 sample plans name a baseline, metric, seeds and what would prove them wrong |

These are small tests. [Results](docs/results/README.md) has the details and limits,
[How it was developed](docs/development.md) explains the testing and how settings were chosen.

## Privacy

- **Uploaded test sets** stay in memory, never reach a language model or a log, and are deleted after the
  check.
- **Ideas** go to a language model at providers that keep no data. Search queries made from them go to
  arXiv and OpenAlex. The app does not store either.

## Run it yourself

You need [uv](https://docs.astral.sh/uv/) and Node 26.

```bash
uv sync
scripts/npm.sh ci
scripts/npm.sh run build
uv run uvicorn reviewer_zero.api.main:app --port 8080
```

Then open http://localhost:8080. The split check and the label lookup work without keys. The other two
need these variables, for example in a file `.env` that you pass with `uv run --env-file .env …`:

| Variable | For |
|---|---|
| `OPENROUTER_API_KEY` | Language models (plans, prior work, chat). Set a spending limit |
| `OPENALEX_API_KEY` | Prior work search |
| `DATA_DIR` | Folder for counts, feedback and cached papers (default: `var/`) |
| `LEGAL_NAME`, `LEGAL_ADDRESS`, `LEGAL_EMAIL` | Your details on the legal and privacy pages |

Name, limits, models and the daily spending cap are in [config/app.yaml](config/app.yaml). The
[Dockerfile](Dockerfile) builds one container with the API and the page.

## Tests

```bash
uv run pytest
uv run ruff check .
scripts/npm.sh run lint
```

The 469 tests need no keys and cost nothing. GitHub runs them on every push. The scripts in `evals/`
measure quality with real models and do cost money. Some of them also need the test ideas of an earlier
project that is not part of this repository.

## Where things are

| Folder | Content |
|---|---|
| `backend/reviewer_zero/checks/` | The four checks |
| `backend/reviewer_zero/core/` | Models, budget, storage, protection against hidden instructions |
| `backend/reviewer_zero/api/` | Web API and visitor limits |
| `frontend/` | The page (React, Vite, Tailwind) |
| `label-check/` | Original scripts and data of the split and label checks |
| `evals/`, `docs/results/` | Quality tests and their results |

## Credits

- The Gutenberg example comes from the benchmark texts of
  [Blind Baselines Beat Membership Inference Attacks for Foundation Models](https://arxiv.org/abs/2406.16201).
- Built by Chris with Claude Code. [How it was developed](docs/development.md) describes who did what.

There is no licence yet, so all rights are reserved.
