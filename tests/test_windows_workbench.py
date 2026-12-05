import os
import time

import pytest

from freehand import session, workbench
from test_server import Client


@pytest.fixture()
def client(tmp_path):
    c = Client(tmp_path / "project")
    session.set_trust(c.hub.cwd, True)
    yield c
    c.close()


def test_terminal_start_is_a_clear_409_on_windows(client, monkeypatch):
    class Refuse:
        def __init__(self, *args, **kwargs):
            raise ValueError("Integrated terminals currently require macOS or Linux.")

    monkeypatch.setattr(workbench, "Terminal", Refuse)
    status, data = client.request("/api/sessions", {})
    assert status == 200, data
    sid = data["id"]
    status, data = client.request("/api/workbench/terminal", {"session": sid, "action": "start"})
    assert status == 409, data
    assert "macOS or Linux" in data["error"]


def test_terminal_start_works_on_windows(client):
    from freehand.terminals import Terminal
    if os.name != "nt" or not Terminal.available():
        pytest.skip("ConPTY is unavailable")

    status, data = client.request("/api/sessions", {})
    assert status == 200, data
    sid = data["id"]
    status, term = client.request("/api/workbench/terminal", {"session": sid, "action": "start"})
    assert status == 200, term
    tid = term["id"]
    try:
        status, _ = client.request("/api/workbench/terminal",
                                   {"session": sid, "action": "input", "id": tid, "text": "echo conpty-workbench\r\n"})
        assert status == 200
        deadline = time.time() + 10
        output = ""
        while time.time() < deadline:
            status, data = client.request(f"/api/workbench/terminals?session={sid}&id={tid}")
            output = data["items"][0]["output"]
            if "conpty-workbench" in output:
                break
            time.sleep(0.05)
        assert "conpty-workbench" in output
    finally:
        client.request("/api/workbench/terminal", {"session": sid, "action": "close", "id": tid})
