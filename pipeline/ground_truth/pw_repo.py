import sys

import gt_common as gt

gt.PROJECT["name"] = "peewee"
REPO = gt.repo_path("PEEWEE_REPO")
sys.path.insert(0, str(REPO))
