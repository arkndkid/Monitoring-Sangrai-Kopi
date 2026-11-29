"""Penerima data: MQTT -> validasi -> prediksi ML -> database SQLite.

Contoh:
  python ingest.py --broker localhost --topik ipb/kopi/ukuran
  python ingest.py --label Medium --batch B2     (mode pengumpulan data berlabel)
"""
import argparse
import json
import os
from datetime import datetime, timezone

import joblib
import pandas as pd
import paho.mqtt.client as mqtt

from common import (NAMA_SANGRAI, baseline_warna, catat_log, init_db, ratakan,
                    sambung, sekarang_utc, validasi)

FITUR_DEFAULT = ["r", "g", "b"]


def muat_model(path, db_path):
    """Memuat model dan daftar fitur terpilih dari metrik.json di folder yang sama."""
    if not os.path.exists(path):
        print("Model belum ada, prediksi ML dilewati (hanya baseline warna).")
        catat_log("PERINGATAN", "model ML tidak ditemukan, hanya baseline yang dipakai", db_path)
        return None, FITUR_DEFAULT
    fitur = FITUR_DEFAULT
    metrik = os.path.join(os.path.dirname(path), "metrik.json")
    if os.path.exists(metrik):
        with open(metrik, encoding="utf-8") as f:
            fitur = json.load(f).get("fitur_terpilih", FITUR_DEFAULT)
    print(f"Model dimuat: {path} | fitur: {fitur}")
    return joblib.load(path), fitur


def waktu_dari_ts(ts):
    """Memakai waktu perangkat jika masuk akal, jika tidak memakai waktu server."""
    try:
        ts = int(ts)
        if ts > 1_700_000_000:   # setelah tahun 2023, tanda NTP perangkat berhasil
            return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(timespec="seconds"), ts
    except (TypeError, ValueError):
        pass
    return sekarang_utc(), 0


def prediksi(model, fitur, rek, db_path):
    if model is None:
        return None, None
    if any(rek.get(f) is None for f in fitur):
        catat_log("PERINGATAN", f"fitur model tidak lengkap: {fitur}", db_path)
        return None, None
    x = pd.DataFrame([[rek[f] for f in fitur]], columns=fitur)
    kelas = str(model.predict(x)[0])
    prob = float(model.predict_proba(x).max()) if hasattr(model, "predict_proba") else None
    return kelas, prob


def simpan(pesan, model, fitur, label, batch, db_path):
    ok, alasan = validasi(pesan)
    if not ok:
        catat_log("GALAT", f"data ditolak: {alasan} | {str(pesan)[:120]}", db_path)
        print("Data ditolak:", alasan)
        return

    rek = ratakan(pesan)
    rek["waktu"], rek["ts"] = waktu_dari_ts(pesan.get("ts", 0))
    rek["kelas_baseline"] = baseline_warna(rek["est_l"])
    rek["kelas_ml"], rek["prob_ml"] = prediksi(model, fitur, rek, db_path)
    rek["label"], rek["batch"] = label, batch

    kolom = list(rek)
    con = sambung(db_path)
    cur = con.execute(
        f"INSERT OR IGNORE INTO pengukuran ({','.join(kolom)}) VALUES ({','.join(':' + k for k in kolom)})",
        rek)
    con.commit()
    con.close()
    status = "disimpan" if cur.rowcount else "duplikat diabaikan"
    print(f"[{rek['waktu']}] L*={rek['est_l']:.1f} RGB=({rek['r']:.0f},{rek['g']:.0f},{rek['b']:.0f}) "
          f"MQ-2={rek['idx_mq2']} baseline={rek['kelas_baseline']} ML={rek['kelas_ml']} ({status})")


def buat_klien():
    try:   # paho-mqtt 2.x
        return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                           client_id="ingest-kopi", clean_session=False)
    except AttributeError:   # paho-mqtt 1.x
        return mqtt.Client(client_id="ingest-kopi", clean_session=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker", default="broker.hivemq.com")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--topik", default="ipb/kopi/ukuran")
    ap.add_argument("--db", default="kopi.db")
    ap.add_argument("--model", default="model/model_kopi.joblib")
    ap.add_argument("--label", choices=NAMA_SANGRAI, default=None,
                    help="label aktual (mode pengumpulan data pelatihan)")
    ap.add_argument("--batch", default=None, help="kode batch/asal sampel kopi")
    a = ap.parse_args()

    init_db(a.db)
    model, fitur = muat_model(a.model, a.db)
    klien = buat_klien()

    def on_connect(c, userdata, flags, *args):
        print("Terhubung ke broker, berlangganan:", a.topik)
        c.subscribe(a.topik, qos=1)

    def on_message(c, userdata, msg):
        try:
            pesan = json.loads(msg.payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            catat_log("GALAT", f"JSON tidak valid: {msg.payload[:80]!r}", a.db)
            print("JSON tidak valid, diabaikan")
            return
        simpan(pesan, model, fitur, a.label, a.batch, a.db)

    klien.on_connect = on_connect
    klien.on_message = on_message
    klien.reconnect_delay_set(min_delay=1, max_delay=30)
    klien.connect_async(a.broker, a.port, keepalive=60)
    klien.loop_forever(retry_first_connection=True)


if __name__ == "__main__":
    main()
