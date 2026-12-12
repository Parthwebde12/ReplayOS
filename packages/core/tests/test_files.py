import subprocess
from pathlib import Path

from core import capture_git_diff


def test_capture_git_diff_withholds_denied_files(tmp_path: Path) -> None:
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    app_file = tmp_path / "app.py"
    app_file.write_text("print('v1')\n", encoding="utf-8")
    subprocess.run(["git", "add", "app.py"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, check=True, capture_output=True)

    app_file.write_text("print('v2')\n", encoding="utf-8")
    (tmp_path / ".env").write_text("SECRET=123\n", encoding="utf-8")

    changes = {c.path: c for c in capture_git_diff(tmp_path)}
    assert changes["app.py"].withheld is False
    assert "print('v2')" in (changes["app.py"].diff or "")
    assert changes[".env"].withheld is True
    assert changes[".env"].diff == "[CONTENT WITHHELD]"
