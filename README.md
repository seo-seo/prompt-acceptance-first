# prompt-acceptance-first

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![Tests: local 158 passed](https://img.shields.io/badge/tests-local%20158%20passed-brightgreen)](tests/selftest.py)
[![Release: v0.1](https://img.shields.io/badge/release-v0.1-orange)](#)

> Turn prompt acceptance from "this feels better" into **failable acceptance
> criteria**, an **evidence-grading** vocabulary, and a **local gate** you can
> run on your own output — no signup, no server, no uploaded key.

**English** · [中文](./README.zh-CN.md)

---

## Try it

- **Online demo (single-file workbench, runs in the browser):**
  [Open the prompt acceptance studio](https://prompts.viviai.com/tools/studio/?utm_source=github&utm_medium=readme&utm_campaign=oss&utm_content=demo)
- **Run it locally:** open [`demo/index.html`](demo/index.html) directly, or
  serve the repo root with any static file server. The demo has no build step
  and no runtime dependency.
- **Methodology docs:** [prompts.viviai.com](https://prompts.viviai.com/?utm_source=github&utm_medium=readme&utm_campaign=oss&utm_content=docs)

## What this is for

When you ship a prompt to production, "answers clearly" or "sounds
professional" cannot be checked. This project helps you write
**prompt acceptance criteria** that can fail: observable conditions, thresholds,
and checks that run against an actual LLM output, plus an evidence grade for
every claim you make. It covers **LLM output validation** and a reusable
**prompt guardrails checklist** for writing, code, data, support, research, and
generic tasks.

### Assertion types (engine + one-to-one with the checklist)

| Type | Param | What it checks |
|---|---|---|
| `must` | comma-separated terms, or `/regex/flags` | Required terms appear |
| `must_not` | comma-separated terms, or `/regex/flags` | Banned terms stay out |
| `format` | `json` / `list` / `headings` / `codeblock` | Output shape parses or matches the requested structure |
| `length` | `100-500`, `100+`, `-500` | Character count inside the range |
| `term` | `canonical=alias1,alias2` | Canonical wording is used; non-standard aliases are absent |
| `manual` | human-review note, optional evidence hint | Reviewed by a person; never auto-PASSes |

Verdicts are `PASS` / `FAIL` / `UNKNOWN`. A manual item stays `UNKNOWN` until a
human confirms it; the summary never upgrades `UNKNOWN` or `FAIL` to all-PASS.

### Evidence grades

- **A** — primary source plus a reproduced run with openable links; test
  results and numbers allowed.
- **B** — two or more independent sources agree; write "sources agree", no
  performance numbers.
- **C** — single or secondhand report; marked unverified, not a gate rule.

## How this differs from a prompt optimizer

Optimizer-focused tools mainly rewrite wording so a prompt sounds sharper.
This project centers the other half: **failable acceptance criteria**,
**A/B/C evidence grading**, and a **local runner** that judges output against
those criteria. If you configure a model key, the browser sends requests
directly to the chosen vendor; the key stays in browser local storage and is
not sent through this project's server. This is a factual comparison of scope;
no other project's code or wording is copied here.

## Project layout

```
prompt-acceptance-first/
├── demo/index.html            # zero-dependency single-file workbench
├── tests/selftest.py          # 36-check local regression (Playwright + Chromium)
├── docs/checklist.en.md       # English guardrails checklist
├── docs/checklist.zh-CN.md     # 中文验收清单
├── examples/assertions.json    # two sample assertion sets
├── THIRD-PARTY/                # upstream license attribution
├── NOTICE                      # non-endorsement + trademark + attribution
└── LICENSE                     # Apache-2.0 (code, scripts, demo, rules, checklists, software docs)
```

The long-form articles on the docs site stay on the site to serve search; the
repository holds rules, the engine, the gate script, the minimal demo, and
summary checklists that link back.

## Documentation deep links

- [Failable acceptance criteria](https://prompts.viviai.com/rules/failable-acceptance/?utm_source=github&utm_medium=readme&utm_campaign=oss&utm_content=failable-acceptance)
- [Evidence grading A/B/C](https://prompts.viviai.com/rules/evidence-grading/?utm_source=github&utm_medium=readme&utm_campaign=oss&utm_content=evidence-grading)
- [Rules index](https://prompts.viviai.com/rules/?utm_source=github&utm_medium=readme&utm_campaign=oss&utm_content=rules)
- [Evaluation loop](https://prompts.viviai.com/evaluation/?utm_source=github&utm_medium=readme&utm_campaign=oss&utm_content=evaluation)

## Run the local self-check

```bash
python3 tests/selftest.py
```

Requires Playwright for Python and a local Chromium (override the binary with the
`CHROMIUM` env var). Exit code 0 means all 158 checks passed. This repository
does not rely on CI; the badge above records a **local** test run, not a
continuous-integration pipeline.

## What the demo includes

- **BYOK model profiles:** save, switch, and remove multiple vendor
  configurations; the key stays in browser local storage and is excluded from
  any exported payload.
- **Draft history:** save task snapshots and restore an earlier draft.
- **Variable substitution:** fill `{{placeholder}}` variables in a small
  dialog and apply the result.
- **Assertion JSON import/export:** download the current assertion set and
  load a valid JSON set back in.
- **Local assertion runner:** all rule evaluation runs in the browser; no
  upload of your prompts or outputs.

## Not implemented yet (honest scope)

The following are tracked as possible future work and are **not** supported
yet: a C-grade model judge, streaming output, a template library, and a CORS
proxy. The demo works offline for all local assertion generation and judging;
model calls only appear if you configure a key.

## Contributing & security

- [Contributing guide](./CONTRIBUTING.md)
- [Security policy](./SECURITY.md)

## License

Everything in this repository — code, scripts, the `demo` application, JSON/YAML
rules, checklists, and accompanying software documentation — is licensed under
the **Apache License 2.0**; see [`LICENSE`](LICENSE).

Signed evaluation sets, paid skill packs, and commercial/enterprise authorization
packages are **not** included in this repository and all rights in them are
reserved. If a commercial license or a published evaluation set is offered in
the future, it will be released under separate terms.

See [`NOTICE`](NOTICE) for third-party attribution, the no-endorsement
statement, and trademark terms. The "Viviai" name and logo are not transferred
by this release.
