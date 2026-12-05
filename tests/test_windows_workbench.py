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
