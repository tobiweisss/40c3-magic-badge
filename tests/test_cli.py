import json

import pytest
from badge_magic import cli, uploader

SHOW = {"speed": 5, "timeline": {"blocks": [{"type": "text", "text": "HELLO", "hold": 7}]}}


@pytest.fixture
def no_badge(monkeypatch):
    monkeypatch.setattr(uploader.usb, "find", lambda: None)


@pytest.mark.parametrize("data", [{"version": 1, "ledColor": "#ff3b30", "show": SHOW}, {"show": SHOW}])
def test_shows_a_show_file_as_the_web_app_exports_it(data, tmp_path, capsys):
    file = tmp_path / "show.json"
    file.write_text(json.dumps(data))
    cli.main(["show", str(file), "--dry-run"])
    assert "7 frames" in (out := capsys.readouterr().out) and "1 badge message," in out


@pytest.mark.parametrize("data", [SHOW, SHOW["timeline"], {"version": 2, "show": SHOW}])
def test_other_files_are_explained(data, tmp_path):
    file = tmp_path / "show.json"
    file.write_text(json.dumps(data))
    with pytest.raises(SystemExit, match="Cannot read"):
        cli.main(["show", str(file), "--dry-run"])


@pytest.mark.parametrize(
    "args, expected",
    [
        (["text", "HELLO"], "12 frames"),
        (["text", "HELLO", "-m", "run", "--from", "left", "-H", "6", "-O", "ants", "-B", "chase"], "30 frames"),
        (["text", "HELLO", "--collapse", "snow", "--rise", "sand_slow"], "56 frames"),  # 12 + 14 + 16 + 14, no pauses needed
        (["text", "HELLO", "-a", "WORLD", "-B", "dashes", "--border-speed", "0.5", "--border-direction", "counterclockwise"], "12 frames"),
        (["text", "HELLO", "-B", "blink", "--border-sides", "top,bottom"], "12 frames"),
        (["text", "TWO", "-l", "LINES", "-m", "typewriter", "-H", "2", "-I", "blink", "--invert-blink", "4"], "10 frames"),
        (["text", "HELLO", "-m", "wave", "-H", "0", "--wave-height", "2", "--wave-length", "20", "--wave-every", "8"], "24 frames"),
        (["text", "HELLO", "-m", "glitch", "-H", "30", "--glitch-every", "8", "--glitch-strength", "strong"], "30 frames"),
        (["life", "gun"], "30 frames"),
        (["life", "crossing", "-I", "wipe"], "40 frames"),
        (["life", "--seed", "1", "-F", "20", "-e", "2", "-r"], "39 frames"),
        (["life", "random", "-F", "10"], "10 frames"),
    ],
)
def test_commands(args, expected, capsys):
    cli.main([*args, "--dry-run"])
    assert expected in capsys.readouterr().out


def test_uploads_over_usb_if_possible(monkeypatch, capsys):
    sent = []
    monkeypatch.setattr(uploader.usb, "find", lambda: "device")
    monkeypatch.setattr(uploader.usb, "upload", lambda payload, device, progress, stop: sent.append((payload, device)))
    cli.main(["text", "HI", "-b", "25"])
    assert sent[0][1] == "device" and sent[0][0][5] == 0x30 and "over USB" in capsys.readouterr().out


def test_falls_back_to_bluetooth(no_badge, monkeypatch):
    async def nothing(timeout, address):
        assert address == "AA:BB:CC:DD:EE:FF"

    monkeypatch.setattr(uploader.ble, "find_badge", nothing)
    with pytest.raises(SystemExit, match="Upload failed: The badge did not show up"):
        cli.main(["text", "HI", "--address", "AA:BB:CC:DD:EE:FF"])
    with pytest.raises(SystemExit, match="on USB"):
        cli.main(["text", "HI", "-c", "usb"])


def test_mistakes_are_explained(tmp_path):
    with pytest.raises(SystemExit, match="badge life gun"):
        cli.main(["--pattern", "gun"])
    with pytest.raises(SystemExit, match="400 frames|does not|bytes"):
        cli.main(["life", "--seed", "3", "-F", "200", "-r", "-n"])
    for content in ("[]", "{", '{"blocks": 3}', '{"blocks": ["x"]}'):
        (file := tmp_path / "bad.json").write_text(content)
        with pytest.raises(SystemExit, match="Cannot read|cannot be used"):
            cli.main(["show", str(file), "-n"])


def test_a_random_start_can_be_repeated(capsys):
    cli.main(["life", "--dry-run"])
    out = capsys.readouterr().out
    seed = out.split("--seed ")[1].split()[0]
    cli.main(["life", "--seed", seed, "--dry-run"])
    assert capsys.readouterr().out == out
