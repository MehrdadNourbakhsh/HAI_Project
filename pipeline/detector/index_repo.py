import ast
import os
import re
from collections import Counter
from pathlib import Path

from detector import settings

SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", "env", ".tox", ".nox",
             "build", "dist", "site-packages", ".mypy_cache", ".pytest_cache", ".eggs"}
MAX_FILE_BYTES = settings.get_int("INDEX_MAX_FILE_BYTES")
MAX_SIGNATURE = settings.get_int("MAP_MAX_SIGNATURE")
MAX_DOC = settings.get_int("MAP_MAX_DOC")
RST_UNDERLINE = re.compile(r"^([=\-~^\"'`#*+.:_])\1{2,}\s*$")


def is_test_file(path):
    return path.startswith(("tests/", "test/")) or "/tests/" in path or Path(path).name.startswith("test_")


def signature(node):
    if isinstance(node, ast.ClassDef):
        bases = [ast.unparse(b) for b in node.bases] + [ast.unparse(k) for k in node.keywords]
        text = f"class {node.name}" + (f"({', '.join(bases)})" if bases else "")
    else:
        text = f"{'async def' if isinstance(node, ast.AsyncFunctionDef) else 'def'} {node.name}({ast.unparse(node.args)})"
        if node.returns:
            text += f" -> {ast.unparse(node.returns)}"
    marks = [ast.unparse(d) for d in node.decorator_list]
    text = " ".join(f"@{m}" for m in marks if len(m) <= 30) + (" " if marks else "") + text
    text = text.strip()
    return text if len(text) <= MAX_SIGNATURE else text[:MAX_SIGNATURE - 3] + "..."


def first_line(doc):
    line = (doc or "").strip().split("\n")[0].strip()
    return line if len(line) <= MAX_DOC else line[:MAX_DOC - 3] + "..."


def python_pieces(path, text):
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return None
    test = is_test_file(path)
    pieces = []

    def walk(body, prefix, in_class):
        for node in body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            start = min([d.lineno for d in node.decorator_list] + [node.lineno])
            qual = f"{prefix}{node.name}"
            if isinstance(node, ast.ClassDef):
                members = [n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
                first_member = min((min([d.lineno for d in m.decorator_list] + [m.lineno]) for m in members),
                                   default=node.end_lineno + 1)
                kind, end = "class", max(start, first_member - 1)
            else:
                kind, end = ("method" if in_class else "function"), node.end_lineno
            pieces.append({"id": f"{path}::{qual}", "file": path, "name": qual, "kind": kind,
                           "start": start, "end": end, "signature": signature(node),
                           "doc": first_line(ast.get_docstring(node)), "test": test})
            walk(node.body, qual + ".", isinstance(node, ast.ClassDef))

    walk(tree.body, "", False)
    return pieces


def doc_pieces(path, text):
    lines = text.splitlines()
    heads = []
    if path.endswith(".md"):
        in_code = False
        for i, line in enumerate(lines, 1):
            if line.lstrip().startswith("```"):
                in_code = not in_code
            elif not in_code and re.match(r"^#{1,6}\s+\S", line):
                heads.append((i, line.lstrip("#").strip()))
    else:
        for i in range(1, len(lines)):
            title, under = lines[i - 1], lines[i]
            if title.strip() and RST_UNDERLINE.match(under) and len(under.strip()) >= len(title.strip())\
                    and not RST_UNDERLINE.match(title):
                heads.append((i, title.strip()))
    if not heads or heads[0][0] > 1:
        heads.insert(0, (1, Path(path).name))
    pieces = []
    for k, (start, title) in enumerate(heads):
        end = heads[k + 1][0] - 1 if k + 1 < len(heads) else len(lines)
        if end >= start:
            pieces.append({"id": f"{path}::{title}#{start}", "file": path, "name": title, "kind": "doc",
                           "start": start, "end": end, "signature": title, "doc": "", "test": is_test_file(path)})
    return pieces


def files_from_folder(root):
    files = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".") and not d.endswith(".egg-info")]
        for name in filenames:
            if not name.endswith((".py", ".rst", ".md")):
                continue
            full = Path(dirpath) / name
            if full.stat().st_size > MAX_FILE_BYTES:
                continue
            try:
                text = full.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            files[full.relative_to(root).as_posix()] = text.replace("\r\n", "\n")
    return files


def build_index(root, name=None):
    root = Path(root).resolve()
    pieces, failed = [], []
    for path, text in sorted(files_from_folder(root).items()):
        if path.endswith(".py"):
            got = python_pieces(path, text)
            if got is None:
                failed.append(path)
            else:
                pieces += got
        else:
            pieces += doc_pieces(path, text)
    ids = Counter(p["id"] for p in pieces)
    for p in pieces:
        if ids[p["id"]] > 1:
            p["id"] += f"#{p['start']}"
    return {"repo": name or root.name, "root": str(root), "pieces": pieces,
            "unparsed": failed}


def make_map(index, include_tests=False):
    out, current = [], None
    for p in index["pieces"]:
        if p["test"] and not include_tests:
            continue
        if p["file"] != current:
            current = p["file"]
            out.append(current)
        depth = 1 if p["kind"] == "doc" else 1 + p["name"].count(".")
        line = f"{'  ' * depth}{p['start']}-{p['end']}  {p['signature']}"
        if p["doc"]:
            line += f'  "{p["doc"]}"'
        out.append(line)
    return "\n".join(out)
