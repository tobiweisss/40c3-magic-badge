import json
import sys

from badge_magic import cli

SHOW = {"speed": 5, "timeline": {"clips": [{"type": "text", "text": "HELLO", "hold": 7}]}}


def test_reads_every_export_of_the_web_app(tmp_path, monkeypatch, capsys):
    for data in ({"version": 4, "ledColor": "#ff3b30", "show": SHOW}, SHOW, SHOW["timeline"]):
        file = tmp_path / "show.json"
        file.write_text(json.dumps(data))
        monkeypatch.setattr(sys, "argv", ["badge", "--pattern", "timeline", "--timeline", str(file), "--dry-run"])
        cli.main()
        assert "7 frames, 1 badge message" in capsys.readouterr().out
