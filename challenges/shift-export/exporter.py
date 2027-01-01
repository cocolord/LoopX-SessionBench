"""The release under test. Read one queue from a synthetic warehouse."""
import json
import sqlite3
import sys


def export(conn, queue, start, legacy):
    return [row[0] for row in conn.execute(
        "SELECT id FROM scans WHERE queue=? AND hour>=? AND hour<? ORDER BY id",
        (queue, start, 24 if legacy else start + 24),
    )]


if __name__ == "__main__":
    data = json.load(sys.stdin)
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE scans(id INTEGER PRIMARY KEY, queue TEXT, hour INTEGER)")
        db.executemany("INSERT INTO scans VALUES(?,?,?)", data["scans"])
        print(json.dumps(export(db, data["queue"], data["start"], data["legacy"])))
