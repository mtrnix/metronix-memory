"""Dry run of the freeze builder: ``amend2_freeze.build_config`` on the repository as is.

``build_config`` runs every check of the builder (committed and tracked sources, commits,
the rerun's gate and equality check, the per-scorer rechecks of the frozen numbers, the
gate and the stored depth on the development files) and returns the sealed config. It
writes nothing; this script writes the config to the path given, outside the repository,
and never to ``research/abstention/config/amendment2_frozen.json``. Development data only.
"""

import json
import sys
import time
from pathlib import Path

from research.abstention.amendment2.freeze import verify_seal
from research.abstention.experiments import amend2_freeze

out = Path(sys.argv[1]).resolve()
if out.is_relative_to(amend2_freeze.REPO_ROOT):
    raise SystemExit("write the dry-run config outside the repository")
start = time.time()
config = amend2_freeze.build_config()
verify_seal(config)
out.write_text(json.dumps(config, indent=2, sort_keys=True), encoding="utf-8")
print(f"build_config passed every check in {time.time() - start:.0f}s")
print(f"code commit {config['code']['commit']}, content_sha256 {config['content_sha256']}")
for name, entry in config["scorers"].items():
    depth = entry["stored_depth"]
    print(f"{name}: k {depth['k']}, t_low {depth['t_low']!r}")
