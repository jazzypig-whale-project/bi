"""scripts/check-english.sh: fail on Cyrillic in tracked or new files."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check-english.sh"
WORD = "\u0442\u0435\u0441\u0442"


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def write(repo, name, text, add=True):
    (repo / name).write_text(text, encoding="utf-8")
    if add:
        git(repo, "add", name)


def run(repo, **env):
    return subprocess.run(
        [str(repo / "scripts" / "check-english.sh")],
        capture_output=True,
        encoding="utf-8",
        env={**os.environ, **env},
    )


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "--quiet")
    (tmp_path / "scripts").mkdir()
    shutil.copy2(SCRIPT, tmp_path / "scripts" / "check-english.sh")
    git(tmp_path, "add", "scripts")
    return tmp_path


def test_clean_repo_passes(repo):
    write(repo, "a.txt", "ok\n")
    assert run(repo).returncode == 0


def test_tracked_cyrillic_fails(repo):
    write(repo, "a.txt", "ok\n" + WORD)
    result = run(repo)
    assert result.returncode != 0
    assert "a.txt:2" in result.stdout


def test_c_locale_still_detects(repo):
    write(repo, "a.txt", "ok\n" + WORD)
    result = run(repo, LC_ALL="C")
    assert result.returncode != 0
    assert "a.txt:2" in result.stdout


def test_untracked_cyrillic_fails(repo):
    write(repo, "a.txt", "ok\n" + WORD, add=False)
    result = run(repo)
    assert result.returncode != 0
    assert "a.txt:2" in result.stdout


def test_ignored_file_passes(repo):
    write(repo, ".gitignore", "a.txt\n")
    write(repo, "a.txt", "ok\n" + WORD, add=False)
    assert run(repo).returncode == 0


def test_cyrillic_file_name_fails(repo):
    write(repo, WORD + ".txt", "ok\n")
    result = run(repo)
    assert result.returncode != 0
    assert WORD + ".txt" in result.stdout


def test_git_error_fails(repo):
    shutil.rmtree(repo / ".git")
    assert run(repo).returncode != 0
