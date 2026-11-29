"""9Router daily token bar + request log in the Windows tray. Local SQLite only, no network."""

import ctypes
import datetime as dt
import os
import sqlite3
import sys
import threading
import winreg
from contextlib import closing
from pathlib import Path

import pystray
from PIL import Image, ImageDraw

DB = Path(os.environ["APPDATA"]) / "9router" / "db" / "data.sqlite"
LOG_DIR = Path(__file__).resolve().parent / "logs"
INTERVAL = int(os.environ.get("ROUTER_TRAY_INTERVAL", "60"))
GOAL = max(0, int(os.environ.get("ROUTER_TRAY_TOKEN_GOAL", "5000000")))
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "9RouterUsageTray"

state = {"req": None, "tokens": None, "logs": [], "updated": None, "error": None}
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


def fetch(limit=12):
    start = day_start().strftime("%Y-%m-%dT%H:%M:%S.000Z")
    with closing(open_db()) as db:
        req, tokens = db.execute(
            "select count(*), coalesce(sum(coalesce(promptTokens,0) + coalesce(completionTokens,0)),0) "
            "from usageHistory where timestamp >= ?", (start,)).fetchone()
        rows = db.execute(
            "select h.timestamp, coalesce(c.name, h.provider), h.model, "
            "coalesce(h.promptTokens,0) + coalesce(h.completionTokens,0), coalesce(h.cost,0), coalesce(h.status,'') "
            "from usageHistory h left join providerConnections c on c.id = h.connectionId "
            "where h.timestamp >= ? order by h.timestamp desc limit ?", (start, limit)).fetchall()
    logs = []
    for ts, provider, model, tok, cost, status in rows:
        if provider.startswith("openai-compatible"):
            provider = "Custom"
        logs.append({
            "time": dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(),
            "provider": provider, "model": model, "tokens": tok, "cost": cost, "status": status,
        })
    return int(req), int(tokens), logs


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


def log_label(r):
    return f"{r['time']:%H:%M}  {r['provider'][:12]}  {r['model'][:20]}  {fmt(r['tokens'])} tok"


def write_log(open_file=True):
    req, tokens, logs = fetch(limit=500)
    p = tokens * 100 // GOAL if GOAL else 0
    LOG_DIR.mkdir(exist_ok=True)
    path = LOG_DIR / f"log-{dt.date.today():%Y-%m-%d}.txt"
    lines = [
        f"9Router usage log - {dt.date.today():%Y-%m-%d}",
        f"Requests: {req} | Tokens: {tokens} | Target: {GOAL} | {p}%",
        "",
    ]
    for r in logs:
        lines.append(f"{r['time']:%H:%M:%S}  {r['provider'][:16]:<16}  {r['model'][:44]:<44}  "
                     f"{r['tokens']:>9,} tok  ${r['cost']:.6f}  {r['status']}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    if open_file:
        os.startfile(path)


def open_log():
    try:
        write_log()
    except Exception as e:
        state["error"] = f"{type(e).__name__}: {e}"
    render()


def build_menu():
    p = percent()
    if state["tokens"] is None:
        header = "Memuat…"
    else:
        header = f"Token hari ini: {fmt(state['tokens'])} / {fmt(GOAL)} ({p}%)"
    logs = [pystray.MenuItem(log_label(r), None, enabled=False) for r in state["logs"][:10]]
    if not logs:
        logs = [pystray.MenuItem("Belum ada pemakaian", None, enabled=False)]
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
        pystray.MenuItem("Log terbaru", pystray.Menu(*logs)),
        pystray.MenuItem("Buka log lengkap", open_log),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Refresh sekarang", lambda: wake.set(), default=True),
        pystray.MenuItem("Mulai saat login", lambda: toggle_startup(), checked=lambda i: startup_enabled()),
        pystray.MenuItem("Keluar", lambda: icon.stop()),
    )


def render():
    icon.icon = make_icon(percent())
    icon.title = tooltip()
    icon.menu = build_menu()


def refresh():
    try:
        state["req"], state["tokens"], state["logs"] = fetch()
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


def startup_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_NAME)
        return True
    except OSError:
        return False


def toggle_startup():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if startup_enabled():
            winreg.DeleteValue(k, RUN_NAME)
        else:
            py = Path(sys.executable).with_name("pythonw.exe")
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, f'"{py}" "{Path(__file__).resolve()}"')


def main():
    global icon
    if ctypes.windll.kernel32.CreateMutexW(None, False, "9RouterUsageTrayMutex") and \
            ctypes.windll.kernel32.GetLastError() == 183:
        return
    icon = pystray.Icon("9router-usage", make_icon(0), "9Router: memuat…", build_menu())
    threading.Thread(target=worker, daemon=True).start()
    icon.run()


if __name__ == "__main__":
    if "--once" in sys.argv:
        r, t, logs = fetch()
        print(f"req={r} tokens={t} logs={len(logs)}")
    elif "--log" in sys.argv:
        write_log(open_file=False)
        print("log written")
    else:
        main()
