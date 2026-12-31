"""The show file: the format of the files the web app and the command line read and write, and its version.

A show file is {"version": 1, "ledColor": "#ff3b30", "show": {"speed", "brightness", "messages", "timeline"}}
(see settings.py for the show). The version belongs to the whole file; a missing one means 1. "ledColor" is the
color of the LEDs in the web app's preview, and may be left out.

When the format changes, VERSION goes up by one and MIGRATIONS gets a step that turns a file of the version
before into one of the new version (e.g. several shows for several badges: {"version": 2, "shows": [...]}).
Older files keep working; a file of a newer version is refused.

Opening a file (open_file) migrates it, writes every setting its show leaves out with the value a missing setting
means (complete), and checks the show (settings.parse_show).
"""

from ..drawing.looks import BORDER_PRESETS
from .settings import BLOCK_TYPES, LOOK_SETTINGS, only_known, parse_show, settings_of

VERSION = 1

MIGRATIONS: dict = {}  # version -> a function from a file of the version before to one of this version


def migrate(file) -> dict:
    """A show file of any version as one of this version. Raises ValueError for a file that is none."""
    if not isinstance(file, dict) or not isinstance(file.get("show"), dict):
        raise ValueError('this is not a Badge Magic show file: it needs a "show"')
    version = file.get("version", 1)
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise ValueError("version must be a whole number from 1")
    if version > VERSION:
        raise ValueError(f"this file was made by a newer version of Badge Magic (format {version}); this one reads up to format {VERSION}")
    for step in range(version + 1, VERSION + 1):
        file = MIGRATIONS[step](file)
    return file | {"version": VERSION}


_PLAYBACK = {"speed": 4, "brightness": 100, "messages": "auto"}  # what parse_show reads when they are missing


def _filled(d: dict, known: dict, given: dict | None = None) -> dict:
    """d with every setting it leaves out written as the value a missing setting means."""
    return d | {key: (given or {}).get(key, s.first()) for key, s in known.items() if key not in d}


def complete(show) -> dict:
    """A show with every setting it leaves out written with the value that a missing setting means. It makes the
    same frames as the show itself, and it plays the same wherever it is opened: the editor fills in nothing on its
    own. Broken parts are left as they are, for parse_show to name."""
    if not isinstance(show, dict) or not isinstance(show.get("timeline"), dict):
        return show
    timeline = show["timeline"]
    blocks = timeline.get("blocks")
    if isinstance(blocks, list):
        out = []
        for b in blocks:
            try:
                out.append(_filled(b, settings_of(b)) if isinstance(b, dict) and b.get("type") in BLOCK_TYPES else b)
            except ValueError:  # e.g. an unknown effect: its settings are not known
                out.append(b)
        timeline = timeline | {"blocks": out}
    looks = timeline.get("looks")
    if isinstance(looks, dict):
        filled = {}
        for lane, segments in looks.items():
            if lane not in LOOK_SETTINGS or not isinstance(segments, list):
                filled[lane] = segments
                continue
            filled[lane] = []
            for seg in segments:
                preset = BORDER_PRESETS.get(seg.get("style"), {}) if lane == "border" and isinstance(seg, dict) else {}
                filled[lane].append(_filled(seg, LOOK_SETTINGS[lane], preset) if isinstance(seg, dict) else seg)
        timeline = timeline | {"looks": filled}
    return _filled(show, {}) | {key: show.get(key, value) for key, value in _PLAYBACK.items()} | {"timeline": timeline}


def open_file(data) -> dict:
    """A show file as one of this version, {"version", "ledColor", "show"}, with the show
    completed (see complete()) and checked. ledColor is None if the file has none."""
    file = migrate(data)
    only_known(file, ("version", "ledColor", "show"), "entry of the file")
    show = complete(file["show"])
    parse_show(show, empty=True)  # what is wrong is named now, not after the editor opened it
    color = file.get("ledColor")
    return {"version": file["version"], "ledColor": color if isinstance(color, str) else None, "show": show}
