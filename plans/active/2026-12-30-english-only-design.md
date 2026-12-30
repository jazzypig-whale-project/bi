# English-only repository: design

Status: approved by the owner on 2026-12-30.

## Intent

All repository text is in English, and a check catches Cyrillic that slips in later. The owner does
not add Cyrillic on purpose, so the check targets accidental additions, mostly from AI sessions.

## Goals

- No Cyrillic characters in any tracked file (today: 753 lines in 41 files).
- `make check-english` fails and lists `file:line` for every Cyrillic character found.
- No exception list.

## Non-goals

- Rewriting git history, including old commit subjects in Russian.
- Checking commit messages.
- Changing the behavior of the stack, the scripts or `mbc`.

## Approaches

- **Make target only (picked by the owner).** Smallest option, nothing to install. It only catches
  Cyrillic when someone runs it.
- **Pre-commit hook plus make targets.** Blocks automatically, but needs an install per clone. The
  owner rejected local hooks as unnecessary.
- **GitHub Actions.** Covers every clone, but reports only after a direct push to `main`. It would be
  this repository's first workflow. It can call the same make target later.

## Design

1. **Prose:** translate comments, docs, plans and script messages. Keep the meaning, warnings,
   commands, identifiers, links and numbers unchanged.
2. **`mbcode/model.py`:** the transliteration table keeps its behavior; its keys become `\uXXXX`
   escapes. The Russian inputs in `tests/test_model.py` become escapes too.
3. **`tests/fixtures/*.json`:** replace Russian card titles with their English names.
4. **`cards/pca-sales-distribution-by-partner.yaml`:** drop the quoted Russian title from the
   description. Live Metabase differs until `./mbc apply`, which needs separate permission.
5. **`plans/archive/`:** the old-to-new title table identifies each old title by its transliteration.
6. **`scripts/check-english.sh`, called by `make check-english`:** search tracked and new
   non-ignored files with `git grep`. Force a UTF-8 locale. Treat a `git grep` error as a failure,
   not as "nothing found".
7. **`CLAUDE.md`:** add the English-only rule and "run `make check-english` before every commit".

## Verification

- `make check-english` fails before the translation and passes after it.
- It fails on a temporary file containing Cyrillic.
- `make mbc-test` and `make mbc-validate` pass.
- `make config` renders the same configuration before and after, for local and prod, apart from
  translated error messages.
- `bash -n` passes for every changed script.
