import subprocess
from pathlib import Path

import pytest

from changeproof.git import GitError, make_snapshot, summarize_diff

def git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], text=True, capture_output=True, check=True)
    return result.stdout.strip()

def repository(tmp_path: Path) -> tuple[Path, str, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "ChangeProof Tests")
    git(repo, "config", "user.email", "tests@example.invalid")
    (repo / "sample.txt").write_text("baseline\n", encoding="utf-8")
    git(repo, "add", "sample.txt")
    git(repo, "commit", "-qm", "baseline")
    base = git(repo, "rev-parse", "HEAD")
    (repo / "sample.txt").write_text("candidate\nextra\n", encoding="utf-8")
    git(repo, "commit", "-qam", "candidate")
    head = git(repo, "rev-parse", "HEAD")
    return repo, base, head

def test_snapshot_exports_exact_revision(tmp_path: Path) -> None:
    repo, base, _ = repository(tmp_path)
    snapshot = make_snapshot(repo, base, tmp_path / "snapshot")
    assert (snapshot.path / "sample.txt").read_text(encoding="utf-8") == "baseline\n"
    assert len(snapshot.archive_sha256) == 64
    assert len(snapshot.tree) == 40

def test_diff_summary_counts_changed_lines(tmp_path: Path) -> None:
    repo, base, head = repository(tmp_path)
    result = summarize_diff(repo, base, head)
    assert result["files_changed"] == 1
    assert result["additions"] == 2
    assert result["deletions"] == 1
    assert result["files"][0]["path"] == "sample.txt"
    assert len(result["patch_sha256"]) == 64

def test_snapshot_rejects_symlinks(tmp_path: Path) -> None:
    repo = tmp_path / "links"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "ChangeProof Tests")
    git(repo, "config", "user.email", "tests@example.invalid")
    (repo / "target.txt").write_text("target", encoding="utf-8")
    try:
        (repo / "link.txt").symlink_to("target.txt")
    except OSError:
        pytest.skip("Symlink creation is unavailable on this platform")
    git(repo, "add", "target.txt", "link.txt")
    git(repo, "commit", "-qm", "symlink")
    with pytest.raises(GitError, match="Links are not supported"):
        make_snapshot(repo, "HEAD", tmp_path / "snapshot")
