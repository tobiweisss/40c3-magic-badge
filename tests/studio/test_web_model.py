"""Runs the tests of the web app's show model (tests/studio/web) with node, against the real catalogue."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from badge_magic.studio import catalogue

TESTS = Path(__file__).parent / "web"


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_web_model(tmp_path):
    info = tmp_path / "info.json"
    info.write_text(json.dumps(catalogue.info()))
    run = subprocess.run(
        ["node", "--test", *sorted(str(p) for p in TESTS.glob("*.test.mjs"))],
        env={"BADGE_INFO": str(info), "PATH": os.environ["PATH"]},
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert run.returncode == 0, run.stdout + run.stderr
