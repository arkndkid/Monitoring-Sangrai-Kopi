"""Fungsi bersama: baseline warna, validasi data, dan akses database SQLite."""
import os
import sqlite3
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "kopi.db")
DB_PATH = "kopi.db"
NAMA_SANGRAI = ["Light", "Medium", "Dark"]
NAMA_KELAS = {"Light": "Lemah", "Medium": "Sedang", "Dark": "Kuat"}

# Batas baseline warna (L*), nilai awal dari literatur
BATAS_L_TERANG = 27.5
BATAS_L_GELAP = 24.0

SENSOR_GAS = ["mq2", "mq3", "mq135", "mq7"]
KOLOM_IDX = ["idx_" + s for s in SENSOR_GAS]
FITUR_WARNA = ["r", "g", "b"]


def baseline_warna(est_l):
    """Baseline: klasifikasi hanya dari estimasi L* memakai batas literatur."""
    if est_l > BATAS_L_TERANG:
        return "Light"
    if est_l >= BATAS_L_GELAP:
        return "Medium"
    return "Dark"


def _angka(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def validasi(pesan):
    """Mengembalikan (True, '') jika pesan sensor valid, atau (False, alasan)."""
    if not isinstance(pesan, dict):
        return False, "pesan bukan objek JSON"
    batas = {"fr": (0, 1e6), "fg": (0, 1e6), "fb": (0, 1e6),
             "r": (0, 255), "g": (0, 255), "b": (0, 255), "est_l": (0, 100)}
    for kunci, (bawah, atas) in batas.items():
        v = _angka(pesan.get(kunci))
        if v is None:
            return False, f"field {kunci} hilang atau bukan angka"
        if not bawah <= v <= atas:
            return False, f"nilai {kunci} di luar rentang {bawah}-{atas}"
    for kelompok, (bawah, atas) in {"gas": (0, 5200), "idx": (0, 1000)}.items():
        d = pesan.get(kelompok)
        if not isinstance(d, dict) or "mq2" not in d:
            return False, f"field {kelompok} tidak memuat mq2"
        for nama, nilai in d.items():
            v = _angka(nilai)
            if v is None or not bawah <= v <= atas:
                return False, f"{kelompok}.{nama} tidak valid"
    return True, ""


def ratakan(pesan):
    """Mengubah pesan sensor (bersarang) menjadi satu baris datar untuk database."""
    rek = {k: float(pesan[k]) for k in ("fr", "fg", "fb", "r", "g", "b", "est_l")}
    rek["perangkat"] = pesan.get("dev", "tidak-diketahui")
    rek["kelas_edge"] = pesan.get("kelas")
    for s in SENSOR_GAS:
        rek["idx_" + s] = _angka(pesan["idx"].get(s))
    rek["gas_mq2_mv"] = _angka(pesan["gas"].get("mq2"))
    rek["dasar_mq2_mv"] = _angka((pesan.get("dasar") or {}).get("mq2"))
    rek["suhu"] = _angka(pesan.get("suhu"))
    rek["rh"] = _angka(pesan.get("rh"))
    return rek


def sekarang_utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sambung(db_path=DB_PATH):
    con = sqlite3.connect(db_path, timeout=10)
    con.execute("PRAGMA journal_mode=WAL")
    return con


def init_db(db_path=DB_PATH):
    con = sambung(db_path)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS pengukuran (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        waktu TEXT NOT NULL,
        ts INTEGER DEFAULT 0,
        perangkat TEXT,
        fr REAL, fg REAL, fb REAL,
        r REAL NOT NULL, g REAL NOT NULL, b REAL NOT NULL,
        est_l REAL NOT NULL,
        gas_mq2_mv REAL, dasar_mq2_mv REAL,
        idx_mq2 REAL, idx_mq3 REAL, idx_mq135 REAL, idx_mq7 REAL,
        suhu REAL, rh REAL,
        kelas_edge TEXT,
        kelas_baseline TEXT,
        kelas_ml TEXT,
        prob_ml REAL,
        label TEXT,
        batch TEXT
    );
    CREATE UNIQUE INDEX IF NOT EXISTS idx_unik ON pengukuran(perangkat, ts) WHERE ts > 0;
    CREATE TABLE IF NOT EXISTS log_sistem (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        waktu TEXT NOT NULL,
        tingkat TEXT NOT NULL,
        pesan TEXT NOT NULL
    );
    """)
    con.commit()
    con.close()


def catat_log(tingkat, pesan, db_path=DB_PATH):
    con = sambung(db_path)
    con.execute("INSERT INTO log_sistem (waktu, tingkat, pesan) VALUES (?, ?, ?)",
                (sekarang_utc(), tingkat, pesan))
    con.commit()
    con.close()
