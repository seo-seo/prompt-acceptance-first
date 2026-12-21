# Contributing to prompt-acceptance-first

Thanks for taking a look. This repository ships a small, local-first prompt
acceptance-workbench: failable assertions, an evidence-grading vocabulary, and
a no-key assertion generator in a single-file demo.

## Ways to contribute

- **Documentation and translations:** checklist wording, examples, and
  language translations are welcome.
- **Bug fixes:** open an issue with a reproducible case before sending a patch.
- **New features:** please open an issue first to discuss the scope. The demo
  stays client-side and dependency-free by design; larger additions (model
  judge, streaming, history, template library, variable forms, CORS proxy) are
  tracked as future options, not silently merged.

## Local checks

The demo is a single static file and runs without a build step. The automated
self-check is:

```bash
python3 tests/selftest.py
```

It uses Playwright for Python and a local Chromium. Exit code 0 means all
checks passed. The repository does not rely on CI: the recorded result is a
local test run, not a continuous-integration badge.

## Before you open a pull request

- Do not commit API keys, tokens, passwords, internal hostnames, IP addresses,
  private email addresses, or customer data. Example configuration must use
  placeholders such as `YOUR_API_KEY`.
- Keep examples free of real customer cases.
- Preserve the `NOTICE`, `THIRD-PARTY/` attribution, and license files.
- Code changes should keep the demo working from a double-clicked file and from
  a static file server.

## Commit identity

Use a public-facing commit identity. Do not use a private personal email
address in commits.
