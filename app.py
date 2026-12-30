import logging
import os
import re
import secrets
import sqlite3
import time
from collections import deque
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from threading import Lock

from flask import Flask, abort, jsonify, request
from waitress import serve
from werkzeug.exceptions import HTTPException

ROOT = Path(__file__).resolve().parent


def validate(data):
    if not isinstance(data, dict):
        abort(400, "Send a return record.")
    fields = {}
    for key, limit in {"item": 80, "shop": 60, "note": 240, "method": 10}.items():
        value = data.get(key, "")
        if not isinstance(value, str) or len(value.strip()) > limit:
            abort(400, f"Check {key} (up to {limit} characters).")
        fields[key] = value.strip()
    if not fields["item"] or not fields["shop"]:
        abort(400, "Enter an item and store.")
    if fields["method"] not in ("Mail", "Store", "Pickup"):
        abort(400, "Choose a return method.")
    for key in ("deadline", "sent"):
        raw = data.get(key)
        if key == "sent" and raw is None:
            fields[key] = None
            continue
        try:
            day = date.fromisoformat(raw)
        except (TypeError, ValueError):
            abort(400, f"Check the {key} date.")
        if day.isoformat() != raw or day.year < 1900:
            abort(400, "Use a date from 1900 onwards.")
        fields[key] = raw
    amount, received = data.get("cents"), data.get("received")
    if type(amount) is not int or not 1 <= amount <= 999999999:
        abort(400, "Expected amount must be $0.01 through $9,999,999.99.")
    if received is not None and (
        type(received) is not int or not 0 <= received <= amount or not fields["sent"]
    ):
        abort(
            400,
            "Enter a return date and a refund between zero and the expected amount.",
        )
    return dict(fields, cents=amount, received=received)


def save(db, fields, key=None):
    if key is None:
        db.execute(
            """INSERT INTO returns(item,shop,cents,deadline,method,note,sent,received)
           VALUES(:item,:shop,:cents,:deadline,:method,:note,:sent,:received)""",
            fields,
        )
    else:
        changed = db.execute(
            """UPDATE returns SET item=:item,shop=:shop,cents=:cents,
            deadline=:deadline,method=:method,note=:note,sent=:sent,received=:received
            WHERE id=:id""",
            dict(fields, id=key),
        )
        if not changed.rowcount:
            abort(404, "Return missing. Reload the list.")


def snapshot(db):
    rows = db.execute("SELECT * FROM returns ORDER BY deadline,id").fetchall()
    return jsonify(
        rows=[dict(r) for r in rows],
        pending=sum(r["cents"] for r in rows if r["sent"] and r["received"] is None),
        refunded=sum(r["received"] or 0 for r in rows),
        difference=sum(
            r["cents"] - r["received"] for r in rows if r["received"] is not None
        ),
    )


def create_app(path, token):
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
        raise ValueError("Use a random URL-safe APP_TOKEN (32–128 characters).")
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=8192, TRUSTED_HOSTS=["127.0.0.1", "localhost"])
    Path(path).parent.mkdir(mode=0o700, parents=True, exist_ok=True)

    def connect():
        db = sqlite3.connect(path)
        db.row_factory = sqlite3.Row
        return db

    with closing(connect()) as db:
        if db.execute("PRAGMA user_version").fetchone()[0] == 0:
            db.executescript((ROOT / "001.sql").read_text())

    hits = deque()
    lock = Lock()

    @app.before_request
    def guard():
        if request.host.split(":")[0] not in ("127.0.0.1", "localhost"):
            abort(400, "Use the local link.")
        if request.path.startswith("/api/"):
            with lock:
                now = time.monotonic()
                while hits and hits[0] < now - 60:
                    hits.popleft()
                if len(hits) >= 180:
                    abort(429, "Too many requests. Try again in one minute.")
                hits.append(now)
            if not secrets.compare_digest(
                request.headers.get("Authorization", "").encode(),
                f"Bearer {token}".encode(),
            ):
                abort(401, "Reopen the private link from your terminal.")
            if request.method in ("POST", "PUT") and not request.is_json:
                abort(415, "Send JSON.")

    @app.after_request
    def headers(response):
        response.headers.update(
            {
                "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
                "Referrer-Policy": "no-referrer",
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
            }
        )
        if request.path.startswith("/api/"):
            app.logger.info("api %s %s", request.method, response.status_code)
        return response

    @app.errorhandler(Exception)
    def error(exc):
        if isinstance(exc, HTTPException):
            return jsonify(error=exc.description), exc.code
        app.logger.error("failure %s", type(exc).__name__)
        return jsonify(
            error="Could not access local data. Check storage and retry."
        ), 500

    @app.get("/")
    def home():
        return app.send_static_file("index.html")

    @app.get("/health")
    def health():
        with closing(connect()) as db:
            db.execute("SELECT id FROM returns LIMIT 1")
        return {"ok": True}

    @app.route("/api/returns", methods=["GET", "POST"])
    @app.route("/api/returns/<int:key>", methods=["PUT", "DELETE"])
    def returns(key=None):
        with closing(connect()) as db, db:
            if request.method == "DELETE":
                if not db.execute("DELETE FROM returns WHERE id=?", (key,)).rowcount:
                    abort(404, "Return already removed. Reload the list.")
            elif request.method in ("POST", "PUT"):
                save(db, validate(request.get_json()), key)
            return snapshot(db)

    @app.post("/api/sample")
    def sample():
        today = date.today()
        with closing(connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM returns").fetchone():
                abort(409, "Samples need an empty list.")
            for item, shop, cents, days, method, sent, received in [
                ("Canvas weekend bag", "North Lane", 6850, 1, "Store", None, None),
                ("Desk lamp", "Form House", 4200, 4, "Mail", None, None),
                ("Running shoes", "Stride", 8950, 8, "Pickup", None, None),
                ("Linen overshirt", "Field Goods", 5600, 2, "Mail", 3, None),
                ("Travel mug", "Daylight", 2400, -2, "Store", 6, 2200),
            ]:
                save(
                    db,
                    {
                        "item": item,
                        "shop": shop,
                        "cents": cents,
                        "deadline": str(today + timedelta(days=days)),
                        "method": method,
                        "note": "",
                        "sent": str(today - timedelta(days=sent)) if sent else None,
                        "received": received,
                    },
                )
            return snapshot(db)

    return app


if __name__ == "__main__":
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    port = int(os.getenv("PORT", "8711"))
    token = os.getenv("APP_TOKEN") or secrets.token_urlsafe(32)
    app = create_app(os.getenv("DB_PATH", "data/returns.sqlite"), token)
    print(f"Private link: http://127.0.0.1:{port}/#{token}", flush=True)
    serve(app, host="127.0.0.1", port=port)
