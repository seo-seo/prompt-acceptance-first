# Prompt Acceptance Checklist (downloadable · v0.1)

This checklist is the textual summary of the assertion engine rules in
`demo/index.html` and stays consistent with the implementation. It does not
reproduce long-form site articles; the full methodology lives on the online
docs site (see README).

## 1. Turn "feels better" into a condition that can fail

An acceptance condition that can be called a pass for any output is not an
acceptance condition. Rewrite in this order:

1. Circle the hedging words in the prompt: *try to, appropriate, professional,
   complete, high quality, clear*.
2. Quantify what you can; write the rest as an observable outcome or a
   fallback action.
3. Pair every rewritten condition with a failing example: the rejected
   sentence, missing field, or off-limits action, and the clause it violates.
4. Impression-style judgments that cannot fail stay with open-ended creative
   work, not production acceptance gates.

## 2. Six assertion types (one-to-one with the engine)

| Type | Param format | Judgment | Status |
|---|---|---|---|
| `must` (contains) | comma-separated terms, or `/regex/flags` | FAIL if any term missing; PASS only when all appear | Machine-checkable |
| `must_not` (excludes) | comma-separated terms, or `/regex/flags` | FAIL if any banned term appears; PASS only when none appear | Machine-checkable |
| `format` | `json` / `list` / `headings` / `codeblock` | JSON parses; ≥2 list items; ≥2 Markdown headings; at least one fenced code block | Machine-checkable |
| `length` | `100-500`, `100+`, `-500` | Character count inside the range; outside is FAIL | Machine-checkable |
| `term` (canonical term) | `canonical=alias1,alias2` | FAIL if a non-canonical alias appears; PASS when the canonical term is used with no alias | Machine-checkable |
| `manual` | description for human review, optional `ev` evidence note | Runs as UNKNOWN, **never auto-PASSes**; confirm item by item against the output | Human |

Possible verdicts: `PASS` / `FAIL` / `UNKNOWN` (empty param, unparseable, or
manual). A summary never upgrades UNKNOWN or FAIL to an all-PASS result.

## 3. Evidence grades A / B / C

Grade each claim first, then choose the wording strength:

| Grade | Definition | Allowed wording | Not allowed |
|---|---|---|---|
| A | Primary doc/paper plus a reproduced run on this site, both with openable links | "tested", "reproduced", with reproduction numbers | Claiming a test without a reproduction record |
| B | Two or more independent sources agree; not reproduced here | "sources agree"; no performance numbers | "works in practice", improvement percentages |
| C | Single source or secondhand community report | "one practitioner reports", marked unverified | Citing as a conclusion or gate rule |

Citation discipline: record organisation/author, title, year, openable link;
separate primary from secondary; mirrors and reposts do not count as a second
independent source; for papers write your own summary with the link; a grade
moves with the evidence.

## 4. Task templates by six categories

The engine routes tasks to six categories by keyword; each template mixes
machine-checkable items with manual review items:

- **Writing**: length range, opening conclusion, tone/reader consistency,
  banned items, structure complete, readable by an outsider, facts traceable.
- **Code**: return shape/fields, edge-input fallback, 5/5 structure stability on
  the same input, agreed error signal, existing tests pass, external calls
  listed.
- **Data**: row count/definition consistent, totals recomputable, field
  definitions stated, missing-value rule labelled, chart elements complete,
  sample reviewed manually.
- **Support**: every request covered, restrained tone, a concrete next step;
  empathy and wording boundaries reviewed manually.
- **Research**: conclusions traceable, primary/secondary separated, evidence
  grade labelled; coverage and balance reviewed manually.
- **Generic**: extract explicit constraints; the rest falls to manual review.

## 5. Pre-release self-check

- [ ] Every assertion can fail; nothing passes no matter what the output is.
- [ ] Length, format, contains/excludes, and term consistency are covered by
      machine assertions where possible.
- [ ] Items that cannot be machine-judged are marked `manual` with the required
      evidence, not faked as auto-PASS.
- [ ] Public wording matches the evidence grade; drop any improvement number
      without an A-grade source.
- [ ] Sample configuration uses placeholders, with no real keys, internal
      addresses, or customer data.

> Summary-level checklist. Full explanations, failing examples, and source
> links: https://prompts.viviai.com/rules/failable-acceptance/ and
> https://prompts.viviai.com/rules/evidence-grading/
