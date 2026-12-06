# Licensed sources for Gink's own model

Depth in professional domains comes from data the open web doesn't have -- books and edited writing, code
with its full history, conversation and workflow records, image, audio and video archives -- but only data
you have the right to train on. This folder is how Gink keeps track of that.

- **REGISTRY.json** -- every source: what it is, where it comes from, its licence, and a written licence
  file in `licenses/`. Sources are off until you turn them on (`"enabled": true`).
- **licenses/** -- what each licence lets you do, in plain words, with the official text linked; and
  `OWNER-DATA-LICENSE.md`, a template for your own or bought data.
- **owner/** -- your own data (never committed: it's in `.gitignore`).

## The rights gate
`python tools/gink_model/build_sources.py --check` prints, for each source, whether it may be used and why:
- the licence must allow training: public domain, CC0, CC BY, CC BY-SA, MIT, Apache-2.0, BSD, ISC,
  Unlicense -- or a custom licence that says so;
- its licence file must exist;
- a custom licence (your own or bought data) must be signed (`signed_by`, `signed_on` in the registry);
- conversation and workflow records need `"consent": "opt-in"` in the registry and `"consent": true` on
  every record;
- never non-commercial (NC) or no-derivatives (ND) material (NC only with `--allow-noncommercial`, for
  research builds that are never shipped), never unlicensed material, never Claude's output.

## What comes out
`python tools/gink_model/build_sources.py` writes `tools/gink_model/out/sources/`:
- `documents.jsonl` -- text with its metadata (for continued pre-training);
- `rows.jsonl` -- chat rows for the mix (`build_mix.py --sources`): passages to continue, and a repository's
  commits (its message, parents and diff) to learn how real code is changed over time;
- `DATASHEET.md` -- what each source gave, its licence, and what was left out and why;
- `ATTRIBUTION.md` -- the credits the licences ask for (ships with the model).

Every record keeps its metadata -- source, title, authors, date, URL, licence, and its relations (a book's
subjects, a commit's parents, a file's path) -- in `meta`; `build_mix.py` writes it to `provenance.jsonl` so
any training row can be traced back to its source and licence.
