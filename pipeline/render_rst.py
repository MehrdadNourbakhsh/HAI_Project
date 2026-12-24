import re

from docutils import nodes
from docutils.core import publish_parts
from docutils.parsers.rst import Directive, directives, roles


_TITLE_TARGET = re.compile(r"^(.*?)\s*<([^<>]+)>$", re.S)


def _sphinx_role(name, rawtext, text, lineno, inliner, options=None, content=None):
    m = _TITLE_TARGET.match(text)
    shown = m.group(1) if m else text
    shown = shown.lstrip("~!")
    if name in ("ref", "doc", "term", "std:ref"):
        return [nodes.emphasis(rawtext, shown)], []
    return [nodes.literal(rawtext, shown)], []


_original_role = roles.role


def _role(role_name, language_module, lineno, reporter):
    fn, messages = _original_role(role_name, language_module, lineno, reporter)
    if fn is None:
        return _sphinx_role, []
    return fn, messages


roles.role = _role
for _name in ("ref", "doc", "term", "class", "meth", "func", "attr", "exc", "mod", "obj", "data",
              "const", "envvar", "option", "program", "file", "command", "kbd", "samp"):
    roles.register_canonical_role(_name, _sphinx_role)


class ApiObject(Directive):
    has_content = True
    optional_arguments = 1
    final_argument_whitespace = True
    option_spec = None

    def run(self):
        dl = nodes.definition_list(classes=["api"])
        item = nodes.definition_list_item()
        sig = " ".join(self.arguments).strip()
        kind = self.name.split(":")[-1]
        term = nodes.term()
        if kind not in ("method", "function", "attribute", "data", "staticmethod", "classmethod"):
            term += nodes.emphasis(text=kind + " ")
        term += nodes.literal(text=sig)
        item += term
        body = nodes.definition()
        self.state.nested_parse(self.content, self.content_offset, body)
        item += body
        dl += item
        return [dl]


class Box(Directive):
    has_content = True
    optional_arguments = 1
    final_argument_whitespace = True
    option_spec = None
    titles = {"seealso": "See also", "versionadded": "New in version", "versionchanged": "Changed in version",
              "deprecated": "Deprecated since version"}

    def run(self):
        box = nodes.admonition(classes=["note", self.name])
        title = self.titles.get(self.name, self.name.capitalize())
        if self.arguments:
            title += " " + self.arguments[0].split("\n")[0]
        box += nodes.title(text=title)
        self.state.nested_parse(self.content, self.content_offset, box)
        return [box]


class Skip(Directive):
    has_content = True
    optional_arguments = 1
    final_argument_whitespace = True
    option_spec = None

    def run(self):
        return []


for _kind in ("class", "method", "function", "attribute", "data", "exception", "staticmethod", "classmethod",
              "decorator", "module"):
    directives.register_directive(_kind, ApiObject)
    directives.register_directive("py:" + _kind, ApiObject)
for _kind in Box.titles:
    directives.register_directive(_kind, Box)
for _kind in ("toctree", "autoclass", "automodule", "autofunction", "automethod", "autosummary", "currentmodule",
              "py:currentmodule", "index", "highlight", "testsetup", "testcleanup", "only", "ifconfig", "literalinclude",
              "include", "image", "figure", "raw"):
    directives.register_directive(_kind, Skip)

SETTINGS = {
    "report_level": 5,
    "halt_level": 5,
    "raw_enabled": False,
    "file_insertion_enabled": False,
    "syntax_highlight": "none",
    "doctitle_xform": False,
    "embed_stylesheet": False,
    "warning_stream": False,
}


def render_rst(text):
    try:
        return publish_parts(text, writer_name="html5", settings_overrides=SETTINGS)["html_body"]
    except Exception:
        return None
