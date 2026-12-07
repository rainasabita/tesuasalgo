"""Jembatan web <-> Python. Jalankan:  python server.py
lalu buka http://127.0.0.1:5000  (JANGAN buka index.html langsung dari folder)
File halaman (index.html, style.css, app.js) ditaruh di folder public/
(untuk Vercel), atau web/, atau di folder yang sama dengan server.py. Perhitungan ada di otak.py.
"""
import os
import uuid
from datetime import date
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from otak import (ALERGEN_TAGS, FOODS, FOOD_BY_ID, aman, baca_log, bmi_info,
                  jumlahkan, lock, nutrisi, parse_alergi, susun_menu, tulis_log)

BASE = Path(__file__).parent
# Lokal: cari di public/, web/, atau folder yang sama. Di Vercel, public/ disajikan CDN.
WEB = next((d for d in (BASE / "public", BASE / "web") if (d / "index.html").exists()), BASE)
HALAMAN = {"index.html", "style.css", "app.js"}  # hanya file ini yang disajikan

app = Flask(__name__)


@app.get("/")
def index():
    return send_from_directory(WEB, "index.html")


@app.get("/<path:nama>")
def statis(nama):
    if nama not in HALAMAN:
        return jsonify(error="Tidak ditemukan."), 404
    return send_from_directory(WEB, nama)


@app.errorhandler(Exception)
def semua_error(e):
    """Selalu balas JSON supaya app.js tidak gagal membaca respons."""
    if isinstance(e, HTTPException):
        return jsonify(error=e.description), e.code
    app.logger.exception("Error server")
    return jsonify(error="Terjadi kesalahan di server."), 500


def to_int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def to_float(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def body():
    return request.get_json(force=True, silent=True) or {}


@app.get("/api/ping")
def ping():
    return jsonify(ok=True, python=True)


@app.get("/api/makanan")
def api_makanan():
    tags, free = parse_alergi(request.args.get("alergi", ""))
    aman_list = [f for f in FOODS if aman(f, tags, free)]
    return jsonify(makanan=aman_list, tersembunyi=len(FOODS) - len(aman_list), alergen=ALERGEN_TAGS)


@app.post("/api/bmi")
def api_bmi():
    d = body()
    try:
        berat, tinggi, usia = float(d["berat"]), float(d["tinggi"]), int(float(d["usia"]))
        if not (20 <= berat <= 300 and 100 <= tinggi <= 250 and 10 <= usia <= 100):
            raise ValueError
    except (KeyError, ValueError, TypeError):
        return jsonify(error="Isi berat (20-300 kg), tinggi (100-250 cm), dan usia (10-100) dengan benar."), 400
    return jsonify(bmi_info(berat, tinggi, usia, d.get("jk", "L"), d.get("aktivitas"), d.get("tujuan")))


@app.post("/api/nutrisi")
def api_nutrisi():
    d = body()
    items = []
    for it in d.get("items", []):
        f = FOOD_BY_ID.get(to_int(it.get("id")))
        gram = to_float(it.get("gram"))
        if f and gram > 0:
            items.append({**nutrisi(f, gram), "id": f["id"], "nama": f["nama"], "gram": gram})
    return jsonify(items=items, total=jumlahkan(items))


@app.get("/api/log")
def api_log_get():
    tgl = request.args.get("tanggal", date.today().isoformat())
    with lock:
        entri = [e for e in baca_log() if e["tanggal"] == tgl]
    return jsonify(entri=entri, total=jumlahkan(entri))


@app.post("/api/log")
def api_log_add():
    d = body()
    f = FOOD_BY_ID.get(to_int(d.get("food_id")))
    gram = to_float(d.get("gram"))
    if not f or gram <= 0:
        return jsonify(error="Pilih makanan dan isi gram dengan benar."), 400
    e = {
        "id": uuid.uuid4().hex[:8], "tanggal": d.get("tanggal") or date.today().isoformat(),
        "waktu": d.get("waktu", "Sarapan"), "nama": f["nama"], "gram": gram, **nutrisi(f, gram),
    }
    with lock:
        data = baca_log()
        data.append(e)
        tulis_log(data)
    return jsonify(e)


@app.delete("/api/log/<eid>")
def api_log_del(eid):
    with lock:
        tulis_log([e for e in baca_log() if e["id"] != eid])
    return jsonify(ok=True)


@app.post("/api/rekomendasi")
def api_rekomendasi():
    d = body()
    try:
        kalori = float(d["kalori"])
        anggaran = float(d["anggaran"]) if d.get("anggaran") else None  # anggaran opsional
        if kalori < 800 or (anggaran is not None and anggaran < 10000):
            raise ValueError
    except (KeyError, ValueError, TypeError):
        return jsonify(error="Isi target kalori (min 800) dan anggaran harian (min Rp10.000)."), 400
    tags, free = parse_alergi(d.get("alergi", ""))
    if d.get("diet") == "tanpa_daging_merah":
        free.append("sapi")
    disukai = {to_int(i) for i in d.get("disukai", [])}
    return jsonify(susun_menu(kalori, anggaran, d.get("diet") == "vegetarian", disukai, tags, free))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"Folder halaman: {WEB}")
    print(f"Buka http://127.0.0.1:{port}")
    app.run(host="127.0.0.1", port=port, debug=True)