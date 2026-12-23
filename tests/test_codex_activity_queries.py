"""Run the Codex calendar queries from the skill against synthetic data only."""

import os
import re
import sqlite3
import time
import unittest
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest.mock import patch


class CodexActivityQueries(unittest.TestCase):
    @unittest.skipUnless(hasattr(time, "tzset"), "requires POSIX timezone selection")
    def test_calendar_buckets(self):
        skill = Path(__file__).resolve().parents[1] / "skills/readme-skill/SKILL.md"
        # Treat backslash-newline as the documented shell command does.
        source = skill.read_text(encoding="utf-8").replace("\\\n", "")
        queries = re.findall(r'\$SQ "(SELECT [^"]+)"', source)

        def query_starting_with(prefix):
            matches = [query for query in queries if query.startswith(prefix)]
            self.assertEqual(len(matches), 1, prefix)
            return matches[0]

        hour = query_starting_with("SELECT strftime('%H'")
        day = query_starting_with("SELECT date(")
        month = query_starting_with("SELECT strftime('%Y-%m'")

        # These are 00:30 and 10:30 on February 1 in Shanghai.
        rows = [
            (int(datetime.fromisoformat(stamp).timestamp()), tokens, "demo")
            for stamp, tokens in (("2024-01-31T16:30:00+00:00", 30),
                                  ("2024-02-01T02:30:00+00:00", 70))
        ]
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE threads(created_at INTEGER, tokens_used INTEGER, model TEXT)")
            db.executemany("INSERT INTO threads VALUES (?, ?, ?)", rows)

            self.addCleanup(time.tzset)
            for zone, hours, dates, months in (
                ("Asia/Shanghai", [("00", 1), ("10", 1)], [("2024-02-01", 2)],
                 [("2024-02", 2, 100, "demo")]),
                ("UTC", [("02", 1), ("16", 1)], [("2024-01-31", 1), ("2024-02-01", 1)],
                 [("2024-01", 1, 30, "demo"), ("2024-02", 1, 70, "demo")]),
            ):
                with self.subTest(zone=zone), patch.dict(os.environ, TZ=zone):
                    time.tzset()
                    for query, expected in ((hour, hours), (day, dates), (month, months)):
                        with self.subTest(query=query):
                            self.assertEqual(sorted(db.execute(query)), expected)
