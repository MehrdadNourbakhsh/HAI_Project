import sys

import gt_common as gt

gt.PROJECT["name"] = "marshmallow"
REPO = gt.repo_path("MARSHMALLOW_REPO")
sys.path.insert(0, str(REPO / "src"))
