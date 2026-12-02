"""Repository identity and integrity verification."""

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


class RepositoryVerificationError(Exception):
    """Raised when repository verification fails."""


@dataclass(frozen=True)
class RepositoryVerification:
    """Successful repository verification details."""

    root: Path
    head_commit: str
    base_commit: str
    origin_url: str
    working_tree_clean: bool


def _run_git(path: Path, *args: str) -> str:
    """Run a Git command safely and return its standard output."""
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=path,
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except FileNotFoundError as exc:
        raise RepositoryVerificationError(
            "Git was not found. Install Git and ensure it is on PATH."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise RepositoryVerificationError(
            f"Git command timed out: {' '.join(args)}"
        ) from exc

    if result.returncode != 0:
        message = result.stderr.strip() or "Unknown Git error."
        raise RepositoryVerificationError(message)

    return result.stdout.strip()


def _normalise_remote(remote: str) -> str:
    """Normalise common HTTPS, SSH and SCP-style Git remote URLs."""
    remote = remote.strip()

    if remote.startswith("git@"):
        remote = remote.replace("git@", "", 1).replace(":", "/", 1)

    parsed = urlsplit(remote if "://" in remote else f"https://{remote}")

    host = (parsed.hostname or "").lower()
    repository_path = parsed.path.strip("/")

    if repository_path.endswith(".git"):
        repository_path = repository_path[:-4]

    return f"{host}/{repository_path}".lower()


def verify_repository(
    repository_path: str | Path,
    base_commit: str,
    expected_remote: str = "https://github.com/pallets/click.git",
) -> RepositoryVerification:
    """Verify repository identity, commit and working-tree cleanliness."""

    path = Path(repository_path).expanduser()

    if not path.exists() or not path.is_dir():
        raise RepositoryVerificationError(
            f"Repository directory does not exist: {path}"
        )

    path = path.resolve()

    if not re.fullmatch(r"[0-9a-fA-F]{40}", base_commit):
        raise RepositoryVerificationError(
            "base_commit must be a complete 40-character Git SHA."
        )

    root = Path(_run_git(path, "rev-parse", "--show-toplevel")).resolve()

    head_commit = _run_git(path, "rev-parse", "HEAD")

    resolved_base = _run_git(
        path,
        "rev-parse",
        "--verify",
        f"{base_commit}^{{commit}}",
    )

    origin_url = _run_git(path, "remote", "get-url", "origin")

    if _normalise_remote(origin_url) != _normalise_remote(expected_remote):
        raise RepositoryVerificationError(
            "Unexpected repository remote. "
            f"Expected: {expected_remote}. Found: {origin_url}."
        )

    if head_commit.lower() != resolved_base.lower():
        raise RepositoryVerificationError(
            "HEAD does not match the configured base commit. "
            f"Expected: {resolved_base}. Found: {head_commit}."
        )

    status = _run_git(
        path,
        "status",
        "--porcelain",
        "--untracked-files=all",
    )

    if status:
        raise RepositoryVerificationError(
            "Repository working tree is not clean. "
            "Commit, stash or remove changes before verification."
        )

    return RepositoryVerification(
        root=root,
        head_commit=head_commit,
        base_commit=resolved_base,
        origin_url=origin_url,
        working_tree_clean=True,
    )