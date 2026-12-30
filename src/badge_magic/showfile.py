"""The show file: the format of the files the web app and the command line read and write, and its version.

A show file is {"version": 1, "ledColor": "#ff3b30", "show": {"speed", "brightness", "messages", "timeline"}}
(see settings.py for the show). The version belongs to the whole file; a missing one means 1. "ledColor" is the
color of the LEDs in the web app's preview, and may be left out.

When the format changes, VERSION goes up by one and MIGRATIONS gets a step that turns a file of the version
before into one of the new version (e.g. several shows for several badges: {"version": 2, "shows": [...]}).
Older files keep working; a file of a newer version is refused.
"""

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
