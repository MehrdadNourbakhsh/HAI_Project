import ast
from functools import partial
from types import SimpleNamespace

import gt_common as gt
import pw_repo

from peewee import CharField, Model, MySQLDatabase, PostgresqlDatabase, SqliteDatabase
from playhouse.mysql_ext import MariaDBConnectorDatabase

FILES = ["peewee.py", "playhouse/mysql_ext.py", "playhouse/cockroachdb.py", "playhouse/postgres_ext.py",
         "playhouse/sqlite_ext.py", "playhouse/apsw_ext.py"]
DEFS = {"bulk_create", "insert_many", "_pk_returning", "_execute", "handle_result", "init", "_set_server_version",
        "last_insert_id"}


def defs(name, stack):
    if name in ("_execute", "_pk_returning", "handle_result"):
        return "Insert" in stack
    if name == "init":
        return "SqliteDatabase" in stack
    return name in DEFS


def rule_flag(node, stack):
    if isinstance(node, ast.Assign):
        for t in node.targets:
            if (isinstance(t, ast.Name) and t.id == "returning_clause") or \
               (isinstance(t, ast.Attribute) and t.attr == "returning_clause"):
                return "sets returning_clause"
    if isinstance(node, ast.Attribute) and node.attr == "returning_clause" and isinstance(node.ctx, ast.Load):
        return "reads returning_clause"
    if isinstance(node, ast.Call) and ast.unparse(node.func).endswith("insert_many") and "bulk_create" in stack:
        return "bulk_create runs insert_many"
    if isinstance(node, ast.Call) and ast.unparse(node.func) == "setattr" and "bulk_create" in stack:
        return "bulk_create sets the id on the instance"
    if isinstance(node, ast.Call) and ast.unparse(node.func).endswith(".remove") and "bulk_create" in stack:
        return "bulk_create drops the auto-increment id column"
    return None


class FakeCursor:
    def __init__(self, rows, description):
        self.rows, self.description = list(rows), description
        self.rowcount, self.lastrowid = len(self.rows), (self.rows[-1][0] if self.rows else 7)

    def fetchone(self):
        return self.rows.pop(0) if self.rows else None

    def fetchall(self):
        out, self.rows = self.rows, []
        return out

    def fetchmany(self, n=1):
        out, self.rows = self.rows[:n], self.rows[n:]
        return out

    def close(self):
        pass


def fake_db(cls, **kw):
    class Fake(cls):
        def __init__(self, *a, **k):
            super().__init__("fake", **k)
            self.log = []

        def execute_sql(self, sql, params=None):
            self.log.append(sql)
            n = sql.count("), (") + 1 if "VALUES" in sql else 0
            rows = [(101 + i,) for i in range(n)] if "RETURNING" in sql else []
            return FakeCursor(rows, [("id",)])

        def _last_insert_rowid(self, cursor):
            return cursor.lastrowid

    return Fake(**kw)


def models(db):
    class User(Model):
        username = CharField()

        class Meta:
            database = db

    class Tag(Model):
        name = CharField(primary_key=True)

        class Meta:
            database = db
    return User, Tag


def sqlite(**kw):
    db = SqliteDatabase(":memory:", **kw)
    User, Tag = models(db)
    db.create_tables([User, Tag])
    return db, User, Tag


def ids(objs):
    return [o.id for o in objs]


def p_sqlite_default():
    db, User, _ = sqlite()
    users = [User(username=f"u{i}") for i in range(3)]
    User.bulk_create(users)
    return f"instance ids {ids(users)}, rows in table {list(User.select(User.id).tuples())}"


def p_sqlite_returning():
    db, User, _ = sqlite(returning_clause=True)
    users = [User(username=f"u{i}") for i in range(3)]
    User.bulk_create(users)
    return f"instance ids {ids(users)}"


def p_sqlite_batches():
    db, User, _ = sqlite(returning_clause=True)
    users = [User(username=f"u{i}") for i in range(5)]
    User.bulk_create(users, batch_size=2)
    return f"instance ids {ids(users)}"


def p_manual_ids():
    db, User, _ = sqlite()
    users = [User(id=100 + i, username=f"u{i}") for i in range(3)]
    User.bulk_create(users)
    return f"instance ids {ids(users)}, ids stored in table {[r[0] for r in User.select(User.id).tuples()]}"


def p_char_pk():
    db, _, Tag = sqlite()
    tags = [Tag(name=n) for n in ("a", "b")]
    Tag.bulk_create(tags)
    return f"instance keys {[t.name for t in tags]}, stored {[r[0] for r in Tag.select(Tag.name).tuples()]}"


def p_backend(cls):
    db = fake_db(cls)
    User, _ = models(db)
    users = [User(username=f"u{i}") for i in range(3)]
    User.bulk_create(users)
    return f"returning_clause={db.returning_clause}, SQL `{db.log[-1][:90]}`, instance ids {ids(users)}"


def p_mariadb(version):
    db = MariaDBConnectorDatabase("fake")
    db._set_server_version(SimpleNamespace(server_version=version))
    return f"server {version} -> returning_clause={db.returning_clause}"


def p_create():
    db, User, _ = sqlite()
    u = User.create(username="x")
    return f"Model.create sets id {u.id}"


def make_probes():
    return [
        ("SQLite, default settings", "in scope", p_sqlite_default),
        ("SQLite, returning_clause=True", "in scope", p_sqlite_returning),
        ("SQLite, returning_clause=True, batch_size=2", "in scope", p_sqlite_batches),
        ("Postgres (fake connection)", "in scope", partial(p_backend, PostgresqlDatabase)),
        ("MySQL (fake connection)", "in scope", partial(p_backend, MySQLDatabase)),
        ("MariaDBConnectorDatabase, server 10.5.0", "in scope", partial(p_mariadb, 100500)),
        ("MariaDBConnectorDatabase, server 10.4.0", "in scope", partial(p_mariadb, 100400)),
        ("SQLite, ids set by hand on an AutoField model", "related", p_manual_ids),
        ("SQLite, CharField primary key", "related", p_char_pk),
        ("SQLite, Model.create for comparison", "related", p_create),
    ]


def main():
    repo = pw_repo.REPO

    static = gt.static_scan(repo, [f for f in FILES if (repo / f).exists()], [rule_flag], defs)
    runtime = gt.run_probes(repo, static, make_probes())
    tests = gt.find_tests(repo, ["tests/models.py", "tests/fields.py", "tests/sqlite.py", "tests/postgres.py",
                                 "tests/mysql_ext.py", "tests/cockroachdb.py"],
                          lambda name, src: "bulk_create" in src or "returning_clause" in src)
    tests, summary = gt.run_tests(repo, static, tests)
    docs = gt.docs_check(repo, [r"bulk_create", r"returning_clause", r"RETURNING"], ("bulk_create",))
    print(gt.write_outputs("peewee_q1", static, runtime,
                           tests, summary, docs,
                           note="Postgres, MySQL, and MariaDB run through a fake connection that records SQL. "
                                "SQLite runs for real (sqlite3 in memory)."))


if __name__ == "__main__":
    main()
