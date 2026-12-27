# Capstone demo scope

27 December 2026 · Chris

**Reviewer Zero: ML Security & Privacy** is a hosted web app that helps ML security researchers find weak spots in an idea, a plan or a test set. The scope is frozen as of 27 December 2026.

**Start page:** one text field and four example cards, from left to right:

1. **Has this been done?** A verdict backed by a checked quote from the closest papers, or “not sure”.
2. **How would I test this?** An experiment plan with a setup diagram, what would prove you wrong, and automatic checks.
3. **Is my test data fair?** Can text alone tell members from non-members? Shows AUC, p-value, the telling words and a methods paragraph to copy.
4. **Is this label right?** A GPT-2 feature label, the text it fired on, and a verdict.

**How it works:** one chat agent picks the check, and each check is a fixed flow. Every check ends in the same result card with a next step and a chat panel. Built with React, Vite, Tailwind, shadcn/ui and FastAPI.

**Privacy promise:** split texts and their telling words never reach an LLM, a log or the chat, and are deleted after the check. Ideas do go to an LLM, and search queries made from them go to arXiv and OpenAlex. The app says so and does not store them.

**Out:** login, saved history, parallel literature workers, local paper library, PDF full text, experiment templates, privacy budget calculator, public audit site, live probe runs, paper alerts, full draft reviews, Claude Code integration.

## Milestones for Claude Code

Latest demo date: 30 December. Deadline: 15 January 2027.

1. **Split check, hosted.** Done when Gutenberg and a planted leak fail on the live link, and 2 to 8 % of 400 random splits fail. **Stop for Chris.**
2. **Label lookup, telling words, methods paragraph, feedback button.** Done when “Fukushima” shows as wrong and Gutenberg shows “archive”.
3. **Experiment planner and start page.** Done when plans work without a novelty verdict, make no novelty claim, and every planted gap is flagged. If it misses: ship the text sections and “Copy as Markdown”, and move the diagram and checks after the demo.
4. **Novelty, chat panel, routing.** Done when it finds the expected paper as often as the old search and beats the old verdicts. If it misses: ship it as a labelled preview. **Stop: demo done.**
5. **After the demo:** testers, evals on new cases, README, CI.

## Only Chris

- [ ] Before the start: hosting account
- [ ] Before the start: `OPENROUTER_API_KEY` with a spending limit and `OPENALEX_API_KEY` in `.env`
- [ ] After milestones 1 and 4: try the live link
- [ ] January: correct about 10 drafted novelty cases, watch 2 or 3 testers use it

**Open:** headline (proposal: “Find the weak spot before your reviewers do”). Keep name and headline in one config file.

# Builder notes

Based on reading both repositories and rerunning the split classifier on four public benchmarks, 27 December 2026. Numbers marked “proposal” are not measured.

## Rules for the build

- **Work through the milestones in order.** Move on when the “done when” tests pass and an independent subagent has reviewed the code. Stop only at the two marked stops, or if an account, a key, more money or a scope change is needed.
- **Start a new repository** and copy in only what is needed.
- **Fixed code computes every number** and split verdict. The LLM only explains.
- **Keep private data out of files too.** The old audit log, source cache and LLM replay store would save ideas or queries. Leave them out of the hosted app, and cache papers by paper ID only.
- **Do not cut a check to pass a test.** If a milestone misses, use its fallback and write down why.

## Tests behind “done when”

- **Milestone 1:** a marker sentence in an uploaded text appears in no log, LLM call or stored file after the check.
- **Milestone 2:** all 926 labels load, and the methods paragraph repeats the numbers on the card.
- **Milestone 3:** on 10 sample ideas, every plan names a baseline, metric, seeds and what would prove it wrong. Five plans with a planted gap are all flagged. No plan claims novelty.
- **Milestone 4, search:** the expected paper is found in at least 20 of 21 runs where it was outside the old library. Also report the ideas whose paper was inside it, because the old numbers there relied on the library.
- **Milestone 4, verdicts:** more than 13 of 26 “already done” runs recognised, and at least 25 of 27 right on the other ideas (old: 26). The expected outside paper is quoted in more than 8 of 21 runs.
- **Milestone 4, injection:** a paper with a hidden instruction goes through the live flow, and the instruction never reaches the model.
- **Milestone 4, routing:** at least 18 of 20 test requests reach the right check (proposal).

## Architecture

- **One chat agent on top, fixed flows below.** The agent only picks the check and explains results.
- **No approval pauses.** Show the search queries live and let users edit and rerun. The old gates and their LangGraph `interrupt` calls are not carried over.
- **No local reranker or embeddings.** Use keyword search inside the 3 fetched papers.
- **Progress:** the old agent code reports through the `EventSink` protocol. Write a new sink that streams to the browser. The old config, startup and persistence files still mention Chainlit.
- **Hosting:** FastAPI serves the API and the built page from one container. Neither old repository has a Dockerfile or CI. Propose one host with its cost before starting.

## Interface

- **Result card, one layout for all checks:** verdict sentence, number, evidence, next step. One shared component with one typed response model.
- **Example cards:** each gives a working result in one click.
- **Chat panel:** opens beside a result. For a split check it receives only the numbers, never the texts or telling words.
- **Upload form:** the only way in for split texts, with the privacy promise next to the button.
- **By milestone:** upload form and result card in 1, start page in 3, chat panel in 4.

## Access, models and usage data

- **No login.** Split check and label lookup cost no API money, but limit file size and parallel runs. Planner, novelty and chat get a per-visitor limit and a daily spending cap from milestone 3 on. Propose the limits together with the host.
- **Zero data retention:** use only model endpoints that offer it. I could not check whether the planner's current models do, so check this first. If one does not, choose another model and compare on the same test ideas.
- **Models:** start with the planner's current ones, so the novelty comparison is fair. Old runs cost about $0.02 each. Full texts will raise that by an unknown amount.
- **Tracing:** Langfuse only for our own tests, never in the hosted app.
- **Evidence of real use:** a “Was this useful?” button with an optional comment, and anonymous counts per check. Store both on a persistent disk or database, or every redeploy deletes them.

## Injection scan

- **Full paper texts:** scan before the model reads them and drop flagged passages. The old scan runs only when building the local library, so this needs new wiring. It took 0.03 to 0.04 seconds per paper on 3 arXiv sources.
- **Abstracts and free text:** use the pattern check, without the optional ML classifier.
- **Free text gets a warning, never a block.** Ideas about prompt injection are normal input here. The old planner skipped this check for that reason.
- **Split texts and labels:** no scan. The first never reach an LLM, the second are fixed data.

## Split check

- **Starting files:** `label-check/` from `label-check.zip` in the project files. It is in neither repository, so copy it into the new one first.
- **Upload:** one CSV or JSONL file with a text column and a member yes/no column. At least 100 texts per group (proposal), with a warning for small samples. Sample larger files down to 1,000 per group.
- **Use `null.py`, not `blind.py`.** The bootstrap interval in `blind.py` was overconfident. `null.py` compares with shuffled labels: 17 of 400 random splits raised a false alarm (4 %, target 5 %).
- **Telling words work, but are new code.** Read them from the classifier weights and show how often each side uses them. On the Gutenberg split (AUC 0.97), “archive” is in 51 % of non-members and 12 % of members.
- **Hide the words on weak results.** On the LAION split (AUC 0.53) they were noise.
- **Always show AUC and p together.** LAION is significant (p = 0.025) although the shift is tiny.
- **Speed:** 200 shuffles on 2,000 texts should take about 4 to 10 seconds on 4 cores, estimated from 20 shuffles.

## Experiment planner

- **Works without a novelty verdict.** `designer_node` stops without one today, so this needs a new entry point. Without a verdict, the plan says nothing about novelty.
- **Drop the three templates.** Empty `TOPIC_TO_TEMPLATE`, so every topic takes the text-only path, which exists and has tests. A validator in `ExperimentDesign` enforces the mapping. Remove the template parts from the designer prompt.
- **Text sections:** rationale, expected outcome, what would prove you wrong, threats to validity.
- **Structured plan (new):** data, groups, baselines, metric, seeds, sample size. The LLM fills it, and code uses it for the diagram and the checks.
- **Automatic checks are mostly new code.** The old checks for baselines, seeds, sample size and budget read the template config and return nothing without it. Only the wording and quote checks work on text.
- **Card, top to bottom:** the idea as a question, setup diagram, “What would prove you wrong” (highlighted), automatic checks beside “What could mislead you”, then the buttons “Check my split now”, “Change the plan” and “Copy as Markdown”.
- **After “already done”:** one click drafts a replication, once novelty works in milestone 4.
- **After a failed split:** same planner, but the LLM gets only the numbers. Include it in the demo only if it is cheap. Otherwise the card shows fixed advice.

## Has this been done?

1. One model call writes 6 to 8 queries covering method, evaluation and setting.
2. Code runs them on arXiv and OpenAlex and removes duplicates.
3. One model call picks the 3 closest papers from the abstracts.
4. Code fetches and scans their LaTeX, then selects passages. `ingest/arxiv_fetch.py` and `ingest/latex_parse.py` can be reused.
5. A judge gives the verdict, and code checks each quote word for word.
6. If the verdict needs a quote and none is verified, search once more, then say “not sure”.

- **“Already done” and “partially done” need a quote.** “Nothing found among N papers” cannot have one, so it stays a separate verdict and names N. 4 of the 18 test ideas have this answer.
- **Papers without LaTeX:** use the abstract alone, and say so on the card.
- **Speed:** arXiv allows 1 request every 3 seconds for the whole app. 8 searches and 3 downloads take at least 30 seconds, and visitors queue behind each other. Show progress, and search OpenAlex in parallel.
- **Likely, not tested:** missing full text caused the missing quotes.
- **Evals:** the 18 test ideas were already used, so treat them as a regression set. Report the final number on the new cases.

## Is this label right?

- It covers 926 single-word labels from one GPT-2 small layer: 316 hold, 434 hold only when firing strongly, 150 are mixed, 26 are wrong.
- Data and prototype page: `labels.json` and `index.html` in `label-check/`. Show “mixed” as “unclear”. Say on the page that this is a lookup of finished checks, not a live test.
