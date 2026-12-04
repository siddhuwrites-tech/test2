import argparse
import json
import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
TZ = ZoneInfo("Asia/Kolkata")
UTC = timezone.utc
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def database_connection(db_path):
    connection = sqlite3.connect(db_path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def iso_utc(value):
    return value.astimezone(UTC).isoformat(timespec="seconds")


def initialize_database(db_path):
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with database_connection(db_path) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS slots (
                id INTEGER PRIMARY KEY,
                starts_at TEXT NOT NULL UNIQUE,
                ends_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY,
                slot_id INTEGER NOT NULL UNIQUE REFERENCES slots(id),
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS slots_range ON slots(starts_at, ends_at);
            """
        )
        if connection.execute("SELECT COUNT(*) FROM slots").fetchone()[0] == 0:
            tomorrow = datetime.now(TZ).date() + timedelta(days=1)
            seed_times = [
                datetime.combine(tomorrow, datetime.min.time(), TZ).replace(hour=10),
                datetime.combine(tomorrow, datetime.min.time(), TZ).replace(hour=14, minute=30),
                datetime.combine(tomorrow + timedelta(days=2), datetime.min.time(), TZ).replace(hour=11),
            ]
            for start in seed_times:
                start_utc = iso_utc(start)
                connection.execute(
                    "INSERT INTO slots(starts_at, ends_at) VALUES (?, ?)",
                    (start_utc, iso_utc(start + timedelta(minutes=30))),
                )


def create_slot(db_path, starts_at):
    try:
        start = datetime.fromisoformat(starts_at.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        raise ValueError("Enter a valid date and time.")
    if start.tzinfo is None:
        raise ValueError("A timezone is required for the selected time.")
    start = start.astimezone(UTC)
    now = datetime.now(UTC)
    if start <= now:
        raise ValueError("Choose a time in the future.")
    if start > now + timedelta(days=7) or start + timedelta(minutes=30) > now + timedelta(days=7):
        raise ValueError("Choose a time within the next seven days.")
    end = start + timedelta(minutes=30)
    starts_text = iso_utc(start)
    ends_text = iso_utc(end)
    with database_connection(db_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        overlap = connection.execute(
            "SELECT 1 FROM slots WHERE starts_at < ? AND ends_at > ? LIMIT 1",
            (ends_text, starts_text),
        ).fetchone()
        if overlap:
            raise SlotConflict("That time overlaps an existing slot.")
        cursor = connection.execute(
            "INSERT INTO slots(starts_at, ends_at) VALUES (?, ?)",
            (starts_text, ends_text),
        )
        return cursor.lastrowid


def create_booking(db_path, slot_id, name, email):
    name = name.strip() if isinstance(name, str) else ""
    email = email.strip() if isinstance(email, str) else ""
    if not name or len(name) > 100:
        raise ValueError("Enter your name (up to 100 characters).")
    if len(email) > 254 or not EMAIL_RE.fullmatch(email):
        raise ValueError("Enter a valid email address.")
    try:
        slot_id = int(slot_id)
    except (TypeError, ValueError):
        raise ValueError("Choose an available appointment time.")

    with database_connection(db_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        slot = connection.execute(
            "SELECT starts_at FROM slots WHERE id = ?", (slot_id,)
        ).fetchone()
        if not slot:
            raise ValueError("That appointment time is no longer available.")
        if datetime.fromisoformat(slot["starts_at"]) <= datetime.now(UTC):
            raise ValueError("That appointment time has passed. Choose another time.")
        try:
            cursor = connection.execute(
                "INSERT INTO bookings(slot_id, name, email, created_at) VALUES (?, ?, ?, ?)",
                (slot_id, name, email, iso_utc(datetime.now(UTC))),
            )
        except sqlite3.IntegrityError:
            raise SlotConflict("That time was just booked. Please choose another time.")
        return cursor.lastrowid


def available_slots(db_path):
    now = iso_utc(datetime.now(UTC))
    cutoff = iso_utc(datetime.now(UTC) + timedelta(days=7))
    with database_connection(db_path) as connection:
        rows = connection.execute(
            """SELECT s.id, s.starts_at, s.ends_at FROM slots s
               LEFT JOIN bookings b ON b.slot_id = s.id
               WHERE b.id IS NULL AND s.starts_at > ? AND s.starts_at < ?
               ORDER BY s.starts_at""",
            (now, cutoff),
        ).fetchall()
    return [dict(row) for row in rows]


def host_data(db_path):
    with database_connection(db_path) as connection:
        rows = connection.execute(
            """SELECT s.id, s.starts_at, s.ends_at, b.name, b.email
               FROM slots s LEFT JOIN bookings b ON b.slot_id = s.id
               ORDER BY s.starts_at"""
        ).fetchall()
    return [dict(row) for row in rows]


class SlotConflict(Exception):
    pass


def handler_for_db(db_path):
    class Handler(BaseHTTPRequestHandler):
        server_version = "DemoBooking/1.0"

        def respond(self, status, value, content_type="application/json; charset=utf-8"):
            if content_type.startswith("application/json"):
                body = json.dumps(value).encode("utf-8")
            else:
                body = value
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def read_json(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length > 16_384:
                    raise ValueError
                return json.loads(self.rfile.read(length))
            except (ValueError, json.JSONDecodeError):
                raise ValueError("Send a valid request.")

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/health":
                self.respond(200, {"status": "ok"})
            elif path == "/api/slots":
                self.respond(200, available_slots(db_path))
            elif path == "/api/host":
                self.respond(200, host_data(db_path))
            else:
                pages = {
                    "/": "index.html",
                    "/book/demo": "booking.html",
                    "/styles.css": "styles.css",
                    "/host.js": "host.js",
                    "/booking.js": "booking.js",
                }
                filename = pages.get(path)
                if not filename:
                    self.respond(404, {"error": "Not found."})
                    return
                content_type = "text/css; charset=utf-8" if filename.endswith(".css") else "text/javascript; charset=utf-8" if filename.endswith(".js") else "text/html; charset=utf-8"
                self.respond(200, (STATIC / filename).read_bytes(), content_type)

        def do_POST(self):
            path = urlsplit(self.path).path
            try:
                data = self.read_json()
                if path == "/api/slots":
                    slot_id = create_slot(db_path, data.get("starts_at"))
                    self.respond(201, {"id": slot_id})
                elif path == "/api/bookings":
                    booking_id = create_booking(
                        db_path, data.get("slot_id"), data.get("name"), data.get("email")
                    )
                    self.respond(201, {"id": booking_id})
                else:
                    self.respond(404, {"error": "Not found."})
            except SlotConflict as error:
                self.respond(409, {"error": str(error)})
            except ValueError as error:
                self.respond(400, {"error": str(error)})
            except (AttributeError, TypeError):
                self.respond(400, {"error": "Send a valid request."})

        def log_message(self, fmt, *args):
            print("%s - %s" % (self.log_date_time_string(), fmt % args))

    return Handler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    args = parser.parse_args()
    db_path = os.environ.get("APPT_DB_PATH", str(ROOT / "data" / "bookings.sqlite"))
    initialize_database(db_path)
    server = ThreadingHTTPServer((args.host, args.port), handler_for_db(db_path))
    print(f"Demo booking app listening on http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
