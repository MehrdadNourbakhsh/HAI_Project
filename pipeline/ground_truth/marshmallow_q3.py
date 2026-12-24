import ast

import mm_common as mm

from marshmallow import Schema, ValidationError, fields, pre_load, validates, validates_schema

TARGETS = {("validates_schema",), ("Schema", "_do_load"), ("Schema", "_invoke_schema_validators"),
           ("Schema", "_run_validator"), ("Schema", "_invoke_field_validators")}


def rule(node, stack):
    if isinstance(node, ast.If):
        test = ast.unparse(node.test)
        if "skip_on_field_errors" in test:
            return "skips the validator after field errors"
        if "errors" in test or "pass_collection" in test or "many" in test:
            return "branch"
    if isinstance(node, ast.Assign) and "field_errors" in ast.unparse(node).split("=")[0]:
        return "records whether any field failed"
    if isinstance(node, ast.arg) and node.arg == "skip_on_field_errors":
        return "skip_on_field_errors argument"
    if isinstance(node, ast.Call) and "_invoke_schema_validators" in ast.unparse(node.func):
        return "runs the schema validators"
    return None


def make(skip=True, pass_collection=False, field_check=False, pre=False):
    calls = []

    class S(Schema):
        email = fields.Email(required=True)
        password = fields.String()
        confirm = fields.String()

        if field_check:
            @validates("password")
            def check_password(self, value, **kwargs):
                if len(value) < 8:
                    raise ValidationError("Too short.")

        if pre:
            @pre_load
            def fail(self, data, **kwargs):
                raise ValidationError("Bad input.")

        @validates_schema(skip_on_field_errors=skip, pass_collection=pass_collection)
        def match(self, data, **kwargs):
            calls.append(data)
            if not pass_collection and data.get("password") != data.get("confirm"):
                raise ValidationError("Passwords differ.", "confirm")

    return S, calls


def go(data, many=False, **kw):
    S, calls = make(**kw)
    return f"{mm.load(S(), data, many=many)}; validator called {len(calls)} time(s) with {calls!r}"


good = {"email": "ada@example.com", "password": "secret123", "confirm": "secret999"}
bad_email = {"email": "not-an-email", "password": "secret123", "confirm": "secret999"}


def make_probes():
    return [
        ("all fields valid", "in scope", lambda: go(good)),
        ("email field invalid", "in scope", lambda: go(bad_email)),
        ("required email missing", "in scope", lambda: go({"password": "a", "confirm": "b"})),
        ("unknown extra key (RAISE)", "in scope", lambda: go({**good, "extra": 1})),
        ("@validates('password') fails", "in scope", lambda: go({**good, "password": "short"}, field_check=True)),
        ("email invalid, skip_on_field_errors=False", "in scope", lambda: go(bad_email, skip=False)),
        ("many=True, item 1 has a bad email, item 0 valid", "in scope", lambda: go([good, bad_email], many=True)),
        ("many=True, bad email, skip_on_field_errors=False", "in scope",
         lambda: go([good, bad_email], many=True, skip=False)),
        ("pass_collection=True, many=True, bad email", "related",
         lambda: go([good, bad_email], many=True, pass_collection=True)),
        ("pre_load raises", "related", lambda: go(good, pre=True)),
    ]


def select(name, src):
    return "validates_schema" in src and ("skip_on_field_errors" in src or "error" in name)


if __name__ == "__main__":
    mm.run("marshmallow_q3", TARGETS, rule, make_probes, select,
           [r"validates_schema", r"skip_on_field_errors"], ("validates_schema",),
           note="Schema with email (Email, required), password and confirm. The schema validator checks that "
                "password and confirm match.")
