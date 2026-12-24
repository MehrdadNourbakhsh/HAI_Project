import ast

import mm_common as mm

from marshmallow import EXCLUDE, INCLUDE, Schema, fields

TARGETS = {("SchemaOpts", "__init__"), ("Schema", "__init__"), ("Schema", "load"), ("Schema", "validate"),
           ("Schema", "_do_load"), ("Schema", "_deserialize"), ("Schema", "_init_fields"),
           ("Nested", "__init__"), ("Nested", "_load"), ("Nested", "_deserialize"), ("Nested", "schema")}


def rule(node, stack):
    if isinstance(node, (ast.If, ast.Assign, ast.Call, ast.Compare)):
        src = ast.unparse(node)
        if isinstance(node, ast.If) and "unknown" in ast.unparse(node.test):
            return "branch on unknown"
        if isinstance(node, ast.Assign) and "unknown" in src.split("=")[0]:
            return "sets unknown"
        if isinstance(node, ast.Call) and "store_error" in src and "unknown" in src:
            return "stores the Unknown field error"
        if isinstance(node, ast.Call) and ".load(" in src and "unknown" in src:
            return "passes unknown to the nested load"
        if isinstance(node, ast.If) and "dump_only" in ast.unparse(node.test):
            return "leaves dump_only fields out of load_fields"
    return None


class User(Schema):
    name = fields.String()
    age = fields.Integer()


class UserExclude(User):
    class Meta:
        unknown = EXCLUDE


class UserInclude(User):
    class Meta:
        unknown = INCLUDE


class Settings(Schema):
    theme = fields.String()


class Profile(Schema):
    name = fields.String()
    settings = fields.Nested(Settings)


class ProfileExclude(Profile):
    class Meta:
        unknown = EXCLUDE


class ProfileNestedExclude(Schema):
    name = fields.String()
    settings = fields.Nested(Settings, unknown=EXCLUDE)


class ProfileList(Schema):
    name = fields.String()
    settings = fields.List(fields.Nested(Settings))


class WithDumpOnly(Schema):
    name = fields.String()
    created = fields.String(dump_only=True)


class WithDataKey(Schema):
    email = fields.String(data_key="emailAddress")


extra = {"name": "ada", "age": 36, "theme": "dark"}
nested_extra = {"name": "ada", "settings": {"theme": "dark", "font": "big"}}


def make_probes():
    return [
        ("default schema, extra top-level key", "in scope", lambda: mm.load(User(), extra)),
        ("Meta.unknown = EXCLUDE", "in scope", lambda: mm.load(UserExclude(), extra)),
        ("Meta.unknown = INCLUDE", "in scope", lambda: mm.load(UserInclude(), extra)),
        ("INCLUDE keeps the raw value without conversion", "in scope",
         lambda: mm.load(UserInclude(), {"name": "ada", "score": "5"})),
        ("load(..., unknown=EXCLUDE) on a default schema", "in scope", lambda: mm.load(User(), extra, unknown=EXCLUDE)),
        ("load(..., unknown=RAISE) on a Meta EXCLUDE schema", "in scope",
         lambda: mm.load(UserExclude(), extra, unknown="raise")),
        ("Schema(unknown=INCLUDE) instance option", "in scope", lambda: mm.load(User(unknown=INCLUDE), extra)),
        ("nested extra key, parent load(unknown=EXCLUDE)", "in scope",
         lambda: mm.load(Profile(), nested_extra, unknown=EXCLUDE)),
        ("nested extra key, parent Meta.unknown = EXCLUDE", "in scope", lambda: mm.load(ProfileExclude(), nested_extra)),
        ("nested extra key, Nested(..., unknown=EXCLUDE)", "in scope",
         lambda: mm.load(ProfileNestedExclude(), nested_extra)),
        ("List(Nested) extra key, parent load(unknown=EXCLUDE)", "in scope",
         lambda: mm.load(ProfileList(), {"name": "ada", "settings": [{"theme": "dark", "font": "big"}]},
                         unknown=EXCLUDE)),
        ("input has a dump_only field", "in scope", lambda: mm.load(WithDumpOnly(), {"name": "ada", "created": "x"})),
        ("input uses the attribute name instead of data_key", "related",
         lambda: mm.load(WithDataKey(), {"email": "a@b.c"})),
        ("schema.validate() with an extra key", "related", lambda: repr(User().validate(extra))),
    ]


def select(name, src):
    return "unknown" in name or ("unknown" in src and ("EXCLUDE" in src or "INCLUDE" in src or "RAISE" in src))


if __name__ == "__main__":
    mm.run("marshmallow_q1", TARGETS, rule, make_probes, select,
           [r"\bunknown\b", r"\bEXCLUDE\b", r"\bINCLUDE\b", r"Unknown field"], ("Nested", "Schema", "load"),
           note="Schemas User(name, age), Settings(theme), Profile(name, settings=Nested(Settings)).")
