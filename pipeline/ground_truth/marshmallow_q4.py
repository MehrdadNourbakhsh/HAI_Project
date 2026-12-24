import ast

import mm_common as mm

from marshmallow import Schema, fields

TARGETS = {("Field", "serialize"), ("Field", "get_value"), ("Field",), ("get_value",), ("_get_value_for_key",),
           ("Schema", "_serialize"), ("Schema", "get_attribute"), ("Schema", "dump"), ("Method",),
           ("Method", "_serialize"), ("Function",), ("Function", "_serialize"), ("Constant",),
           ("Constant", "_serialize"), ("Nested", "_serialize")}


def rule(node, stack):
    if isinstance(node, ast.Assign) and "_CHECK_ATTRIBUTE" in ast.unparse(node):
        return "sets _CHECK_ATTRIBUTE"
    if isinstance(node, ast.If):
        test = ast.unparse(node.test)
        if any(k in test for k in ("missing", "_CHECK_ATTRIBUTE", "None", "hasattr", "many")):
            return "branch"
    if isinstance(node, ast.Call):
        src = ast.unparse(node)
        if src.startswith(("getattr(", "self.serialize_func", "self._serialize_method")) or "get_value" in src:
            return "reads the value"
    if isinstance(node, ast.Continue):
        return "skips the field"
    return None


class Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class UserSchema(Schema):
    name = fields.String()
    bio = fields.String()


def dump(field, obj, name="bio"):
    S = Schema.from_dict({"name": fields.String(), name: field})
    try:
        return repr(S().dump(obj))
    except Exception as e:
        return f"error ({type(e).__name__}) {e}"


class WithMethod(Schema):
    name = fields.String()
    bio = fields.Method("get_bio")

    def get_bio(self, obj):
        return "from method"


def make_probes():
    return [
        ("String field, attribute missing", "in scope", lambda: dump(fields.String(), Obj(name="ada"))),
        ("String field, attribute is None", "in scope", lambda: dump(fields.String(), Obj(name="ada", bio=None))),
        ("String(dump_default='n/a'), attribute missing", "in scope",
         lambda: dump(fields.String(dump_default="n/a"), Obj(name="ada"))),
        ("String(dump_default=None), attribute missing", "in scope",
         lambda: dump(fields.String(dump_default=None), Obj(name="ada"))),
        ("String(required=True), attribute missing", "in scope",
         lambda: dump(fields.String(required=True), Obj(name="ada"))),
        ("dict object, key missing", "in scope", lambda: dump(fields.String(), {"name": "ada"})),
        ("Method field, attribute missing", "in scope", lambda: repr(WithMethod().dump(Obj(name="ada")))),
        ("Function(lambda o: o.bio), attribute missing", "in scope",
         lambda: dump(fields.Function(lambda o: o.bio), Obj(name="ada"))),
        ("Function(lambda o: getattr(o, 'bio', None)), attribute missing", "in scope",
         lambda: dump(fields.Function(lambda o: getattr(o, "bio", None)), Obj(name="ada"))),
        ("Constant('x'), attribute missing", "in scope", lambda: dump(fields.Constant("x"), Obj(name="ada"))),
        ("Nested field, attribute missing", "related",
         lambda: dump(fields.Nested(UserSchema), Obj(name="ada"), name="friend")),
        ("String(attribute='profile.bio'), profile missing", "related",
         lambda: dump(fields.String(attribute="profile.bio"), Obj(name="ada"))),
        ("many=True, one object misses the attribute", "related",
         lambda: repr(UserSchema(many=True).dump([Obj(name="ada", bio="x"), Obj(name="bob")]))),
    ]


def select(name, src):
    return ("dump" in src or "serialize" in name) and ("missing" in name or "_CHECK_ATTRIBUTE" in src
                                                        or "dump_default" in src or "missing" in src)


if __name__ == "__main__":
    mm.run("marshmallow_q4", TARGETS, rule, make_probes, select,
           [r"dump_default", r"get_attribute", r"_CHECK_ATTRIBUTE", r"missing attribute"],
           ("Field", "Method", "Function", "Constant", "get_value"),
           note="Objects are plain Python objects with only the attributes shown.")
