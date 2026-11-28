# Security policy

## Supported version

Phase 1 (0.1.x) is the version in progress. It is a local, single-player toy.
There are no accounts and no stored personal data.

## Reporting a problem

Please open a GitHub issue if you find a weakness in this repository, or email
the maintainer if the report itself would show someone how to exploit a live
deployment. There is no bug-bounty programme.

## How phase 1 is put together

- The pet lives in a SQLite file, `data/pet.sqlite3` unless `PET_AI_DB` says otherwise.
  That file is gitignored. It is not an account system and it should stay on your machine.
- The browser is not allowed to send mood, coins, or meters. `POST /api/action`
  accepts one field, `action`, and Pydantic rejects anything else.
- Dynamic text in the page is assigned with `textContent`. The scripts do not
  use `innerHTML`.
- Responses set `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`,
  and `X-Frame-Options: DENY`. API responses are `Cache-Control: no-store`.
- There is no authentication. Do not expose the server on an untrusted network.
  The documented command binds to localhost.

## Secrets

Do not commit `.env` files, API keys, tokens, or database files. `.env.example`
holds placeholders only. Phase 1 does not read it.

A later chat feature may use the Gemini free tier, the Groq free tier, or a
local Ollama server. Paid providers, including OpenAI, are out of scope. Keys
for the free tiers, if you ever create them, belong in `.env` on your machine.

GitHub Actions runs [gitleaks](https://github.com/gitleaks/gitleaks) on the
repository history. Dependabot opens update requests for pip and Actions.

## Dependencies

Runtime and test packages are pinned in `requirements.txt`. CI installs that
file on Python 3.11 and 3.12 and runs `ruff` and `pytest`. CodeQL analyses
Python, JavaScript, and the Actions workflows.
