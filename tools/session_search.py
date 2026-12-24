#!/usr/bin/env python3
"""Search the OpenCode session history for prior findings.

The project's own credit ledger is derived from this database, so it is the
authoritative record of what was already established in earlier sessions.  Use
it before re-deriving something: the answer is often already there.

Usage:
    python session_search.py B86A
    python session_search.py "bank 15" --limit 20 --context 160

DB discovery order: $OPENCODE_DB, %LOCALAPPDATA%\\opencode\\opencode.db,
~/.local/share/opencode/opencode.db, D:\\Program Files\\OpenCode\\data\\opencode\\opencode.db
"""
import argparse
import os
import sqlite3
import sys


def find_db():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cands = [os.environ.get("OPENCODE_DB"),
             os.path.join(os.environ.get("LOCALAPPDATA", ""), "opencode", "opencode.db"),
             os.path.join(os.path.expanduser("~"), ".local", "share", "opencode", "opencode.db"),
             os.path.join("D:\\", "Program Files", "OpenCode", "data", "opencode", "opencode.db"),
             os.path.join(here, "opencode.db")]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def snippet(text, needle, width):
    i = text.lower().find(needle.lower())
    if i < 0:
        return text[:width].replace("\n", " ")
    lo = max(0, i - width // 2)
    hi = min(len(text), i + len(needle) + width // 2)
    return ("..." if lo else "") + text[lo:hi].replace("\n", " ") + ("..." if hi < len(text) else "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pattern")
    ap.add_argument("--limit", type=int, default=15)
    ap.add_argument("--context", type=int, default=200)
    ap.add_argument("--session", default=None, help="restrict to a session id or title fragment")
    args = ap.parse_args()

    db = find_db()
    if not db:
        print("no opencode.db found")
        return 2
    con = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
    # Newer OpenCode stores the whole message (including its text parts) as JSON
    # in session_message.data; session_part is empty.  Match on the JSON blob.
    sql = ("select s.title, s.id, m.type, m.time_created, m.data "
           "from session_message m "
           "join session_v2 s on s.id = m.session_id "
           "where m.data like ? ")
    params = ["%" + args.pattern + "%"]
    if args.session:
        sql += "and (s.id like ? or s.title like ?) "
        params += ["%" + args.session + "%", "%" + args.session + "%"]
    sql += "order by m.time_created desc limit ?"
    params.append(args.limit)

    rows = con.execute(sql, params).fetchall()
    print("db: %s" % db)
    print("hits: %d (showing %d)" % (len(rows), args.limit))
    import datetime
    for title, sid, mtype, ts, data in rows:
        when = datetime.datetime.fromtimestamp(ts / 1000).strftime("%Y-%m-%d %H:%M")
        print()
        print("== %s  [%s]  %s" % (when, mtype, (title or "")[:70]))
        print("   ", snippet(data, args.pattern, args.context))
    return 0


if __name__ == "__main__":
    sys.exit(main())
