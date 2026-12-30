#!/usr/bin/env bash
# Fail if a tracked or new non-ignored file has Cyrillic in its content or name.
# git grep exit status: 0 = found, 1 = nothing found, above 1 = error (fails the check).
set -euo pipefail
cd "$(dirname "$0")/.."
export LC_ALL=C.UTF-8

contents=0
git grep --untracked --line-number --perl-regexp '\p{Cyrillic}' || contents=$?

# Listed first, on its own line: in a pipeline grep's status 1 would hide a git error.
files=$(git -c core.quotepath=false ls-files --cached --others --exclude-standard)
names=0
grep --perl-regexp '\p{Cyrillic}' <<<"$files" || names=$?

[ "$contents" -eq 1 ] && [ "$names" -eq 1 ] && exit 0
echo "check-english: failed (Cyrillic listed above, or the search itself failed)" >&2
exit 1
