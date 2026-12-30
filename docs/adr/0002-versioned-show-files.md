# One show file with a format version, and a missing setting means one thing

Show files are meant to be exported, shared and imported. Before, the web app wrote projects (`{version: 5, ledColor, show}`, a version nothing read) and exported shows for the command line, which also read bare timelines, so there were three kinds of file; the editor filled in what a file left out with the settings of a *new* block (and new random seeds), while the command line read the same gaps as other values, so one file played differently in each; and block types of an earlier format were recognised in two places. We decided:

- There is one **show file**, `{"version", "ledColor", "show"}`, which the web app saves, imports and exports and the command line plays (`showfile.py`).
- The **version belongs to the file**, not to the show, so a later format can hold more than one show (e.g. one per badge, `{"version": 2, "shows": [...]}`), reached from version 1 by a migration step. A missing version means 1; a newer one is refused.
- The server opens every file for the editor (`/api/open`, `settings.open_file`) and writes out every setting the show leaves out with the value a missing setting means; the editor applies its settings for new blocks only to blocks the user adds.
- **Unknown settings are refused**, at every level of the file (a block, a look segment, its ends, the show, the file), naming the block and the key: a typo such as `"hodl"` would otherwise be ignored without a word. The editor writes only the settings a block has (a generator only those of its effect), and no ids of blocks: they name blocks only while the editor runs, and look ends are saved as block numbers. `keep` on look ends is the editor's and is known.
- Format 1 starts clean: there were no saved files to keep, so the older block types of collapses and rises are no longer read.

## Consequences

- The format promises the meaning of the settings, not identical frames: a game, effect or transition may be drawn better in a later version of Badge Magic, and a show file then plays a little differently. Such a change stores the frames of the saved shows anew in the same commit (see below), so the review shows which shows changed; it needs no new format version.

- The meaning of a missing setting is part of the format: changing a default in `settings.py` changes how existing files play, so it needs a new format version with a migration that writes the old default into older files.
- The frames of saved shows are pinned in `tests/golden/shows.jsonl`; a change that is meant to change frames stores them anew with `tests/golden/update.py`.
- A hand-written file for the command line needs the wrapper `{"show": {...}}`; a bare show or timeline is refused with a message.
