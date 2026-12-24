import ast

import gt_common as gt
import pw_repo

from peewee import CharField, IntegerField, Model, SqliteDatabase
from playhouse.sqlite_ext import JSONField

FILES = ["peewee.py"]
MODEL = {"__init__", "save", "_prune_fields", "dirty_fields", "dirty_field_names", "is_dirty"}


def defs(name, stack):
    if stack[:1] == ["Model"]:
        return name in MODEL
    if stack[:1] == ["Metadata"]:
        return name == "__init__"
    if stack[:1] in (["FieldAccessor"], ["ForeignKeyAccessor"]):
        return name == "__set__"
    return False


def rule(node, stack):
    if not defs(stack[-1] if stack else "", stack):
        return None
    if isinstance(node, ast.Attribute) and node.attr == "only_save_dirty":
        return "reads or sets only_save_dirty"
    if isinstance(node, ast.Attribute) and node.attr == "_dirty":
        return "uses the dirty set"
    if isinstance(node, ast.Call):
        name = ast.unparse(node.func)
        if name.endswith("_prune_fields"):
            return "keeps only some fields"
        if name.startswith("self.update(") or name == "self.update" or ".update(**field_dict)" in ast.unparse(node):
            return "sends the UPDATE"
    if isinstance(node, ast.If) and stack[-1] == "save":
        return "branch"
    return None


class Recording(SqliteDatabase):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.log = []

    def execute_sql(self, sql, params=None):
        self.log.append(sql)
        return super().execute_sql(sql, params)


def setup(dirty_only=False):
    db = Recording(":memory:")

    class User(Model):
        username = CharField()
        email = CharField()
        age = IntegerField()
        prefs = JSONField(default=dict)

        class Meta:
            database = db
            only_save_dirty = dirty_only

    db.create_tables([User])
    User.create(username="alice", email="a@x.com", age=30, prefs={"theme": "light"})
    user = User.get(User.username == "alice")
    db.log.clear()
    return db, User, user


def updates(db):
    return [s for s in db.log if s.startswith("UPDATE")] or ["no query"]


def p_default():
    db, User, u = setup()
    u.email = "new@x.com"
    u.save()
    return f"changed email only, SQL = {updates(db)[0]}"


def p_dirty_only():
    db, User, u = setup(dirty_only=True)
    u.email = "new@x.com"
    u.save()
    return f"only_save_dirty=True, SQL = {updates(db)[0]}"


def p_only_arg():
    db, User, u = setup()
    u.email = "new@x.com"
    u.save(only=[User.email])
    return f"save(only=[User.email]), SQL = {updates(db)[0]}"


def p_only_dirty_fields():
    db, User, u = setup()
    u.email = "new@x.com"
    u.save(only=u.dirty_fields)
    return f"save(only=u.dirty_fields), SQL = {updates(db)[0]}"


def p_nothing_changed():
    db, User, u = setup(dirty_only=True)
    ret = u.save()
    return f"only_save_dirty=True and nothing changed, save() returned {ret}, queries = {len(db.log)}"


def p_nothing_changed_default():
    db, User, u = setup()
    ret = u.save()
    return f"default and nothing changed, save() returned {ret}, SQL = {updates(db)[0]}"


def p_same_value():
    db, User, u = setup(dirty_only=True)
    u.email = u.email
    u.save()
    return f"set email to the same value, dirty = {u.dirty_field_names or 'cleared after save'}, SQL = {updates(db)[0]}"


def p_mutated_dict():
    db, User, u = setup(dirty_only=True)
    u.prefs["theme"] = "dark"
    dirty = u.dirty_field_names
    ret = u.save()
    stored = User.get_by_id(u.id).prefs
    return f"changed the dict in place, dirty = {dirty}, save() returned {ret}, stored prefs = {stored}"


def p_lost_update():
    db, User, u = setup()
    a = User.get_by_id(u.id)
    b = User.get_by_id(u.id)
    a.username = "alice2"
    a.save()
    b.email = "b@x.com"
    b.save()
    row = User.get_by_id(u.id)
    return f"two copies, A changed username, B changed email, final row username = {row.username}, email = {row.email}"


def p_lost_update_dirty():
    db, User, u = setup(dirty_only=True)
    a = User.get_by_id(u.id)
    b = User.get_by_id(u.id)
    a.username = "alice2"
    a.save()
    b.email = "b@x.com"
    b.save()
    row = User.get_by_id(u.id)
    return f"same with only_save_dirty=True, final row username = {row.username}, email = {row.email}"


def p_new_instance():
    db, User, u = setup(dirty_only=True)
    db.log.clear()
    User.create(username="bob", email="b@x.com", age=5)
    return f"create() with only_save_dirty=True, SQL = {[s for s in db.log if s.startswith('INSERT')][0]}"


def make_probes():
    return [
        ("default model, change one field, save()", "in scope", p_default),
        ("only_save_dirty=True, change one field, save()", "in scope", p_dirty_only),
        ("save(only=[User.email])", "in scope", p_only_arg),
        ("save(only=u.dirty_fields)", "in scope", p_only_dirty_fields),
        ("only_save_dirty=True, nothing changed", "in scope", p_nothing_changed),
        ("default model, nothing changed", "in scope", p_nothing_changed_default),
        ("only_save_dirty=True, field set to the same value", "related", p_same_value),
        ("only_save_dirty=True, dict field changed in place", "related", p_mutated_dict),
        ("default model, two copies of the same row saved", "related", p_lost_update),
        ("only_save_dirty=True, two copies of the same row saved", "related", p_lost_update_dirty),
        ("create() with only_save_dirty=True", "related", p_new_instance),
    ]


def main():
    repo = pw_repo.REPO

    static = gt.static_scan(repo, FILES, [rule], defs)
    runtime = gt.run_probes(repo, static, make_probes())
    tests = gt.find_tests(repo, ["tests/models.py"],
                          lambda name, src: "dirty" in name or "only_save_dirty" in src or "save_only" in name)
    tests, summary = gt.run_tests(repo, static, tests)
    docs = gt.docs_check(repo, [r"only_save_dirty", r"dirty_fields", r"re-saves all fields", r"is_dirty"],
                         ("save", "dirty_fields"))
    print(gt.write_outputs("peewee_q2", static, runtime,
                           tests, summary, docs,
                           note="All cases run on SQLite in memory. Each case loads a saved row with User.get() "
                                "and records the SQL that save() sends."))


if __name__ == "__main__":
    main()
