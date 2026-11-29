import argparse
import json
import os
import sqlite3

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (ConfusionMatrixDisplay, accuracy_score,
                             classification_report, confusion_matrix,
                             precision_recall_fscore_support)
from sklearn.model_selection import (StratifiedGroupKFold, StratifiedKFold,
                                     cross_val_predict)
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

from common import KOLOM_IDX, NAMA_SANGRAI, baseline_warna

SEED = 42
AMBANG_SELISIH = 0.05   # kenaikan F1-score makro minimal agar MQ-2 dipakai sebagai fitur


def muat_data(a):
    if a.csv:
        df = pd.read_csv(a.csv)
    else:
        con = sqlite3.connect(a.db)
        df = pd.read_sql_query(
            "SELECT batch, label, fr, fg, fb, r, g, b, est_l, idx_mq2, idx_mq3, idx_mq135, "
            "idx_mq7, suhu, rh FROM pengukuran WHERE label IS NOT NULL", con)
        con.close()
    wajib = {"label", "r", "g", "b", "est_l", "idx_mq2"}
    if not wajib.issubset(df.columns):
        raise SystemExit(f"Kolom wajib tidak lengkap: {wajib - set(df.columns)}")
    df = df.dropna(subset=list(wajib))
    df = df[df["label"].isin(NAMA_SANGRAI)]
    jumlah = df["label"].value_counts()
    print("Jumlah data per kelas:\n", jumlah.to_string())
    if len(jumlah) < 3 or jumlah.min() < 10:
        raise SystemExit("Data belum cukup: setiap kelas perlu minimal 10 pengukuran.")
    return df.reset_index(drop=True)


def susun_set_fitur(df):
    sets = {"Warna saja": ["r", "g", "b"],
            "MQ-2 saja": ["idx_mq2"],
            "Warna + MQ-2": ["r", "g", "b", "idx_mq2"]}
    ekstra = [k for k in ("idx_mq3", "idx_mq135", "idx_mq7")
              if k in df.columns and df[k].notna().all()]
    if ekstra:
        gas = ["idx_mq2"] + ekstra
        sets["Kombinasi gas saja"] = gas
        sets["Warna + kombinasi gas"] = ["r", "g", "b"] + gas
    return sets


def pilih_validasi(df):
    """Validasi silang per batch jika batch memadai, agar tidak terlalu optimistis."""
    if "batch" in df.columns and df["batch"].notna().all():
        if df.groupby("label")["batch"].nunique().min() >= 3:
            cv = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=SEED)
            return cv, df["batch"], "StratifiedGroupKFold (3 lipatan, dipisah per batch)"
    cv = StratifiedKFold(n_splits=min(5, int(df["label"].value_counts().min())),
                         shuffle=True, random_state=SEED)
    return cv, None, f"StratifiedKFold ({cv.n_splits} lipatan)"


def daftar_model():
    return {
        "KNN (k=5)": make_pipeline(StandardScaler(), KNeighborsClassifier(n_neighbors=5)),
        "Regresi Logistik": make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)),
        "Decision Tree (depth 3)": DecisionTreeClassifier(max_depth=3, random_state=SEED),
        "Random Forest (100 pohon)": RandomForestClassifier(n_estimators=100, random_state=SEED),
    }


def metrik(y, yp):
    p, r, f, _ = precision_recall_fscore_support(
        y, yp, labels=NAMA_SANGRAI, average="macro", zero_division=0)
    return {"akurasi": accuracy_score(y, yp), "presisi_makro": p,
            "recall_makro": r, "f1_makro": f}


def simpan_cm(y, yp, judul, path):
    cm = confusion_matrix(y, yp, labels=NAMA_SANGRAI)
    fig, ax = plt.subplots(figsize=(5, 4.5))
    ConfusionMatrixDisplay(cm, display_labels=NAMA_SANGRAI).plot(ax=ax, cmap="Blues", colorbar=False)
    ax.set_title(judul)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return cm.tolist()


def simpan_ablasi(f1_set, f1_base, path):
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar(list(f1_set), list(f1_set.values()), color="#9C6B3E")
    ax.axhline(f1_base, color="black", linestyle="--", label="Baseline warna (L* literatur)")
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("F1-score makro (model terbaik per set)")
    ax.set_title("Kontribusi sensor terhadap klasifikasi")
    ax.legend()
    plt.setp(ax.get_xticklabels(), rotation=20, ha="right")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="kopi.db")
    ap.add_argument("--csv", default=None)
    ap.add_argument("--keluaran", default="model")
    a = ap.parse_args()
    os.makedirs(a.keluaran, exist_ok=True)

    df = muat_data(a)
    y = df["label"]
    cv, groups, skema = pilih_validasi(df)
    print("Skema validasi:", skema)
    sets = susun_set_fitur(df)

    # Baseline: batas L* literatur, tidak memerlukan pelatihan
    yp_base = [baseline_warna(v) for v in df["est_l"]]
    hasil_base = metrik(y, yp_base)

    hasil, prediksi = {}, {}
    for nama_set, fitur in sets.items():
        for nama_model, model in daftar_model().items():
            yp = cross_val_predict(model, df[fitur], y, cv=cv, groups=groups)
            hasil[(nama_set, nama_model)] = metrik(y, yp)
            prediksi[(nama_set, nama_model)] = yp

    tabel = pd.DataFrame(hasil).T.round(4)
    tabel.index.names = ["set_fitur", "model"]
    print("\nBaseline warna (L* literatur):", {k: round(v, 4) for k, v in hasil_base.items()})
    print("\nPerbandingan (prediksi di luar lipatan):\n", tabel.to_string())
    tabel.to_csv(os.path.join(a.keluaran, "perbandingan_model.csv"))

    # Model terbaik per set fitur
    model_terbaik = {s: max(daftar_model(), key=lambda m: hasil[(s, m)]["f1_makro"]) for s in sets}
    f1_set = {s: hasil[(s, model_terbaik[s])]["f1_makro"] for s in sets}
    simpan_ablasi(f1_set, hasil_base["f1_makro"], os.path.join(a.keluaran, "ablasi_f1.png"))

    # Peran MQ-2 ditentukan dari data
    selisih_mq2 = f1_set["Warna + MQ-2"] - f1_set["Warna saja"]
    peran = ("fitur klasifikasi" if selisih_mq2 >= AMBANG_SELISIH
             else "pelengkap (deteksi anomali gas)")
    kandidat = [s for s in sets if s.startswith("Warna") and s != "Warna saja"]
    set_gas_terbaik = max(kandidat, key=f1_set.get)
    set_terpilih = (set_gas_terbaik if f1_set[set_gas_terbaik] - f1_set["Warna saja"] >= AMBANG_SELISIH
                    else "Warna saja")
    fitur_terpilih = sets[set_terpilih]
    model_terpilih = model_terbaik[set_terpilih]
    print(f"\nSelisih F1 (Warna + MQ-2) - (Warna saja) = {selisih_mq2:+.4f} -> peran MQ-2: {peran}")
    print(f"Model dipakai: {model_terpilih} dengan fitur {fitur_terpilih} ({set_terpilih})")

    yp_final = prediksi[(set_terpilih, model_terpilih)]
    laporan = classification_report(y, yp_final, labels=NAMA_SANGRAI, output_dict=True, zero_division=0)
    print(classification_report(y, yp_final, labels=NAMA_SANGRAI, zero_division=0))
    cm_model = simpan_cm(y, yp_final, f"Model: {model_terpilih}", os.path.join(a.keluaran, "cm_model.png"))
    simpan_cm(y, yp_base, "Baseline warna (L* literatur)", os.path.join(a.keluaran, "cm_baseline.png"))

    # Batas anomali gas (rata-rata + 3 simpangan baku) dari data pelatihan
    anomali = {}
    for kol in KOLOM_IDX:
        if kol in df.columns and df[kol].notna().all():
            rata, sd = float(df[kol].mean()), float(df[kol].std(ddof=1))
            anomali[kol] = {"rata": rata, "sd": sd, "batas": rata + 3 * sd}

    final = daftar_model()[model_terpilih].fit(df[fitur_terpilih], y)
    joblib.dump(final, os.path.join(a.keluaran, "model_kopi.joblib"))

    with open(os.path.join(a.keluaran, "metrik.json"), "w", encoding="utf-8") as f:
        json.dump({
            "jumlah_data": int(len(df)),
            "jumlah_per_kelas": {k: int(v) for k, v in y.value_counts().items()},
            "skema_validasi": skema,
            "baseline_warna": hasil_base,
            "set_fitur": sets,
            "model_terbaik_per_set": model_terbaik,
            "f1_makro_per_set": f1_set,
            "perbandingan": {f"{s} | {m}": v for (s, m), v in hasil.items()},
            "ambang_selisih_f1": AMBANG_SELISIH,
            "selisih_f1_mq2": selisih_mq2,
            "peran_mq2": peran,
            "set_terpilih": set_terpilih,
            "fitur_terpilih": fitur_terpilih,
            "model_terpilih": model_terpilih,
            "laporan_kelas": laporan,
            "matriks_konfusi": cm_model,
            "label_matriks": NAMA_SANGRAI,
            "batas_anomali": anomali,
        }, f, indent=2, ensure_ascii=False)
    print("Tersimpan di folder:", a.keluaran)


if __name__ == "__main__":
    main()
