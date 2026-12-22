# Environment Report

Recorded during the first stage of the FarsGuard build (offline inspection, no
packages or datasets were downloaded).

## 1. Operating system

| Item | Value |
| --- | --- |
| Platform | Linux x86_64 |
| Kernel | 5.10.134-013.15.kangaroo.al8.x86_64 |
| Distribution | Debian GNU/Linux 13 (trixie) |
| Hostname | c-6b2a650d-1463cd94-eabf3cfe8579 |

## 2. Python

| Item | Value |
| --- | --- |
| Default interpreter | `/home/z/.venv/bin/python3` (active virtual environment) |
| Version | 3.12.16 |
| Other interpreters found | `/usr/bin/python3` → `/usr/bin/python3.13` (system) |

The implementation therefore targets Python >= 3.9 syntax while being developed
and tested on CPython 3.12.

## 3. Installed packages (relevant subset)

Checked explicitly with `importlib.util.find_spec`:

| Package | Status | Notes |
| --- | --- | --- |
| pytest | installed | 9.0.2 — used as the test runner |
| numpy | installed | present, **not required** by FarsGuard |
| pandas | installed | present, **not required** by FarsGuard |
| scikit-learn | installed | 1.5.2, present, **not required** by FarsGuard |
| PySide6 | missing | GUI framework; irrelevant to this library |
| hazm | missing | Persian NLP toolkit; FarsGuard implements its own normalization |
| parsivar / parsi_io | missing | Persian NLP toolkits; not used |
| python-telegram-bot / aiogram | missing | integrations are implemented dependency-free |
| nltk | installed | present, not used |
| setuptools | installed | used as the build backend for packaging |

Full `pip list` contains roughly 400 scientific/utility packages, none of which
are declared as FarsGuard runtime dependencies. FarsGuard core uses **only the
Python standard library**; `pytest` is used solely as a development/test
dependency.

## 4. Disk space

| Filesystem | Size | Used | Available | Use% |
| --- | --- | --- | --- | --- |
| c-...-rootfs (on `/`) | 9.9G | 1.4G | 8.0G | 15% |

## 5. Working directory

| Item | Value |
| --- | --- |
| CWD | `/home/z/my-project` |
| Git repository | yes, branch `main`, clean status at session start |
| Existing contents | `.env`, `.gitignore`, `download/`, `skills/`, `upload/` (empty) |
| Project target | `/home/z/my-project/FarsGuard/` (did **not** exist before this build; created by this project) |

No pre-existing user files were modified or deleted. Everything FarsGuard needs
was created inside `/home/z/my-project/FarsGuard/`.

## 6. Local dataset availability

The following locations were searched with `find` for Persian moderation/NLP
resources: `/home/z`, `/tmp`, `/opt`, `/data`, `/usr/share` (up to depth 5–6,
excluding `site-packages` and `node_modules`).

Searched patterns included: `parsoff*` (ParsOffensive), `hurtlex*`, `phate*`,
`naseza*`, `nazari*`, `*offensive*`, `*hate*speech*`, `*toxic*`, `*abusive*`,
`*persian*`, `*farsi*`, `*stopword*`, `*slang*`.

**Result: no local copies of ParsOffensive, Naseza, the Persian Offensive
Language Dataset, Phate, HurtLex, or any Persian normalization/slang resource
were found.** There is no internet access available for this task, so no
datasets were downloaded.

Consequences recorded in `docs/dataset_policy.md`:

- No external dataset is bundled with the library and no dataset statistics are
  claimed.
- Detection is driven by a **built-in curated lexicon** (`~60 base terms with
  automatic spelling variants`) written for this project, whose provenance is
  "authored for FarsGuard" — not scraped from any external source.
- Quantitative accuracy evaluation (precision/recall/F1) is performed on a
  small **synthetic, self-authored** evaluation set (`benchmarks/eval_synthetic.jsonl`)
  that is clearly labelled as synthetic. These numbers are indicative only and
  are **not** claims about real-world corpora performance.
- The evaluation tooling (`benchmarks/evaluate_accuracy.py`) can compute
  precision/recall/F1/FP-rate/FN-rate per sensitivity profile on any external
  labeled dataset supplied later in JSONL format (`text` + `label` fields), so
  the missing dataset only blocks *reporting*, not *capability*.

## 7. Decisions taken from this inspection

1. Pure standard-library implementation (offline-first, zero runtime dependencies).
2. Test runner: pytest 9.0.2 (available; no need for the unittest fallback).
3. Integrations for Bale/Telegram implemented as dependency-free helpers that
   operate on plain dicts/results, because no bot SDK is installed and the core
   must not require one.
4. Packaging via `setuptools` (installed) with `pyproject.toml`.
