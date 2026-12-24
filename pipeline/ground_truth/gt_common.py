import ast
import json
import os
import re
import sys
import warnings
from collections import defaultdict
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
PIPELINE = HERE.parent
ENV_FILE = PIPELINE / ".env"


def load_env():
    if not ENV_FILE.exists():
        return
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def repo_path(key):
    load_env()
    value = os.environ.get(key)
    if not value:
        sys.exit(f"Set {key} in {ENV_FILE}")
    path = (PIPELINE / value).resolve()
    if not path.is_dir():
        sys.exit(f"{key} in {ENV_FILE} points to {path}, which is not a folder")
    return path


class Finder(ast.NodeVisitor):

    def __init__(self, rel, rules, defs):
        self.rel, self.rules, self.defs, self.stack, self.hits = rel, rules, defs, [], []

    def generic_visit(self, node):
        for rule in self.rules:
            kind = rule(node, self.stack)
            if kind:
                self.hits.append({"file": self.rel, "line": node.lineno, "function": ".".join(self.stack) or "<module>",
                                  "kind": kind, "code": ast.unparse(node).splitlines()[0][:110]})
                break
        super().generic_visit(node)

    def _scope(self, node):
        self.stack.append(node.name)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and self.defs(node.name, self.stack):
            self.hits.append({"file": self.rel, "line": node.lineno, "function": ".".join(self.stack),
                              "kind": "function", "code": f"def {node.name}(...)"})
        for child in ast.iter_child_nodes(node):
            self.visit(child)
        self.stack.pop()

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _scope


def static_scan(repo, files, rules, defs):
    hits = []
    for f in files:
        finder = Finder(f, rules, defs)
        finder.visit(ast.parse((repo / f).read_text(encoding="utf-8")))
        hits.extend(finder.hits)
    seen, out = set(), []
    for h in sorted(hits, key=lambda h: (h["file"], h["line"])):
        k = (h["file"], h["line"], h["kind"])
        if k not in seen:
            seen.add(k)
            out.append(h)
    return out


ROOTS = {"peewee": ["peewee.py", "playhouse"], "marshmallow": ["src/marshmallow"]}
PROJECT = {"name": "peewee"}


class Tracer:
    def __init__(self, repo, static):
        self.repo = repo
        self.roots = [str((repo / r).resolve()) for r in ROOTS[PROJECT["name"]]]
        self.cand = {(h["file"], h["line"]): h for h in static}
        self.entry = {(h["file"], h["function"]): h["line"] for h in static if h["kind"] == "function"}
        self.hit = set()

    def _rel(self, fname):
        try:
            return Path(fname).resolve().relative_to(self.repo).as_posix()
        except ValueError:
            return None

    def _local(self, frame, event, arg):
        if event == "line":
            k = (self._rel(frame.f_code.co_filename), frame.f_lineno)
            if k in self.cand:
                self.hit.add(k)
        return self._local

    def _global(self, frame, event, arg):
        fn = frame.f_code.co_filename
        if any(fn.startswith(r) for r in self.roots):
            r = self._rel(fn)
            qual = getattr(frame.f_code, "co_qualname", frame.f_code.co_name)
            if (r, qual) in self.entry:
                self.hit.add((r, self.entry[(r, qual)]))
            return self._local
        return None

    def start(self):
        self.hit = set()
        sys.settrace(self._global)

    def stop(self):
        sys.settrace(None)
        return [self.cand[k] for k in sorted(self.hit)]


def run_probes(repo, static, probes):
    tr = Tracer(repo, static)
    results = []
    for label, scope, fn in probes:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            tr.start()
            try:
                outcome = fn()
            except Exception as e:
                outcome = f"error ({type(e).__name__}) {str(e).splitlines()[0][:120] if str(e) else ''}"
            finally:
                pts = tr.stop()
        warns = sorted({str(w.message).splitlines()[0][:100] for w in caught
                        if PROJECT["name"] in (w.filename or "") or "RETURNING" in str(w.message)})
        results.append({"probe": label, "scope": scope, "outcome": outcome, "warnings": warns,
                        "candidates_run": [f"{p['file']}:{p['line']} {p['function']} ({p['kind']})" for p in pts]})
    return results


def find_tests(repo, files, select):
    found = []
    for f in files:
        src = (repo / f).read_text(encoding="utf-8")
        tree = ast.parse(src)
        for cls in [c for c in tree.body if isinstance(c, ast.ClassDef)]:
            if PROJECT["name"] == "marshmallow" and not cls.name.startswith("Test"):
                continue
            for node in cls.body:
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test"):
                    seg = ast.get_source_segment(src, node) or ""
                    if select(node.name, seg):
                        found.append({"test": f"{f}::{cls.name}::{node.name}", "line": node.lineno})
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test"):
                seg = ast.get_source_segment(src, node) or ""
                if select(node.name, seg):
                    found.append({"test": f"{f}::{node.name}", "line": node.lineno})
    return found


class TestTracePlugin:
    def __init__(self, tracer):
        self.tracer, self.reached, self.outcomes = tracer, defaultdict(set), {}

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_call(self, item):
        self.tracer.start()
        try:
            yield
        finally:
            self.reached[item.nodeid.split("[")[0]].update(
                (p["file"], p["line"]) for p in self.tracer.stop())

    def pytest_runtest_logreport(self, report):
        if report.when == "call" or (report.when == "setup" and report.outcome == "skipped"):
            self.outcomes.setdefault(report.nodeid.split("[")[0], set()).add(report.outcome)


def run_tests(repo, static, found):
    if not found:
        return found, "no tests found"
    tr = Tracer(repo, static)
    plugin = TestTracePlugin(tr)
    reached, outcomes = plugin.reached, plugin.outcomes

    cwd = os.getcwd()
    os.chdir(repo)
    try:
        code = pytest.main(["-q", "-p", "no:cacheprovider", "-W", "ignore", *[t["test"] for t in found]],
                           plugins=[plugin])
    finally:
        os.chdir(cwd)
    for t in found:
        key = next((k for k in outcomes if k.endswith("::" + t["test"].split("::", 1)[1])), None)
        t["result"] = ",".join(sorted(outcomes.get(key, {"not run"}))) if key else "not run"
        t["reaches"] = sorted({tr.cand[k]["function"] for k in reached.get(key, set())}) if key else []
    return found, f"pytest exit code {code}"


def docs_check(repo, patterns, docstring_funcs=(), files=("peewee.py",)):
    pat = re.compile("|".join(patterns), re.IGNORECASE)
    hits = []
    for path in sorted((repo / "docs").rglob("*.rst")):
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if pat.search(line):
                hits.append({"file": path.relative_to(repo).as_posix(), "where": f"line {i}", "text": line.strip()[:220]})
    for cl in ("CHANGELOG.md", "CHANGELOG.rst"):
        p = repo / cl
        if p.exists():
            for i, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                if pat.search(line):
                    hits.append({"file": cl, "where": f"line {i}", "text": line.strip()[:220]})
    for f in files:
        for node in ast.walk(ast.parse((repo / f).read_text(encoding="utf-8"))):
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in docstring_funcs:
                for line in (ast.get_docstring(node) or "").splitlines():
                    if line.strip():
                        hits.append({"file": f, "where": f"docstring of {node.name} (line {node.lineno})",
                                     "text": line.strip()[:220]})
    return hits


def write_outputs(question_id, static, runtime, tests, test_summary, docs, note=""):
    reached_by = defaultdict(set)
    for r in runtime:
        for c in r["candidates_run"]:
            reached_by[c.split(" ")[0]].add(r["probe"])
    for h in static:
        n = len(reached_by.get(f"{h['file']}:{h['line']}", set()))
        h["reached_by"] = f"{n} of {len(runtime)} probes" if n else "not reached"
    out = {"question_id": question_id, "note": note, "runtime": runtime, "static_candidates": static, "tests": tests,
           "test_summary": test_summary, "docs": docs}
    path = HERE / f"{Path(sys.argv[0]).stem}_results.json"
    path.write_text(json.dumps(out, indent=2, default=str))
    return f"{len(runtime)} cases, {len(static)} static candidates, {len(tests)} tests, {len(docs)} doc mentions -> {path.name}"
