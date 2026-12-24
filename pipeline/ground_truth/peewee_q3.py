import ast
from functools import partial

import gt_common as gt
import pw_repo

import peewee
from peewee import BooleanField, CharField, SqliteDatabase
from playhouse import signals

FILES = ["peewee.py", "playhouse/signals.py"]
WRITES = {"update", "insert", "insert_many", "delete", "create", "bulk_create", "bulk_update", "save",
          "delete_instance"}


def defs(name, stack):
    if stack[:1] == ["Model"]:
        return name in WRITES | {"__init__"}
    if stack[:1] == ["Signal"]:
        return name in ("send", "connect")
    if stack[:1] == ["_WriteQuery"]:
        return name == "_execute"
    return False


def rule(node, stack):
    if not stack or not defs(stack[-1], stack):
        return None
    if isinstance(node, ast.Call):
        name = ast.unparse(node.func)
        if name.endswith(".send"):
            return "sends a signal"
        if name.endswith(".save") or name.startswith("super(Model, self).save"):
            return "calls save()"
        if name in ("ModelUpdate", "ModelInsert", "ModelDelete"):
            return "builds a query"
        if name == "database.execute":
            return "runs the query"
    return None


counts = {}


def count(name, sender, instance, *a, **k):
    counts[name] = counts.get(name, 0) + 1


for sig in ("pre_save", "post_save", "pre_delete", "pre_init"):
    getattr(signals, sig).connect(partial(count, sig), name=f"gt_q6_{sig}")


def setup(base=signals.Model):
    db = SqliteDatabase(":memory:")

    class User(base):
        username = CharField()
        active = BooleanField(default=True)

        class Meta:
            database = db

    db.create_tables([User])
    for n in ("a", "b", "c"):
        User.create(username=n)
    counts.clear()
    return User


def show(extra=""):
    c = ", ".join(f"{k} {counts.get(k, 0)}" for k in ("pre_save", "post_save", "pre_delete", "pre_init"))
    return f"{extra}handler calls: {c}"


def p_update():
    User = setup()
    n = User.update(active=False).execute()
    return show(f"rows updated {n}, ")


def p_update_where():
    User = setup()
    n = User.update(active=False).where(User.username == "a").execute()
    return show(f"rows updated {n}, ")


def p_save():
    User = setup()
    u = User.get(User.username == "a")
    counts.clear()
    u.active = False
    u.save()
    return show()


def p_create():
    User = setup()
    User.create(username="d")
    return show()


def p_loop():
    User = setup()
    for u in User.select():
        u.active = False
        u.save()
    return show("loop over 3 rows with save(), ")


def p_insert_many():
    User = setup()
    User.insert_many([{"username": "d"}, {"username": "e"}]).execute()
    return show()


def p_bulk_create():
    User = setup()
    objs = [User(username="d"), User(username="e")]
    counts.clear()
    User.bulk_create(objs)
    return show("2 instances built first, then ")


def p_bulk_update():
    User = setup()
    objs = list(User.select())
    for o in objs:
        o.active = False
    counts.clear()
    User.bulk_update(objs, fields=[User.active])
    return show()


def p_delete_query():
    User = setup()
    n = User.delete().where(User.username == "a").execute()
    return show(f"rows deleted {n}, ")


def p_delete_instance():
    User = setup()
    u = User.get(User.username == "a")
    counts.clear()
    u.delete_instance()
    return show()


def p_select():
    User = setup()
    list(User.select())
    return show("select() of 3 rows, ")


def p_plain_model():
    User = setup(base=peewee.Model)
    u = User.get(User.username == "a")
    u.active = False
    u.save()
    return show("model subclasses peewee.Model, get() and save(), ")


def make_probes():
    return [
        ("User.update(active=False).execute()", "in scope", p_update),
        ("update() with a where clause", "in scope", p_update_where),
        ("get() then save()", "in scope", p_save),
        ("create()", "in scope", p_create),
        ("loop over select() calling save()", "related", p_loop),
        ("insert_many()", "related", p_insert_many),
        ("bulk_create()", "related", p_bulk_create),
        ("bulk_update()", "related", p_bulk_update),
        ("delete() query", "related", p_delete_query),
        ("delete_instance()", "related", p_delete_instance),
        ("select()", "related", p_select),
        ("model based on peewee.Model", "related", p_plain_model),
    ]


def main():
    repo = pw_repo.REPO

    static = gt.static_scan(repo, FILES, [rule], defs)
    runtime = gt.run_probes(repo, static, make_probes())
    tests = gt.find_tests(repo, ["tests/signals.py"], lambda name, src: True)
    tests, summary = gt.run_tests(repo, static, tests)
    docs = gt.docs_check(repo, [r"pre_save", r"signals? (fire|do not|are not)", r"playhouse\.signals",
                                r"do not trigger signals"], ("Signal", "save"), files=("playhouse/signals.py",))
    print(gt.write_outputs("peewee_q3", static, runtime,
                           tests, summary, docs,
                           note="All cases run on SQLite in memory with 3 users. Counting handlers are connected "
                                "to pre_save, post_save, pre_delete, and pre_init. Counts are reset after setup."))


if __name__ == "__main__":
    main()
