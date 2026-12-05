from fakes import FakeResponses, call, say
from freehand import cli


def test_native_headless_run_executes_a_bash_command(tmp_path, isolated_home, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FREEHAND_TEST_KEY", "test")
    srv = FakeResponses([[call("bash", 1, command="echo hello > hello.txt")], [say("done")]])
    try:
        rc = cli.main([
            "-p", "Create hello.txt containing hello.",
            "--provider", "openai-responses", "--model", "fake",
            "--api-base", srv.url, "--api-key-env", "FREEHAND_TEST_KEY",
        ])
    finally:
        srv.close()
    assert rc == 0
    assert (tmp_path / "hello.txt").read_text().strip() == "hello"
