import os
import time

import pytest

from freehand.terminals import Terminal

pytestmark = pytest.mark.skipif(os.name != "nt", reason="ConPTY is Windows-only")


def wait_until(cond, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.02)
    raise AssertionError("timed out waiting for ConPTY output")


def test_conpty_terminal_runs_and_resizes(tmp_path):
    assert Terminal.available() is True
    term = Terminal(tmp_path, "owner")
    try:
        assert term.alive() is True
        term.write("echo conpty-ok\r\n")
        wait_until(lambda: "conpty-ok" in term.read()["output"])
        term.resize(40, 120)
        assert "conpty-ok" in term.read()["output"]
    finally:
        term.close()
