import ast

import gt_common as gt
import pw_repo

from peewee import CharField, ForeignKeyField, IntegrityError, Model, SqliteDatabase, TextField

FILES = ["peewee.py"]
TARGETS = {("Model", "delete_instance"), ("Model", "dependencies"), ("ForeignKeyField", "foreign_key_constraint"),
           ("SqliteDatabase", "init"), ("SqliteDatabase", "_add_conn_hooks"), ("SqliteDatabase", "_set_pragmas")}


def defs(name, stack):
    return tuple(stack) in TARGETS


def rule(node, stack):
    if not defs(None, stack):
        return None
    src = ast.unparse(node) if isinstance(node, (ast.Call, ast.If)) else ""
    if isinstance(node, ast.Call):
        if ".delete()" in src:
            return "sends a DELETE"
        if ".update(" in src:
            return "sets the key to NULL"
        if "ON DELETE" in src:
            return "adds ON DELETE"
        if "PRAGMA" in src or src.startswith("self._set_pragmas"):
            return "sets a pragma"
        if src.startswith("self.dependencies"):
            return "finds dependent rows"
    if isinstance(node, ast.Attribute) and node.attr == "_pragmas" and isinstance(node.ctx, ast.Store):
        return "stores the pragmas"
    if isinstance(node, ast.If):
        return "branch"
    return None


def build(on_delete=None, pragmas=None, fav_on_delete=None):
    log = []

    class DB(SqliteDatabase):
        def execute_sql(self, sql, params=None):
            log.append(sql)
            return super().execute_sql(sql, params)

    db = DB(":memory:", pragmas=pragmas)

    class Base(Model):
        class Meta:
            database = db

    class User(Base):
        name = CharField()

    class Tweet(Base):
        user = ForeignKeyField(User, backref="tweets", on_delete=on_delete)
        text = TextField()

    class Comment(Base):
        tweet = ForeignKeyField(Tweet, backref="comments", on_delete=on_delete)

    class Favorite(Base):
        user = ForeignKeyField(User, null=True, backref="favorites", on_delete=fav_on_delete)

    db.create_tables([User, Tweet, Comment, Favorite])
    u = User.create(name="ada")
    for i in range(2):
        t = Tweet.create(user=u, text=f"t{i}")
        Comment.create(tweet=t)
    Favorite.create(user=u)
    other = User.create(name="bob")
    Tweet.create(user=other, text="bob's")
    log.clear()
    return db, log, u, User, Tweet, Comment, Favorite


def left(User, Tweet, Comment, Favorite, uid):
    return (f"users {User.select().count()}, ada's tweets {Tweet.select().where(Tweet.user == uid).count()}, "
            f"comments {Comment.select().count()}, favorites {Favorite.select().count()} "
            f"(with NULL user {Favorite.select().where(Favorite.user.is_null()).count()})")


def deletes(log):
    return [s.split(" WHERE")[0] for s in log if s.startswith(("DELETE", "UPDATE"))]


def p_default():
    db, log, u, User, Tweet, Comment, Favorite = build()
    n = u.delete_instance()
    return f"returned {n}, left {left(User, Tweet, Comment, Favorite, u.id)}, SQL {deletes(log)}"


def p_recursive():
    db, log, u, User, Tweet, Comment, Favorite = build()
    u.delete_instance(recursive=True)
    return f"left {left(User, Tweet, Comment, Favorite, u.id)}, SQL {deletes(log)}"


def p_recursive_nullable():
    db, log, u, User, Tweet, Comment, Favorite = build()
    u.delete_instance(recursive=True, delete_nullable=True)
    return f"left {left(User, Tweet, Comment, Favorite, u.id)}, SQL {deletes(log)}"


def p_cascade_no_pragma():
    db, log, u, User, Tweet, Comment, Favorite = build(on_delete="CASCADE", fav_on_delete="SET NULL")
    u.delete_instance()
    return (f"foreign_keys pragma = {db.foreign_keys}, left {left(User, Tweet, Comment, Favorite, u.id)}")


def p_cascade_pragma():
    db, log, u, User, Tweet, Comment, Favorite = build(on_delete="CASCADE", pragmas={"foreign_keys": 1}, fav_on_delete="SET NULL")
    try:
        u.delete_instance()
        res = "deleted"
    except IntegrityError as e:
        res = f"IntegrityError: {e}"
    return f"foreign_keys pragma = {db.foreign_keys}, {res}, left {left(User, Tweet, Comment, Favorite, u.id)}"


def p_pragma_no_cascade():
    db, log, u, User, Tweet, Comment, Favorite = build(pragmas={"foreign_keys": 1})
    try:
        u.delete_instance()
        res = "deleted"
    except IntegrityError as e:
        res = f"IntegrityError: {e}"
    return f"{res}, left {left(User, Tweet, Comment, Favorite, u.id)}"


def p_delete_query():
    db, log, u, User, Tweet, Comment, Favorite = build()
    User.delete().where(User.id == u.id).execute()
    return f"left {left(User, Tweet, Comment, Favorite, u.id)}"


def p_orphan():
    db, log, u, User, Tweet, Comment, Favorite = build()
    u.delete_instance()
    t = Tweet.select().where(Tweet.user == u.id).first()
    try:
        t.user
        res = "loaded"
    except User.DoesNotExist as e:
        res = f"{type(e).__name__}"
    return f"after the default delete, an orphan tweet has user_id {t.user_id}, tweet.user -> {res}"


def make_probes():
    return [
        ("default delete_instance()", "in scope", p_default),
        ("delete_instance(recursive=True)", "in scope", p_recursive),
        ("delete_instance(recursive=True, delete_nullable=True)", "in scope", p_recursive_nullable),
        ("on_delete='CASCADE' (favorites SET NULL), default SQLite settings", "in scope", p_cascade_no_pragma),
        ("on_delete='CASCADE' (favorites SET NULL) with pragmas={'foreign_keys': 1}", "in scope", p_cascade_pragma),
        ("pragmas={'foreign_keys': 1} and no on_delete", "related", p_pragma_no_cascade),
        ("User.delete() query", "related", p_delete_query),
        ("orphan tweet after the default delete", "related", p_orphan),
    ]


def main():
    repo = pw_repo.REPO

    static = gt.static_scan(repo, FILES, [rule], defs)
    runtime = gt.run_probes(repo, static, make_probes())
    tests = gt.find_tests(repo, ["tests/models.py", "tests/schema.py"],
                          lambda name, src: "delete_instance" in name or "delete_recursive" in name
                          or name == "test_delete_nullable" or name == "test_create_foreign_key_sql")
    tests, summary = gt.run_tests(repo, static, tests)
    docs = gt.docs_check(repo, [r"delete_instance", r"recursive=True", r"delete_nullable", r"ON DELETE",
                                r"foreign_keys"], ("delete_instance",))
    print(gt.write_outputs("peewee_q4", static, runtime,
                           tests, summary, docs,
                           note="All cases run on SQLite in memory. User ada has 2 tweets, 1 comment on each, and "
                                "1 favorite with a nullable user key. User bob has 1 tweet."))


if __name__ == "__main__":
    main()
