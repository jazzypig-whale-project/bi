# English-only repository Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove all Cyrillic from the repository and add `make check-english` to detect new Cyrillic.

**Architecture:** A bash script searches tracked and new non-ignored files with `git grep`; a make target calls it. The check comes first and stays red until the last translation task turns it green.

**Tech Stack:** bash, `git grep` (PCRE), GNU make, pytest.

**Spec:** `plans/active/2026-12-30-english-only-design.md`

## Global Constraints

- No exception list: the check covers every tracked or new non-ignored file.
- Translate meaning only. Commands, identifiers, paths, links, numbers, dates, checkbox states and warning markers stay unchanged. A line without Cyrillic changes only when its paragraph is re-wrapped.
- No Cyrillic in new text, including this plan and test sources: use `\uXXXX` escapes.
- Do not commit, push, deploy, or run `./mbc apply` without the owner's explicit permission. Tasks therefore end with a check, not a commit.
- Use long CLI flags in new code. Prefix every shell command with `unset HTTP_PROXY HTTPS_PROXY NO_PROXY;`.
- Never print `.env` or rendered compose output. Save it to the session scratchpad (`$SCRATCH` below).

## Review Focus

Each line is pinned by a test in Task 1.

1. The shell runs with `LC_ALL=C`: the check must still find Cyrillic, not pass silently.
2. `git grep` itself fails (for example, outside a git repository): the check must fail.
3. Cyrillic is in a new file that is not added yet: the check must fail.
4. Cyrillic is only in a file name: the check must fail.
5. Cyrillic is in an ignored file such as `.env` or `tmp/`: the check must pass.

---

### Task 1: The check

**Files:**
- Create: `scripts/check-english.sh` (executable)
- Create: `tests/test_check_english.py`
- Modify: `Makefile`

**Interfaces:**
- Produces: `make check-english`. Exit 0 when clean. Exit non-zero otherwise, printing `path:line:text` for content matches and the path for file name matches.

- [ ] **Step 1: Save the baseline** for Task 4, before any other change:

```bash
for env in local prod; do
  MB_DB_PASS=x BI_BACKUP_ENCRYPT_PASSWORD=x SPACESHIP_API_KEY=x SPACESHIP_API_SECRET=x \
    make --silent config ENV="$env" BUILD_DATE=x VCS_REF=x VERSION=x > "$SCRATCH/config-$env.before"
done
```

Expected: two non-empty files, exit 0.

- [ ] **Step 2: Write the failing tests.** Helper `run(repo, **env)` runs `repo/scripts/check-english.sh`. Fixture `repo` is a `tmp_path` with `git init` and a copy of the script, added to the index. `WORD = "\u0442\u0435\u0441\u0442"`.

| Test | Setup | Assertion |
| --- | --- | --- |
| `test_clean_repo_passes` | English file, added | exit 0 |
| `test_tracked_cyrillic_fails` | `a.txt` = `"ok\n" + WORD`, added | exit != 0, `a.txt:2` in output |
| `test_c_locale_still_detects` | same, `LC_ALL=C` | exit != 0, `a.txt:2` in output |
| `test_untracked_cyrillic_fails` | same, not added | exit != 0, `a.txt:2` in output |
| `test_ignored_file_passes` | `a.txt` listed in `.gitignore` | exit 0 |
| `test_cyrillic_file_name_fails` | file `WORD + ".txt"`, English text | exit != 0, file name in output |
| `test_git_error_fails` | `.git` removed | exit != 0 |

- [ ] **Step 3: Run** `.venv/bin/pytest tests/test_check_english.py`. Expected: FAIL, script not found.

- [ ] **Step 4: Implement the script.** Follow the other scripts: `set -euo pipefail`, `cd "$(dirname "$0")/.."`. Export `LC_ALL=C.UTF-8`. Search contents with `git grep --untracked --line-number --perl-regexp '\p{Cyrillic}'`, and names from `git -c core.quotepath=false ls-files --cached --others --exclude-standard`. For both searches only exit status 1 means "nothing found"; 0 is a finding, and anything above 1 is an error that fails the check. Report both searches before exiting. Use guard clauses, no `else`.

- [ ] **Step 5: Add the make target** in its own section after "Metabase as code":

```make
.PHONY: check-english
check-english: ## Fail if any tracked or new file contains Cyrillic
	@scripts/check-english.sh
```

- [ ] **Step 6: Verify.** The new tests pass. `make check-english` fails and lists 41 distinct files.

### Task 2: Code, fixtures and the card

**Files:**
- Modify: `mbcode/model.py:8-14`, `tests/test_model.py:14-15`, `cards/pca-sales-distribution-by-partner.yaml:4`
- Modify: `tests/fixtures/card-{40,41,42,43,51,53,62,63,64,65}.json`, `tests/fixtures/dashboard-5.json`

- [ ] **Step 1: Escape the `RU_LAT` keys** as `\uXXXX`, same order and values. Add one comment: the keys are Russian letters, escaped to keep the source free of Cyrillic. Verify that the table equals the one in `git show HEAD:mbcode/model.py` (load both, compare the dicts).

- [ ] **Step 2: Escape the two input titles** in `tests/test_model.py`. Expected slugs do not change.

- [ ] **Step 3: Replace the fixture titles** as plain text, without reformatting the JSON. Titles are identified by `slugify(old title)`:

| Old title slug | New title |
| --- | --- |
| `summa-nominalov-sertifikatov-po-dnyam` | Certificate face value by day |
| `kolichestvo-otpravlennykh-sertifikatov` | Certificates sent by hour |
| `oborot-sertifikatov-po-nominalam` | Certificate turnover by denomination |
| `kolichestvo-prodannykh-sertifikatov-po-nominalam` | Certificates sold by denomination |
| `raspredelenie-prodazh-po-partneram` | Sales distribution by partner |
| `sredniy-chek-po-dnyam` | Average check by day |
| `dostupnye-sertifikaty-v-pule` | Certificates in pool by denomination |
| `ochered-generatsii-sertifikatov` | Production queue by denomination |
| `summa-pula-sertifikatov` | Pool total value |
| `vse-sertifikaty` | All certificates |

- [ ] **Step 4: Delete the sentence** `Translated from "…".` from the card description. Nothing else in the card changes.

- [ ] **Step 5: Verify.** `make mbc-test` and `make mbc-validate` pass. `git diff --stat` shows one changed line per title in the fixtures.

### Task 3: Prose

**Files, in three batches:**
- Stack: `.env.example`, `.gitignore`, `Makefile`, `docker-compose.makefile{,.local,.prod}.yaml`, `nginx/{Dockerfile,bi.conf.template,creds.htpasswd.example,redirector.conf,spaceship.ini.example}`, `scripts/{db-backup,db-restore,htpasswd-add,preflight,render-tls-config}.sh`, `scripts/db/{db-decrypt-and-restore,db-dump-and-encrypt}.sh`
- Docs: `README.md`, `docs/connect-datasource.md`, `plans/plan.md`
- History: `plans/audits/AUDIT-bi-redesign-2026-07-28.md`, the three files in `plans/research/`, the two files in `plans/archive/`

- [ ] **Step 1: Translate the stack batch.** Only comments and human-readable messages change. In `${VAR:?message}` only the message changes; it must not contain `}`, a quote or a backtick. Verify: `bash -n` passes for each changed script, and every changed line is a comment or a message.

- [ ] **Step 2: Translate the docs batch.** `docs/connect-datasource.md` names Metabase UI labels: use the label as the English UI shows it. In `plans/plan.md` also add one entry for this work, linking the design.

- [ ] **Step 3: Translate the history batch.** Translate the records as written; do not update facts that are out of date. In the archived design's section 4.4 table, the "Existing card" column gets the slugs from Task 2. In the archived plan, line 2113, delete the `Translated from "…".` sentence as in the card.

- [ ] **Step 4: Verify the Markdown.** With a throwaway script in `$SCRATCH`, compare each file with its `HEAD` version: the same number of headings, table rows, `- [x]` and `- [ ]` items, and the same multiset of link targets, URLs and inline code spans. Every difference must be explained by a translated span, the archive table, the deleted sentence or the new `plan.md` entry.

### Task 4: Rule and final verification

**Files:**
- Modify: `CLAUDE.md` (sections "Commands" and "Conventions / gotchas")

- [ ] **Step 1: Add to "Commands":** `` - `make check-english` — fail if any tracked or new file contains Cyrillic. ``

- [ ] **Step 2: Add to "Conventions / gotchas":** `` - **English only** — all repo text, including commit messages. Run `make check-english` before every commit; if Cyrillic input is needed in code or tests, use `\uXXXX` escapes. ``

- [ ] **Step 3: Run the full verification.**
  - `make check-english`: exit 0.
  - `make mbc-test` (includes the docker-backed SQL tests) and `make mbc-validate`: pass.
  - Repeat the Task 1 Step 1 command with the suffix `.after`; `diff` against `.before` is empty for both modes.
  - `git status --short`: only files named in this plan, plus the design and the plan.

- [ ] **Step 4: Report** the results and ask the owner for permission to commit. State that live Metabase shows drift on `pca-sales-distribution-by-partner` until `./mbc apply`.
