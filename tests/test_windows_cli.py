from freehand import cli
from freehand.runtime import platform_compat


def test_doctor_reports_the_resolved_bash(monkeypatch, capsys, isolated_home):
    monkeypatch.setattr(platform_compat, "find_bash", lambda: r"C:\Program Files\Git\bin\bash.exe")
    assert cli.main(["doctor"]) in (0, 1)
    out = capsys.readouterr().out
    assert "bash.exe" in out
    assert "chmod 600" not in out
