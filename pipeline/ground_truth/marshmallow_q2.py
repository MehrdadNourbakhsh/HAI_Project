import ast
import decimal
import json

import mm_common as mm

import simplejson
from marshmallow import Schema, fields

TARGETS = {("Number", "__init__"), ("Number", "_format_num"), ("Number", "_to_string"), ("Number", "_serialize"),
           ("Decimal", "__init__"), ("Decimal", "_format_num"), ("Decimal", "_to_string"),
           ("SchemaOpts", "__init__"), ("Schema", "dumps"), ("Schema", "dump"), ("Nested", "_serialize")}


def rule(node, stack):
    if isinstance(node, ast.If):
        return "branch"
    if isinstance(node, ast.Assign):
        left = ast.unparse(node).split("=")[0]
        if any(k in left for k in ("as_string", "places", "render_module", "allow_nan", "num_type")):
            return "sets " + left.strip()[:40]
    if isinstance(node, ast.Return):
        src = ast.unparse(node)
        if "as_string" in src or "render_module" in src or "_to_string" in src:
            return "returns the serialized value"
    if isinstance(node, ast.Call) and "quantize" in ast.unparse(node):
        return "rounds to places"
    return None


price = {"price": decimal.Decimal("9.99")}


def schema(field, render=None):
    attrs = {"price": field}
    if render:
        attrs["Meta"] = type("Meta", (), {"render_module": render})
    return type("S", (Schema,), attrs)()


def safe(fn):
    try:
        return repr(fn())
    except Exception as e:
        return f"error ({type(e).__name__}) {e}"


def make_probes():
    return [
        ("dump() with fields.Decimal()", "in scope", lambda: safe(lambda: schema(fields.Decimal()).dump(price))),
        ("json.dumps of that result", "in scope",
         lambda: safe(lambda: json.dumps(schema(fields.Decimal()).dump(price)))),
        ("schema.dumps() with the default render_module", "in scope",
         lambda: safe(lambda: schema(fields.Decimal()).dumps(price))),
        ("fields.Decimal(as_string=True), dumps()", "in scope",
         lambda: safe(lambda: schema(fields.Decimal(as_string=True)).dumps(price))),
        ("Meta.render_module = simplejson, dumps()", "in scope",
         lambda: safe(lambda: schema(fields.Decimal(), simplejson).dumps(price))),
        ("fields.Decimal(places=2), dump() of 9.999", "related",
         lambda: safe(lambda: schema(fields.Decimal(places=2)).dump({"price": decimal.Decimal("9.999")}))),
        ("fields.Decimal(), dump() of a float 9.99", "related",
         lambda: safe(lambda: schema(fields.Decimal()).dump({"price": 9.99}))),
        ("fields.Float(), dumps() of a Decimal", "related", lambda: safe(lambda: schema(fields.Float()).dumps(price))),
    ]


def select(name, src):
    return "decimal" in name.lower() and ("as_string" in src or "serializ" in name or "dump" in src)


if __name__ == "__main__":
    mm.run("marshmallow_q2", TARGETS, rule, make_probes, select,
           [r"as_string", r"render_module", r"not JSON serializable", r"decimal\.Decimal"],
           ("Decimal", "Number"),
           note="Each case dumps {\"price\": Decimal('9.99')} with a one-field schema.")
