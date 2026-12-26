"""Versioned local CAS anchor. Separate administration is required for security."""
from contextlib import closing
import os
import sqlite3

from .trust_registry import LocalHeadAnchor, _hash, _private_path


class VersionedAnchor(LocalHeadAnchor):
    @classmethod
    def create(cls, path, initial_head):
        _hash(initial_head)
        path = _private_path(path)
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
              CREATE TABLE anchor (id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER NOT NULL,
                head TEXT NOT NULL);
              CREATE TABLE history (version INTEGER PRIMARY KEY, previous TEXT, head TEXT NOT NULL UNIQUE);
              CREATE TRIGGER history_no_update BEFORE UPDATE ON history
                BEGIN SELECT RAISE(ABORT,'append only'); END;
              CREATE TRIGGER history_no_delete BEFORE DELETE ON history
                BEGIN SELECT RAISE(ABORT,'append only'); END;
            """)
            db.execute("INSERT INTO anchor VALUES (1,0,?)", (initial_head,))
            db.execute("INSERT INTO history VALUES (0,NULL,?)", (initial_head,))
            db.commit()
        return cls(path)

    def snapshot(self):
        with closing(self._connect()) as db:
            db.execute("BEGIN")
            row = db.execute("SELECT version,head FROM anchor WHERE id=1").fetchone()
            history = db.execute("SELECT version,previous,head FROM history ORDER BY version").fetchall()
            previous = None
            for index, (version, parent, head) in enumerate(history):
                if version != index or parent != previous:
                    raise ValueError("ANCHOR_HISTORY")
                previous = _hash(head)
            if not history or row != (len(history) - 1, previous):
                raise ValueError("ANCHOR_HISTORY")
            return row

    def load(self):
        return self.snapshot()[1]

    def compare_and_swap_version(self, version, old, new):
        _hash(old); _hash(new)
        if type(version) is not int or version < 0 or old == new:
            return False
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                row = db.execute("SELECT version,head FROM anchor WHERE id=1").fetchone()
                history = db.execute("SELECT version,previous,head FROM history ORDER BY version").fetchall()
                previous = None
                for index, (v, parent, head) in enumerate(history):
                    if v != index or parent != previous:
                        raise ValueError("ANCHOR_HISTORY")
                    previous = _hash(head)
                if not history or row != (len(history) - 1, previous):
                    raise ValueError("ANCHOR_HISTORY")
                if row != (version, old) or any(h == new for _, _, h in history):
                    db.rollback()
                    return False
                db.execute("INSERT INTO history VALUES (?,?,?)", (version + 1, old, new))
                db.execute("UPDATE anchor SET version=?,head=? WHERE id=1", (version + 1, new))
                db.commit()
                return True
            except BaseException:
                db.rollback()
                raise

    def compare_and_swap(self, old, new):
        version, head = self.snapshot()
        return head == old and self.compare_and_swap_version(version, old, new)
