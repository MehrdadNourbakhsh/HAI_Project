import importlib.util
import sys
from functools import partial

import gt_common as gt
import mm_repo

from marshmallow import ValidationError

SRC = "src/marshmallow/"
FILES = [SRC + f for f in ("schema.py", "fields.py", "decorators.py", "utils.py", "error_store.py",
                           "exceptions.py", "validate.py")]
TEST_FILES = ["tests/test_schema.py", "tests/test_deserialization.py", "tests/test_serialization.py",
              "tests/test_fields.py", "tests/test_decorators.py", "tests/test_options.py"]


def load(schema, data, **kw):
    try:
        return f"ok {schema.load(data, **kw)!r}"
    except ValidationError as e:
        return f"ValidationError {e.messages!r}, valid_data {e.valid_data!r}"


def target_defs(targets, _name, stack):
    return tuple(stack) in targets


def target_rule(targets, rule, node, stack):
    return rule(node, stack) if tuple(stack) in targets else None


def run(question_id, targets, rule, make_probes, select, patterns, docstrings, note=""):
    if importlib.util.find_spec("simplejson") is None:
        sys.exit("The marshmallow tests need simplejson. Install it in the venv first.")
    repo = mm_repo.REPO
    defs = partial(target_defs, targets)
    static = gt.static_scan(repo, FILES, [partial(target_rule, targets, rule)], defs)
    runtime = gt.run_probes(repo, static, make_probes())
    tests = gt.find_tests(repo, TEST_FILES, select)
    tests, summary = gt.run_tests(repo, static, tests)
    docs = gt.docs_check(repo, patterns, docstrings, files=FILES)
    print(gt.write_outputs(question_id, static, runtime, tests, summary, docs, note=note))
