"""Local-only purchase planning dashboard. No marketplace integration."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs
from readiness import evaluate
from priority import rank

DB = Path(__file__).with_name("plans.sqlite3")
WIB = timezone(timedelta(hours=7))


def normalize_schedule(value):
    """Accept local date/time as WIB; retain ISO API compatibility."""
    when = datetime.fromisoformat(value)
    if when.tzinfo is None:
        when = when.replace(tzinfo=WIB)
    return when.isoformat()


def schedule_input(value):
    """Convert stored timestamps to browser datetime-local format."""
    try:
        when = datetime.fromisoformat(value)
        if when.tzinfo is not None:
            when = when.astimezone(WIB)
        return when.strftime("%Y-%m-%dT%H:%M:%S")
    except (TypeError, ValueError):
        return ""



def connect():
    db = sqlite3.connect(DB)
    db.execute("CREATE TABLE IF NOT EXISTS plans (id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
    return db


def page():
    with closing(connect()) as db:
        plans = [dict(json.loads(row[1]), _id=row[0]) for row in db.execute("SELECT id, data FROM plans ORDER BY id")]
    rows = []
    for item in rank(plans):
        p = item["plan"]
        cells = [p["product"], p["variant"], p["priority"], p["price"],
                 ", ".join(item["issues"]) or "Siap"]
        plan_id = p["_id"]
        actions = (f'<a href="/edit?id={plan_id}">Edit</a> '
                   f'<form method="post" action="/delete" style="display:inline">'
                   f'<input type="hidden" name="id" value="{plan_id}">'
                   f'<button>Hapus</button></form>')
        rows.append("<tr>" + "".join("<td>" + escape(str(c)) + "</td>" for c in cells)
                    + "<td>" + actions + "</td></tr>")
    return """<!doctype html><html lang="id"><meta charset="utf-8">
<title>V2 Planning</title><style>
body{font:16px system-ui;max-width:900px;margin:40px auto;padding:16px;background:#f4f6fa;color:#182238}
form,table{background:white;padding:16px;border-radius:12px;width:100%;box-sizing:border-box}
label{display:block;margin:10px 0}input,button{font:inherit;padding:8px}td,th{padding:10px;text-align:left;border-bottom:1px solid #ddd}
</style><h1>V2 · Purchase Planning — Jadwal WIB</h1><p>Perencanaan lokal, tanpa koneksi marketplace.</p>
<form method="post" action="/plans">
<label>Produk <input name="product" required></label>
<label>Varian <input name="variant" required></label>
<label>Harga (Rp) <input name="price" type="number" min="0" required></label>
<label>Anggaran (Rp) <input name="budget" type="number" min="0" required></label>
<label>Saldo (Rp) <input name="balance" type="number" min="0" required></label>
<label>Prioritas (1 tertinggi) <input name="priority" type="number" min="1" max="5" value="1" required></label>
<label>📅 Tanggal <input name="schedule_date" type="date" required></label>
<label>🕒 Jam (WIB) <input name="schedule_time" type="time" value="00:00" required></label>
<label><input type="checkbox" name="address_ready"> Alamat siap</label>
<label><input type="checkbox" name="payment_ready"> Pembayaran siap</label>
<button>Simpan rencana</button></form>
<h2>Daftar rencana</h2><table><tr><th>Produk</th><th>Varian</th><th>Prioritas</th><th>Harga</th><th>Status</th><th>Aksi</th></tr>
""" + "".join(rows) + "</table></html>"


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, body):
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body.encode("utf-8"))

    def do_GET(self):
        if self.path.startswith("/edit?"):
            try:
                plan_id = int(parse_qs(self.path.split("?", 1)[1])["id"][0])
                with closing(connect()) as db:
                    row = db.execute("SELECT data FROM plans WHERE id=?", (plan_id,)).fetchone()
                if row is None:
                    self.respond(404, "Rencana tidak ditemukan")
                    return
                p = json.loads(row[0])
                fields = []
                for key in ("product", "variant", "price", "budget", "balance", "priority", "schedule"):
                    value = escape(str(p.get(key, "")), quote=True)
                    if key == "schedule":
                        value = escape(schedule_input(p.get(key, "")), quote=True)
                        fields.append(f'<label>Tanggal <input type="date" name="schedule_date" value="{value[:10]}" required></label><br>')
                        fields.append(f'<label>Jam (WIB) <input type="time" name="schedule_time" value="{value[11:16]}" required></label><br>')
                    else:
                        fields.append(f'<label>{key} <input name="{key}" value="{value}" required></label><br>')
                for key in ("address_ready", "payment_ready"):
                    checked = "checked" if p.get(key) is True else ""
                    fields.append(f'<label><input type="checkbox" name="{key}" {checked}> {key}</label><br>')
                self.respond(200, '<!doctype html><meta charset="utf-8"><h1>Edit rencana</h1>'
                             + f'<form method="post" action="/update"><input type="hidden" name="id" value="{plan_id}">'
                             + "".join(fields) + '<button>Simpan</button></form><a href="/">Kembali</a>')
            except (KeyError, ValueError):
                self.respond(400, "ID tidak valid")
            return
        if self.path != "/":
            self.respond(404, "Not found")
            return
        self.respond(200, page())

    def do_POST(self):
        if self.path not in ("/plans", "/update", "/delete"):
            self.respond(404, "Not found")
            return
        # Reject cross-origin browser submissions.
        origin = self.headers.get("Origin")
        if origin and origin != "http://127.0.0.1:8766":
            self.respond(403, "Forbidden")
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 8192:
                raise ValueError("Invalid request size")
            data = parse_qs(self.rfile.read(size).decode("utf-8"))
            if self.path == "/delete":
                plan_id = int(data["id"][0])
                with closing(connect()) as db:
                    db.execute("CREATE TABLE IF NOT EXISTS reminders (plan_id INTEGER PRIMARY KEY, schedule TEXT NOT NULL)")
                    db.execute("DELETE FROM reminders WHERE plan_id=?", (plan_id,))
                    db.execute("DELETE FROM plans WHERE id=?", (plan_id,))
                    db.commit()
                self.send_response(303)
                self.send_header("Location", "/")
                self.end_headers()
                return
            p = {k: data[k][0] for k in ("product", "variant")}
            p["schedule"] = data["schedule_date"][0] + "T" + data["schedule_time"][0]
            p["schedule"] = normalize_schedule(p["schedule"])
            for k in ("price", "budget", "balance", "priority"):
                p[k] = int(data[k][0])
            for k in ("address_ready", "payment_ready"):
                p[k] = k in data
            if not 1 <= p["priority"] <= 5:
                raise ValueError("Prioritas tidak valid")
            if any(p[k] < 0 for k in ("price", "budget", "balance")) or not p["product"].strip() or not p["variant"].strip():
                raise ValueError("Data tidak valid")
            if any(x for x in evaluate(p) if "ISO 8601" in x):
                raise ValueError("Jadwal tidak valid")
            with closing(connect()) as db:
                if self.path == "/update":
                    plan_id = int(data["id"][0])
                    cursor = db.execute("UPDATE plans SET data=? WHERE id=?", (json.dumps(p), plan_id))
                    if cursor.rowcount == 0:
                        self.respond(404, "Rencana tidak ditemukan")
                        return
                else:
                    db.execute("INSERT INTO plans(data) VALUES (?)", (json.dumps(p),))
                db.commit()
        except (KeyError, ValueError, UnicodeError):
            self.respond(400, "Input tidak valid")
            return
        self.send_response(303)
        self.send_header("Location", "/")
        self.end_headers()


if __name__ == "__main__":
    print("Local dashboard: http://127.0.0.1:8766")
    HTTPServer(("127.0.0.1", 8766), Handler).serve_forever()
