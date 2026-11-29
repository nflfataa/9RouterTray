"""9Router daily usage reader. Local SQLite only, no network."""

import datetime as dt
import os
import sqlite3
from contextlib import closing
from pathlib import Path

DB = Path(os.environ["APPDATA"]) / "9router" / "db" / "data.sqlite"
GOAL = max(0, int(os.environ.get("ROUTER_TRAY_TOKEN_GOAL", "5000000")))


def day_start():
    now = dt.datetime.now().astimezone()
    return now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(dt.timezone.utc)


def open_db():
    return sqlite3.connect(f"file:///{DB.as_posix()}?mode=ro", uri=True, timeout=5)


def fetch():
    start = day_start().strftime("%Y-%m-%dT%H:%M:%S.000Z")
    with closing(open_db()) as db:
        req, tokens = db.execute(
            "select count(*), coalesce(sum(coalesce(promptTokens,0) + coalesce(completionTokens,0)),0) "
            "from usageHistory where timestamp >= ?", (start,)).fetchone()
    return int(req), int(tokens)


def main():
    req, tokens = fetch()
    pct = tokens * 100 // GOAL if GOAL else 0
    print(f"req={req} tokens={tokens} goal={GOAL} ({pct}%)")


if __name__ == "__main__":
    main()
