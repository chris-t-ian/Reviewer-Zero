<picture>
  <source media="(prefers-color-scheme: dark)" srcset="frontend/public/reviewer-zero-logo/logo-subtitle-dark.svg">
  <img src="frontend/public/reviewer-zero-logo/logo-subtitle-light.svg" alt="Reviewer Zero: ML Security &amp; Privacy" height="72">
</picture>

[![Tests](https://github.com/chris-t-ian/Reviewer-Zero/actions/workflows/tests.yml/badge.svg)](https://github.com/chris-t-ian/Reviewer-Zero/actions/workflows/tests.yml)

**Good ideas deserve a second look.** Reviewer Zero is a web app that helps ML security and
privacy researchers find problems in an idea, an experiment plan or a test set.

**[Try it live](https://web-production-c9636fdb.up.railway.app)** (no login) · **[Turing College Showcase](https://showcase.turingcollege.com/project/3fba8355-ed3a-4b1d-ae23-ec6031e578e7)**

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

## Architecture

```mermaid
flowchart TB
  accTitle: Architecture of Reviewer Zero
  accDescr: The page talks to a web API in one container on Railway. The API runs four checks and a chat agent. The split and label checks use no language model. The others reach language models through one model client, and the prior work check also searches arXiv and OpenAlex. The container stores counts, spending, feedback and passages of papers on a volume.

  page["Page in the browser<br/>(React)"]

  subgraph app["One container on Railway"]
    api["Web API (FastAPI)<br/>visitor limits, queues"]
    subgraph code["No language model"]
      split["Is my test data fair?<br/>text classifier"]
      label["Is this label right?<br/>lookup"]
    end
    agent["Chat agent<br/>names a check for<br/>the page to open,<br/>explains results"]
    plan["How would I test this?<br/>write, check, repair"]
    novelty["Has this been done?<br/>search, read, compare"]
    llm["Model client<br/>spending caps,<br/>allowed providers"]
  end

  disk[("Volume<br/>counts, spending,<br/>feedback, passages<br/>of papers")]
  models["OpenRouter<br/>DeepSeek V4 Flash,<br/>Claude Haiku 5.5"]
  search["arXiv, OpenAlex"]

  page <--> api
  api --> split & label & agent & plan & novelty
  agent & plan & novelty --> llm --> models
  novelty --> search
  app <--> disk
```

- **Each check is a fixed sequence of steps in plain Python.** The chat agent only names a check, which
  the page then opens, and explains results. It can't run checks or change a verdict.
- **All model calls go through one client.** It enforces the spending caps and only uses providers that
  OpenRouter lists as keeping no data.
- **Uploaded texts stay on the "No language model" side.** The chat gets only the numbers and the verdict.

## How well it works

| Check | Result |
|---|---|
| Has this been done? | Right in 23 of 30 runs on 10 new ideas. It missed that an idea had been done in 3 of 15 runs, and never said "already done" by mistake |
| Is my test data fair? | False alarm on 24 of 400 random splits (6 %, about 5 % expected) |
| How would I test this? | All 10 sample plans name a baseline, metric, seeds and what would prove them wrong. This shows that they are complete, not how good they are. A [first quality test](docs/development.md#testing-the-quality-of-plans-first-results-judge-not-yet-confirmed) has provisional results |

These are small tests. [Results](docs/results/README.md) has the details and limits,
[How it was developed](docs/development.md) explains the testing and how settings were chosen.

## Privacy

- **Uploaded test sets** stay in memory, never reach a language model or a log, and are deleted after the
  check.
- **Ideas** go to a language model at providers that keep no data. Search queries made from them go to
  arXiv and OpenAlex. The app does not store either.

## Security

Language models here read text from strangers: visitors' ideas and questions, and papers from the internet.
Either can contain instructions meant to steer the model (prompt injection). No filter catches all of them,
so the app also limits what a fooled model can do.

**Before a model reads the text**

- **Invisible characters are removed** from ideas, change requests, titles and abstracts.
- **Papers are searched for hidden text**, such as white or tiny print in the LaTeX source. The app removes
  it, then drops passages that address a model, also when they use look-alike letters. The result says when
  passages were left out.
- **Ideas get a warning, not a block.** Research on prompt injection has to quote such phrases.
- **Outside text is marked as data.** It stands between markers with a random code, and the prompts tell
  the model never to follow instructions inside them.

**If a model is fooled anyway**

- **It has little to misuse.** Models can't open links, run code or read files. They only fill in a fixed
  form, and code rejects answers that don't fit it. The most a model can trigger is one of the four checks
  from the start page, and searches on arXiv and OpenAlex.
- **Quotes must be real.** Code looks for each quote in the paper, word for word. Without a verified quote,
  the app never says "already done".
- **Some results are out of reach.** No language model takes part in the test data check or the label
  lookup, and the chat can't change a verdict.
- **Costs are capped** per run and per day, and each visitor has a daily limit.

**What this doesn't cover**

- The filters look for known patterns, so a new wording or a new way to hide text can get through.
- In the prior work check, a model decides which points of an idea a paper covers, and code derives the
  verdict from that. A fooled model could therefore still cause a wrong verdict.
- The automatic tests cover the filters, including 62 ways to hide text in LaTeX. We have not measured how
  often a real attack would succeed against the models.

The filters are in [text.py](backend/reviewer_zero/core/text.py) and
[hidden.py](backend/reviewer_zero/checks/novelty/hidden.py).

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

The 550 tests need no keys and cost nothing. GitHub runs them on every push. The scripts in `evals/`
measure quality with real models and do cost money. The [results](docs/results/README.md) show how to score
the 30 saved prior work runs again for free. Some scripts also need the test ideas of an earlier project that
is not part of this repository.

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
