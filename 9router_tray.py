"""9Router daily token bar in the Windows tray. Local SQLite only, no network."""

import datetime as dt
import os
import sqlite3
import sys
import threading
from contextlib import closing
from pathlib import Path

import pystray
from PIL import Image, ImageDraw

DB = Path(os.environ["APPDATA"]) / "9router" / "db" / "data.sqlite"
INTERVAL = int(os.environ.get("ROUTER_TRAY_INTERVAL", "60"))
GOAL = max(0, int(os.environ.get("ROUTER_TRAY_TOKEN_GOAL", "5000000")))

state = {"req": None, "tokens": None, "updated": None, "error": None}
wake = threading.Event()
icon = None


def fmt(n):
    return f"{n:,}".replace(",", ".")


def compact(n):
    return f"{n / 1_000_000:.2f} jt" if n >= 1_000_000 else f"{n / 1000:.0f} rb" if n >= 1000 else str(n)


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


def percent():
    if state["tokens"] is None or not GOAL:
        return 0
    return state["tokens"] * 100 // GOAL


def make_icon(pct):
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((4, 20, 60, 44), radius=12, fill="#1E293B", outline="#94A3B8", width=2)
    fill = min(max(pct, 0), 100) / 100
    if fill:
        color = "#22C55E" if pct < 70 else "#F59E0B" if pct < 90 else "#EF4444"
        d.rounded_rectangle((8, 24, 8 + max(4, int(48 * fill)), 40), radius=8, fill=color)
    return img


def tooltip():
    if state["error"]:
        return "9Router: gagal baca database"
    if state["tokens"] is None:
        return "9Router: memuat…"
    return (f"9Router hari ini · {state['req']} req · "
            f"{compact(state['tokens'])} / {compact(GOAL)} token ({percent()}%)")[:120]


def build_menu():
    p = percent()
    if state["tokens"] is None:
        header = "Memuat…"
    else:
        header = f"Token hari ini: {fmt(state['tokens'])} / {fmt(GOAL)} ({p}%)"
    return pystray.Menu(
        pystray.MenuItem("9Router", None, enabled=False),
        pystray.MenuItem(header, None, enabled=False),
        pystray.MenuItem(f"Request: {fmt(state['req'])}" if state["req"] is not None else "Request: —",
                         None, enabled=False),
        pystray.MenuItem(f"Update {state['updated']:%H:%M}" if state["updated"] else "Memuat…",
                         None, enabled=False),
        pystray.MenuItem(f"Error: {state['error']}", None, enabled=False,
                         visible=bool(state["error"])),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Refresh sekarang", lambda: wake.set(), default=True),
        pystray.MenuItem("Keluar", lambda: icon.stop()),
    )


def render():
    icon.icon = make_icon(percent())
    icon.title = tooltip()
    icon.menu = build_menu()


def refresh():
    try:
        state["req"], state["tokens"] = fetch()
        state["error"] = None
        state["updated"] = dt.datetime.now()
    except Exception as e:
        state["error"] = f"{type(e).__name__}: {e}"
    render()


def worker():
    while True:
        refresh()
        wake.wait(INTERVAL)
        wake.clear()


def main():
    global icon
    icon = pystray.Icon("9router-usage", make_icon(0), "9Router: memuat…", build_menu())
    threading.Thread(target=worker, daemon=True).start()
    icon.run()


if __name__ == "__main__":
    if "--once" in sys.argv:
        r, t = fetch()
        print(f"req={r} tokens={t}")
    else:
        main()
