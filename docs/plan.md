# Approved plan (Chris, 27 December 2026)

- **Host:** Railway, one container, Amsterdam, volume at `/data`. Free trial first (2 shared cores,
  1 GB RAM, 0.5 GB disk), Hobby before the demo.
- **Models:** main `deepseek/deepseek-v4-flash-20260423`; judge and critic
  `anthropic/claude-haiku-5.5-20261007`. The planner's Gemini models only have Safety Retention
  endpoints, which are not strict zero data retention.
- **Zero retention:** `zdr: true` still allows Safety Retention endpoints on self-serve accounts, so
  requests also name an explicit provider list, checked against OpenRouter's public list.
- **Money:** live app at most $1 per UTC day. Own test runs at most $7 in total, then ask.
- **Per run:** plan $0.03, novelty $0.10, chat message $0.01.
- **Visitor limits:** split 10 per hour, 1 at a time, 20 MB per file; labels 60 per minute;
  plans 10, novelty 5, chat 30 per day. One split and one novelty run at a time, 5 waiting each.
  Failed runs do not count, but only as often as the limit itself, because they cost money too.
- **Split verdict:** p > 0.05 no shift found; else AUC < 0.60 small shift (words hidden); else fail.
  0.60 is a proposal, not a measured value.
- **Benchmark texts:** no licence in the source repository, so only the Gutenberg excerpts are bundled.
- **Git:** small commits directly on `master`.

## Changes after the freeze

- **28 December 2026, Chris:** the checks move from the top of the page into a menu at the top right.
  New pages: About, privacy notice, terms of use, legal notice (drafts with marked gaps). The operator's
  details are the Railway variables `LEGAL_NAME`, `LEGAL_ADDRESS` and `LEGAL_EMAIL`, never in Git.
- **28 December 2026, Chris:** Reviewer Zero brand. Orange only marks weak spots a check found, the active
  step and the focus; errors are red with an icon. Logo files: `frontend/public/reviewer-zero-logo/`.
- **28 December 2026, Chris:** the privacy note stands beside the button on the start page.
- **29 December 2026, Chris:** the split check's page explains how the check works.
- **29 December 2026, Chris:** final privacy notice and terms of use. The exact wording is in
  `docs/legal-texts.md`, and a test compares it with the page. Decisions behind it:
  - Chris runs the app personally. The data protection authority is the one in Berlin.
  - Anyone aged 18 or over may use the app.
  - Test data may include published texts that mention people. Private, confidential or sensitive data is
    not allowed. Text fields and the chat are for neither personal nor confidential data.
  - One line beside each start button points to the terms. No checkbox. The label lookup has no line.
  - Feedback is deleted by hand on 31 March 2027, in the container with
    `.venv/bin/python scripts/delete_feedback.py --yes`. The script names the database it used: it has to
    be the one in `/data`.
- **29 December 2026, Chris:** the privacy notice corrected to match the app: what goes to the language
  models and to arXiv, how long passages of papers are kept, and that feedback is deleted by hand.
- **29 December 2026, Chris:** the note about ideas or test data and the terms line are one short text
  beside the start button, without the lock. The details are in the privacy notice.
- **30 December 2026, Chris:** the plan says above its automatic checks that they don't replace an expert's
  review, because the quality test found that complete plans can still miss a lot.
- **30 December 2026, Chris:** new title and a subheading on the start page, both in `config/app.yaml`.
