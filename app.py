import csv
import io
import os
import sqlite3
from datetime import date
from functools import wraps
from pathlib import Path

from flask import Flask, flash, redirect, render_template, request, send_file, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("DATABASE_PATH", BASE_DIR / "yak-t.db"))
app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", ""),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
)


def connect_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with connect_db() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS fuel_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plate TEXT NOT NULL,
            driver TEXT NOT NULL,
            entry_date TEXT NOT NULL,
            distance_km REAL NOT NULL CHECK(distance_km >= 0),
            liters REAL NOT NULL CHECK(liters > 0),
            unit_price REAL NOT NULL CHECK(unit_price >= 0),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        # Create the first login from environment variables; never ship a default password.
        username = os.environ.get("ADMIN_USERNAME", "").strip()
        password = os.environ.get("ADMIN_PASSWORD", "")
        if username and password:
            exists = db.execute("SELECT 1 FROM users LIMIT 1").fetchone()
            if not exists:
                db.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                           (username, generate_password_hash(password)))


init_db()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        with connect_db() as db:
            user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            destination = request.args.get("next", "")
            if not destination.startswith("/") or destination.startswith("//"):
                destination = url_for("index")
            return redirect(destination)
        flash("Kullanıcı adı veya parola hatalı.", "error")
    with connect_db() as db:
        has_users = db.execute("SELECT 1 FROM users LIMIT 1").fetchone() is not None
    return render_template("login.html", has_users=has_users)


@app.post("/logout")
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/", methods=["GET", "POST"])
@login_required
def index():
    if request.method == "POST":
        try:
            plate = request.form.get("plate", "").strip().upper()
            driver = request.form.get("driver", "").strip()
            entry_date = request.form.get("entry_date", "").strip()
            distance = float(request.form.get("distance_km", ""))
            liters = float(request.form.get("liters", ""))
            price = float(request.form.get("unit_price", ""))
            date.fromisoformat(entry_date)
            if not plate or not driver or distance < 0 or liters <= 0 or price < 0:
                raise ValueError
            with connect_db() as db:
                db.execute("""INSERT INTO fuel_records
                    (plate, driver, entry_date, distance_km, liters, unit_price)
                    VALUES (?, ?, ?, ?, ?, ?)""",
                    (plate, driver, entry_date, distance, liters, price))
            flash("Yakıt kaydı eklendi.", "success")
            return redirect(url_for("index"))
        except (ValueError, TypeError):
            flash("Bilgileri kontrol edin. Litre 0'dan büyük, km ve fiyat sıfır veya daha fazla olmalıdır.", "error")

    search = request.args.get("q", "").strip()
    with connect_db() as db:
        rows = db.execute("""SELECT * FROM fuel_records
            WHERE plate LIKE ? OR driver LIKE ? ORDER BY entry_date DESC, id DESC""",
            (f"%{search}%", f"%{search}%")).fetchall()
        totals = db.execute("""SELECT COUNT(*) AS count, COALESCE(SUM(liters), 0) AS liters,
            COALESCE(SUM(liters * unit_price), 0) AS cost,
            COALESCE(SUM(distance_km), 0) AS km FROM fuel_records""").fetchone()
    return render_template("index.html", rows=rows, totals=totals, search=search, today=date.today().isoformat())


@app.post("/delete/<int:record_id>")
@login_required
def delete_record(record_id):
    with connect_db() as db:
        db.execute("DELETE FROM fuel_records WHERE id = ?", (record_id,))
    flash("Kayıt silindi.", "success")
    return redirect(url_for("index"))


@app.get("/export.csv")
@login_required
def export_csv():
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["Sıra No", "Plaka", "Şoför Adı", "Tarih", "Gidilen Km", "Alınan Litre", "B.Fiyatı"])
    with connect_db() as db:
        rows = db.execute("SELECT * FROM fuel_records ORDER BY entry_date DESC, id DESC").fetchall()
    for number, row in enumerate(rows, 1):
        writer.writerow([number, row["plate"], row["driver"], row["entry_date"], row["distance_km"], row["liters"], row["unit_price"]])
    data = "\ufeff" + output.getvalue()
    return send_file(io.BytesIO(data.encode("utf-8")), mimetype="text/csv; charset=utf-8", as_attachment=True, download_name="arac-yakit-kayitlari.csv")


@app.post("/import.csv")
@login_required
def import_csv():
    uploaded = request.files.get("file")
    if not uploaded or not uploaded.filename.lower().endswith(".csv"):
        flash("Lütfen bir CSV dosyası seçin.", "error")
        return redirect(url_for("index"))
    raw = uploaded.read()
    text = None
    for encoding in ("utf-8-sig", "cp1254", "latin-1"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        flash("CSV dosyası okunamadı.", "error")
        return redirect(url_for("index"))
    reader = csv.DictReader(io.StringIO(text), delimiter=";")
    aliases = {
        "sıra no": "number", "sira no": "number", "plaka": "plate",
        "şoför adı": "driver", "sofor adi": "driver", "şoför adi": "driver",
        "tarih": "date", "gidilen km": "km", "alınan litre": "liters",
        "alinan litre": "liters", "b.fiyatı": "price", "b.fiyati": "price",
        "birim fiyat": "price"
    }
    headers = {str(key or "").strip().casefold(): key for key in (reader.fieldnames or [])}
    mapped = {canonical: headers[original] for original, canonical in aliases.items() if original in headers}
    required = {"plate", "driver", "date", "km", "liters", "price"}
    if not required.issubset(mapped):
        flash("CSV başlıkları şablonla eşleşmiyor. Noktalı virgül ayraçlı şablonu kullanın.", "error")
        return redirect(url_for("index"))
    imported = 0
    try:
        with connect_db() as db:
            for row in reader:
                def value(key):
                    return (row.get(mapped[key]) or "").strip()
                plate, driver, entry_date = value("plate").upper(), value("driver"), value("date")
                # Accept both ISO dates and common Turkish day.month.year dates.
                if "." in entry_date:
                    entry_date = date.strptime(entry_date, "%d.%m.%Y").isoformat()
                else:
                    entry_date = date.fromisoformat(entry_date).isoformat()
                km = float(value("km").replace(",", "."))
                liters = float(value("liters").replace(",", "."))
                price = float(value("price").replace(",", "."))
                if not plate or not driver or km < 0 or liters <= 0 or price < 0:
                    raise ValueError
                db.execute("INSERT INTO fuel_records (plate, driver, entry_date, distance_km, liters, unit_price) VALUES (?, ?, ?, ?, ?, ?)",
                           (plate, driver, entry_date, km, liters, price))
                imported += 1
    except (ValueError, TypeError, KeyError):
        flash(f"CSV içe aktarma durduruldu: {imported} kayıt eklendi; hatalı satırın tarih veya sayı bilgilerini kontrol edin.", "error")
        return redirect(url_for("index"))
    flash(f"{imported} kayıt içe aktarıldı.", "success")
    return redirect(url_for("index"))


@app.get("/template.csv")
@login_required
def template_csv():
    content = "\ufeffSıra No;Plaka;Şoför Adı;Tarih;Gidilen Km;Alınan Litre;B.Fiyatı\r\n"
    return send_file(io.BytesIO(content.encode("utf-8")), mimetype="text/csv; charset=utf-8", as_attachment=True, download_name="Arac-Yakit-Takip-Sablonu.csv")


if __name__ == "__main__":
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("SECRET_KEY ortam değişkenini ayarlayın.")
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)
