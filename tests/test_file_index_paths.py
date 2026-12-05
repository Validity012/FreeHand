"""Git's path quoting must not become part of a file-completion suggestion."""
from __future__ import annotations

import os
import subprocess

import pytest

from freehand.inputs import FileIndex


@pytest.mark.parametrize("name", ['quoted"name.py', "back\\slash.py", "tab\tname.py", "line\nname.py", "中文.py"])
@pytest.mark.parametrize("tracked", [False, True])
def test_git_file_completion_preserves_the_actual_filename(tmp_path, name, tracked):
    if os.name == "nt" and any(ch in name for ch in '\\"\t\n'):
        pytest.skip("not a legal Windows filename")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / name).write_text("content")
    if tracked:
        subprocess.run(["git", "add", "--", name], cwd=tmp_path, check=True)
    index = FileIndex(tmp_path)
    assert index.list() == [name]
    assert index.matches(".py") == [name]
