"""OTAK SmartMeal (Python) - semua data dan perhitungan ada di sini:
BMI/BMR, nutrisi, filter alergi, rekomendasi menu, dan catatan harian.
File ini tidak tahu apa-apa soal web; server.py yang menghubungkannya ke halaman.
"""
import json
import os
import random
import threading
import uuid
from pathlib import Path

BASE = Path(__file__).parent
# Di Vercel folder proyek read-only, jadi log ditulis ke /tmp (tidak permanen).
LOG_FILE = Path("/tmp/log_harian.json") if os.environ.get("VERCEL") else BASE / "log_harian.json"
lock = threading.Lock()

# ---------------------------------------------------------------------------
# DATABASE MAKANAN (nilai per 100 g, perkiraan dari TKPI/USDA)
# (nama, kategori, porsi_g, kal, protein, karbo, lemak, serat, harga/porsi, alergen, vegetarian)
# ---------------------------------------------------------------------------
RAW = [
    ("Nasi putih", "karbo", 150, 130, 2.7, 28, 0.3, 0.4, 3000, [], True),
    ("Nasi merah", "karbo", 150, 111, 2.6, 23, 0.9, 1.8, 4000, [], True),
    ("Kentang rebus", "karbo", 150, 87, 1.9, 20, 0.1, 1.8, 3000, [], True),
    ("Ubi rebus", "karbo", 150, 86, 1.6, 20, 0.1, 3.0, 3000, [], True),
    ("Roti gandum", "karbo", 60, 250, 10, 43, 3.5, 7.0, 3500, ["gluten"], True),
    ("Oatmeal", "karbo", 50, 380, 13, 67, 7, 10, 4000, ["gluten"], True),
    ("Mie telur rebus", "karbo", 150, 138, 4.5, 25, 2, 1.2, 4000, ["gluten", "telur"], True),
    ("Dada ayam panggang", "lauk", 100, 165, 31, 0, 3.6, 0, 8000, [], False),
    ("Ayam goreng", "lauk", 100, 260, 24, 8, 15, 0.3, 9000, ["gluten"], False),
    ("Telur rebus", "lauk", 55, 155, 13, 1.1, 11, 0, 2500, ["telur"], True),
    ("Ikan nila bakar", "lauk", 100, 128, 26, 0, 2.7, 0, 9000, ["ikan"], False),
    ("Tempe kukus", "lauk", 80, 200, 19, 9, 11, 1.4, 3000, ["kedelai"], True),
    ("Tahu rebus", "lauk", 100, 80, 8, 1.9, 4.8, 0.3, 2500, ["kedelai"], True),
    ("Udang rebus", "lauk", 100, 99, 24, 0.2, 0.3, 0, 12000, ["udang"], False),
    ("Daging sapi semur", "lauk", 100, 250, 26, 0, 15, 0, 15000, ["kedelai"], False),
    ("Gado-gado", "lauk", 200, 137, 6, 12, 7.5, 3.5, 10000, ["kacang"], True),
    ("Bayam rebus", "sayur", 100, 23, 2.9, 3.6, 0.4, 2.2, 3000, [], True),
    ("Brokoli kukus", "sayur", 100, 35, 2.4, 7, 0.4, 3.3, 4000, [], True),
    ("Wortel rebus", "sayur", 100, 35, 0.8, 8, 0.2, 3.0, 2500, [], True),
    ("Kangkung tumis", "sayur", 100, 60, 3, 5, 3.5, 2.1, 3000, [], True),
    ("Sawi hijau rebus", "sayur", 100, 22, 2.2, 3.9, 0.3, 1.7, 2500, [], True),
    ("Pisang", "buah", 100, 89, 1.1, 23, 0.3, 2.6, 2500, [], True),
    ("Apel", "buah", 150, 52, 0.3, 14, 0.2, 2.4, 4000, [], True),
    ("Jeruk", "buah", 130, 47, 0.9, 12, 0.1, 2.4, 3000, [], True),
    ("Pepaya", "buah", 150, 43, 0.5, 11, 0.3, 1.7, 3000, [], True),
    ("Semangka", "buah", 150, 30, 0.6, 7.6, 0.2, 0.4, 3000, [], True),
    ("Alpukat", "buah", 100, 160, 2, 9, 15, 6.7, 6000, [], True),
    ("Susu sapi", "minuman", 200, 61, 3.2, 4.8, 3.3, 0, 5000, ["susu"], True),
    ("Yogurt plain", "minuman", 150, 61, 3.5, 4.7, 3.3, 0, 6000, ["susu"], True),
    ("Susu kedelai", "minuman", 200, 54, 3.3, 6, 1.8, 0.6, 4000, ["kedelai"], True),
    ("Kacang tanah rebus", "camilan", 30, 567, 26, 16, 49, 8.5, 3000, ["kacang"], True),
]
KEYS = ["nama", "kategori", "porsi_g", "kal", "protein", "karbo", "lemak", "serat", "harga", "alergen", "vegetarian"]
FOODS = []
for i, row in enumerate(RAW, start=1):
    d = dict(zip(KEYS, row))
    d["id"] = i
    FOODS.append(d)
FOOD_BY_ID = {f["id"]: f for f in FOODS}

ALERGEN_TAGS = ["kacang", "telur", "susu", "ikan", "udang", "gluten", "kedelai"]
ALIAS = {
    "seafood": ["ikan", "udang"], "gandum": ["gluten"], "terigu": ["gluten"],
    "laktosa": ["susu"], "kacang tanah": ["kacang"], "soya": ["kedelai"],
}


# ---------------------------------------------------------------------------
# FUNGSI PERHITUNGAN
# ---------------------------------------------------------------------------
def parse_alergi(text):
    """'kacang, seafood, jamur' -> (set tag alergen, daftar kata bebas)."""
    tags, free = set(), []
    for t in (text or "").lower().split(","):
        t = t.strip()
        if not t:
            continue
        if t in ALERGEN_TAGS:
            tags.add(t)
        elif t in ALIAS:
            tags.update(ALIAS[t])
        else:
            free.append(t)
    return tags, free


def aman(food, tags, free):
    if tags & set(food["alergen"]):
        return False
    return not any(w in food["nama"].lower() for w in free)


def nutrisi(food, gram):
    f = gram / 100
    return {
        "kal": round(food["kal"] * f),
        "protein": round(food["protein"] * f, 1),
        "karbo": round(food["karbo"] * f, 1),
        "lemak": round(food["lemak"] * f, 1),
        "serat": round(food["serat"] * f, 1),
        "harga": int(round(food["harga"] * gram / food["porsi_g"] / 100.0) * 100),
    }


def jumlahkan(items):
    total = {"kal": 0, "protein": 0.0, "karbo": 0.0, "lemak": 0.0, "serat": 0.0, "harga": 0}
    for it in items:
        for k in total:
            total[k] += it[k]
    for k in ("protein", "karbo", "lemak", "serat"):
        total[k] = round(total[k], 1)
    return total


def bmi_info(berat, tinggi_cm, usia, jk, aktivitas, tujuan=None):
    m = tinggi_cm / 100
    bmi = berat / (m * m)
    # Kategori BMI menurut Kemenkes RI
    if bmi < 17:
        kat = "Kurus (berat)"
    elif bmi < 18.5:
        kat = "Kurus (ringan)"
    elif bmi <= 25:
        kat = "Normal"
    elif bmi <= 27:
        kat = "Gemuk (ringan)"
    else:
        kat = "Obesitas"
    # BMR Mifflin-St Jeor
    bmr = 10 * berat + 6.25 * tinggi_cm - 5 * usia + (5 if jk == "L" else -161)
    faktor = {"sedikit": 1.2, "ringan": 1.375, "sedang": 1.55, "berat": 1.725}.get(aktivitas, 1.375)
    tdee = bmr * faktor
    if tujuan not in ("turun", "jaga", "naik"):  # tujuan otomatis dari BMI
        tujuan = "naik" if bmi < 18.5 else ("turun" if bmi > 25 else "jaga")
    target = tdee + {"turun": -500, "jaga": 0, "naik": 300}.get(tujuan, 0)
    target = max(target, 1500 if jk == "L" else 1200)
    return {
        "bmi": round(bmi, 1), "kategori": kat, "bmr": round(bmr), "tdee": round(tdee),
        "target_kalori": round(target / 10) * 10,
        "tujuan": tujuan,
        "makro": {"protein": round(target * 0.20 / 4), "karbo": round(target * 0.50 / 4),
                  "lemak": round(target * 0.30 / 9)},
        "berat_ideal": [round(18.5 * m * m, 1), round(25 * m * m, 1)],
    }


MEALS = [
    ("Sarapan", 0.25, 0.22, [("karbo",), ("lauk",), ("buah",)]),
    ("Makan siang", 0.35, 0.35, [("karbo",), ("lauk",), ("sayur",)]),
    ("Makan malam", 0.30, 0.33, [("karbo",), ("lauk",), ("sayur",)]),
    ("Camilan", 0.10, 0.10, [("buah",), ("minuman", "camilan")]),
]
PORSI = [0.75, 1.0, 1.25, 1.5]


def susun_menu(kalori, anggaran, vegetarian, disukai, tags, free):
    pool = [f for f in FOODS if aman(f, tags, free) and (f["vegetarian"] or not vegetarian)]
    dipakai, hasil, catatan = set(), [], []
    for nama, share_kal, share_rp, peran in MEALS:
        tkal = kalori * share_kal
        trp = anggaran * share_rp if anggaran else None
        kolam = [[f for f in pool if f["kategori"] in cats] for cats in peran]
        kolam = [k for k in kolam if k]
        if not kolam:
            catatan.append(f"{nama}: tidak ada makanan yang aman dengan filter Anda.")
            continue
        terbaik, skor_min = None, 1e9
        for _ in range(500):
            pilih = []
            for k in kolam:
                f = random.choice(k)
                mult = random.choice(PORSI) if f["kategori"] in ("karbo", "lauk") else 1.0
                pilih.append((f, round(f["porsi_g"] * mult)))
            items = [{**nutrisi(f, g), "id": f["id"], "nama": f["nama"], "gram": g} for f, g in pilih]
            t = jumlahkan(items)
            min_prot = 0.18 * t["kal"] / 4 if t["kal"] else 1
            skor = (
                2 * abs(t["kal"] - tkal) / tkal
                + (3 * max(0, t["harga"] - trp) / max(trp, 1) if trp else 0)
                + max(0, min_prot - t["protein"]) / max(min_prot, 1)
                - 0.15 * sum(1 for f, _ in pilih if f["id"] in disukai)
                + 0.1 * sum(1 for f, _ in pilih if f["id"] in dipakai)
            )
            if skor < skor_min:
                skor_min, terbaik = skor, (items, t)
        items, t = terbaik
        dipakai.update(i["id"] for i in items)
        hasil.append({"waktu": nama, "items": items, "total": t, "target_kal": round(tkal)})
    total = jumlahkan([m["total"] for m in hasil])
    if anggaran and total["harga"] > anggaran:
        catatan.append(
            f"Menu melebihi anggaran sekitar Rp{total['harga'] - anggaran:,}. "
            "Naikkan anggaran atau kurangi target kalori.".replace(",", ".")
        )
    return {"menu": hasil, "total": total, "catatan": catatan}


# ---------------------------------------------------------------------------
# CATATAN HARIAN (disimpan di log_harian.json)
# ---------------------------------------------------------------------------
def baca_log():
    if LOG_FILE.exists():
        try:
            return json.loads(LOG_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []
    return []


def tulis_log(data):
    try:
        LOG_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass  # filesystem tidak bisa ditulis; abaikan agar server tidak crash