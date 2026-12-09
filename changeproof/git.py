""""Git revision resolution, diff metadata, and safe source snapshots."""
from __future__ import annotations
import hashlib
import io
import shutil
import subprocess
import tarfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

class GitError(RuntimeError):
    """A Git operation failed or returned unsafe evidence."""

@dataclass(frozen=True)
class Snapshot:
    revision: str
    tree: str
    archive_sha256: str
    path: Path

def git(repo: Path, *args: str, timeout: int = 30) -> str:
    try:
        p = subprocess.run(["git", "-C", str(repo), *args], text=True, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GitError(f"Git command could not run: {exc}") from exc
    if p.returncode:
        raise GitError(p.stderr.strip() or f"git {' '.join(args)} failed ({p.returncode})")
    return p.stdout.strip()

def resolve(repo: Path, revision: str) -> str:
    if not revision or revision.startswith("-"):
        raise GitError("Revision must be a non-empty Git revision, not an option.")
    return git(repo, "rev-parse", "--verify", f"{revision}^{{commit}}")

def make_snapshot(repo: Path, revision: str, destination: Path) -> Snapshot:
    commit = resolve(repo, revision)
    tree = git(repo, "rev-parse", f"{commit}^{{tree}}")
    try:
        p = subprocess.run(["git", "-C", str(repo), "archive", "--format=tar", commit], capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GitError(f"Could not export revision {commit}: {exc}") from exc
    if p.returncode:
        raise GitError(p.stderr.decode("utf-8", "replace").strip())
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    try:
        with tarfile.open(fileobj=io.BytesIO(p.stdout), mode="r:") as archive:
            members = archive.getmembers()
            for item in members:
                relative = PurePosixPath(item.name)
                if relative.is_absolute() or ".." in relative.parts:
                    raise GitError(f"Unsafe archive path: {item.name}")
                target = (destination / Path(*relative.parts)).resolve()
                if target != root and root not in target.parents:
                    raise GitError(f"Archive path escapes snapshot: {item.name}")
                if item.issym() or item.islnk() or not (item.isdir() or item.isfile()):
                    raise GitError(f"Unsupported archive entry: {item.name}")
            # Manual extraction keeps this compatible with Python 3.10 and avoids
            # tarfile's version-dependent extraction filters.
            for item in members:
                target = destination / Path(*PurePosixPath(item.name).parts)
                if item.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    source = archive.extractfile(item)
                    if source is None:
                        raise GitError(f"Could not read archive member: {item.name}")
                    with source, target.open("wb") as output:
                        shutil.copyfileobj(source, output)
                    target.chmod(item.mode & 0o777)
    except (tarfile.TarError, OSError) as exc:
        raise GitError(f"Invalid Git archive: {exc}") from exc
    return Snapshot(commit, tree, hashlib.sha256(p.stdout).hexdigest(), destination)

def summarize_diff(repo: Path, base: str, head: str) -> dict:
    left, right = resolve(repo, base), resolve(repo, head)
    raw = git(repo, "diff", "--numstat", left, right)
    files, additions, deletions = [], 0, 0
    for line in raw.splitlines():
        added, removed, name = line.split("\\t", 2)
        a, d = (None if added == "-" else int(added)), (None if removed == "-" else int(removed))
        additions += a or 0
        deletions += d or 0
        files.append({"path": name, "additions": a, "deletions": d, "binary": a is None or d is None})
    patch = git(repo, "diff", "--binary", left, right, timeout=60)
    return {"base": left, "head": right, "files_changed": len(files), "additions": additions,
            "deletions": deletions, "files": files, "patch_sha256": hashlib.sha256(patch.encode()).hexdigest()}
