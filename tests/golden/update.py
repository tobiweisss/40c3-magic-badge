"""Store the frames of the saved shows anew, after a change that is meant to change them:

    uv run python tests/golden/update.py

Then review which shows changed (git diff tests/golden/shows.jsonl) and commit the file with the change.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from golden import SHOWS, fingerprint  # noqa: E402

lines = [json.loads(line) for line in SHOWS.read_text().splitlines()]
changed = 0
for case in lines:
    now = fingerprint(case["show"])
    changed += now != case["frames"]
    case["frames"] = now
SHOWS.write_text("".join(json.dumps(case, separators=(",", ":")) + "\n" for case in lines))
print(f"{len(lines)} shows, {changed} with other frames than before")
