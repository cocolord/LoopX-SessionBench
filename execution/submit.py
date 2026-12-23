"""Package only task-owned files. The verifier never executes this helper."""

import json
from pathlib import Path

paths = json.loads(Path("/input/paths.json").read_text())
gate = json.loads(Path("/app/gate.json").read_text())
files = {p: (Path("/app") / p).read_text() for p in paths}
Path("/out/submission.json").write_text(json.dumps(dict(files=files, gate=gate)))
