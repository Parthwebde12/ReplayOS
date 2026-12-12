"""Git file-change tracking with secret-file deny-list."""

from __future__ import annotations

import fnmatch
import subprocess
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DENY_PATTERNS: tuple[str, ...] = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "id_*",
    "*credentials*",
)


@dataclass(frozen=True)
class FileChange:
    """Recorded file change at a tool-call boundary."""

    path: str
    status: str
    diff: str | None = None
    withheld: bool = False


def is_denied_file(path: str, deny_patterns: tuple[str, ...] = DEFAULT_DENY_PATTERNS) -> bool:
    """Return True if path matches the sensitive-file deny-list."""
    name = Path(path).name.lower()
    return any(fnmatch.fnmatch(name, pattern.lower()) for pattern in deny_patterns)


def capture_git_diff(
    repo_dir: Path | str = ".",
    *,
    deny_patterns: tuple[str, ...] = DEFAULT_DENY_PATTERNS,
) -> list[FileChange]:
    """Capture working-tree git changes, withholding deny-listed file contents."""
    root = Path(repo_dir)
    status_proc = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if status_proc.returncode != 0:
        return []

    changes: list[FileChange] = []
    for line in status_proc.stdout.splitlines():
        if len(line) < 4:
            continue
        code = line[:2].strip() or "M"
        rel_path = line[3:].strip().strip('"')
        if is_denied_file(rel_path, deny_patterns):
            changes.append(
                FileChange(path=rel_path, status=code, diff="[CONTENT WITHHELD]", withheld=True)
            )
            continue
        diff_proc = subprocess.run(
            ["git", "diff", "--no-color", "--", rel_path],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        changes.append(
            FileChange(path=rel_path, status=code, diff=diff_proc.stdout or None, withheld=False)
        )
    return changes
