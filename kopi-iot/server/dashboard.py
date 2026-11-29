import json
import os
import sqlite3

import pandas as pd
import plotly.express as px
import streamlit as st

from common import DB_PATH, NAMA_SANGRAI, init_db

METRIK_PATH = "model/metrik.json"
WARNA = {"Light": "#E0B25C", "Medium": "#9C6B3E", "Dark": "#3B2A20"}

st.set_page_config(page_title="Monitoring Sangrai Kopi", layout="wide")
st.title("Monitoring Tingkat Sangrai Kopi")
init_db(DB_PATH)


def muat_metrik():
    if os.path.exists(METRIK_PATH):
        with open(METRIK_PATH, encoding="utf-8") as f:
            return json.load(f)
    return None


with st.sidebar:
    st.header("Pengaturan")
    target = st.selectbox("Target tingkat sangrai batch ini", ["(tidak ditentukan)"] + NAMA_SANGRAI)
    ambang_prob = st.slider("Ambang keyakinan model", 0.3, 0.95, 0.6, 0.05)
    batas_offline = st.number_input("Perangkat dianggap offline setelah (detik)", 30, 3600, 300)
    jumlah = st.slider("Jumlah data riwayat ditampilkan", 20, 500, 100)
    refresh = st.selectbox("Segarkan otomatis", [5, 10, 30], index=0, format_func=lambda s: f"tiap {s} detik")


def muat(n):
    con = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query("SELECT * FROM pengukuran ORDER BY id DESC LIMIT ?", con, params=(n,))
    log = pd.read_sql_query("SELECT * FROM log_sistem ORDER BY id DESC LIMIT 10", con)
    con.close()
    if not df.empty:
        df["waktu"] = pd.to_datetime(df["waktu"], utc=True)
    return df, log


def warna_tampil(r, g, b):
    """Pantulan relatif (linear) diberi koreksi gamma agar kotak warna tampak wajar."""
    return tuple(int(255 * min(1.0, max(0.0, v / 255)) ** (1 / 2.2)) for v in (r, g, b))


@st.fragment(run_every=refresh)
def panel_langsung():
    df, log = muat(jumlah)
    metrik = muat_metrik()
    if df.empty:
        st.info("Belum ada data. Jalankan ingest.py dan tekan tombol pada alat.")
        return
    t = df.iloc[0]

    # 1. Status dan hasil terbaru
    umur = (pd.Timestamp.now(tz="UTC") - t["waktu"]).total_seconds()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Status perangkat", "Online" if umur <= batas_offline else "Offline",
              f"data terakhir {int(umur)} detik lalu")
    kelas_ml = t["kelas_ml"] if pd.notna(t["kelas_ml"]) else "-"
    prob = t["prob_ml"] if pd.notna(t["prob_ml"]) else None
    c2.metric("Prediksi model ML", kelas_ml, f"{prob*100:.0f}% yakin" if prob is not None else None)
    c3.metric("Baseline warna (L*)", t["kelas_baseline"], f"L* {t['est_l']:.1f}")
    batas_gas = ((metrik or {}).get("batas_anomali", {}).get("idx_mq2") or {}).get("batas")
    c4.metric("Indeks gas MQ-2", f"{t['idx_mq2']:.2f}",
              None if batas_gas is None else f"batas anomali {batas_gas:.2f}")
    rgb = warna_tampil(t["r"], t["g"], t["b"])
    st.markdown(f"<div style='width:120px;height:28px;border-radius:6px;background:rgb{rgb};"
                f"border:1px solid #888'></div><small>Warna sampel terukur (TCS3200)</small>",
                unsafe_allow_html=True)

    # 2. Keputusan
    anomali = batas_gas is not None and t["idx_mq2"] > batas_gas
    if kelas_ml == "-":
        st.warning("Model ML belum tersedia. Latih model dengan train_model.py.")
    elif anomali:
        st.error("Anomali gas: indeks MQ-2 di atas rentang data pelatihan. Periksa sampel (misalnya "
                 "berasap atau terkontaminasi) dan ukur ulang sebelum mengambil keputusan.")
    elif prob is not None and prob < ambang_prob:
        st.warning(f"Keyakinan model rendah ({prob*100:.0f}%). Ukur ulang sampel.")
    elif target != "(tidak ditentukan)" and kelas_ml != target:
        st.error(f"Hasil {kelas_ml} berbeda dari target {target}. Periksa profil penyangraian batch ini.")
    else:
        st.success(f"Hasil {kelas_ml} sesuai target atau tidak ada target yang ditetapkan.")

    # 3. Grafik
    riwayat = df.sort_values("waktu")
    g1, g2 = st.columns(2)
    g1.plotly_chart(px.line(riwayat, x="waktu", y="est_l", markers=True,
                            title="Estimasi kecerahan L* (TCS3200)"), use_container_width=True)
    fig_gas = px.line(riwayat, x="waktu", y="idx_mq2", markers=True,
                      title="Indeks gas MQ-2 (sampel / udara bersih)")
    if batas_gas is not None:
        fig_gas.add_hline(y=batas_gas, line_dash="dash", annotation_text="batas anomali")
    g2.plotly_chart(fig_gas, use_container_width=True)
    g3, g4 = st.columns(2)
    sebar = riwayat.dropna(subset=["kelas_ml"])
    if not sebar.empty:
        g3.plotly_chart(px.scatter(sebar, x="est_l", y="idx_mq2", color="kelas_ml",
                                   color_discrete_map=WARNA,
                                   title="Sebaran sampel: warna vs gas"), use_container_width=True)
    dist = riwayat["kelas_ml"].fillna(riwayat["kelas_baseline"]).value_counts().reset_index()
    dist.columns = ["kelas", "jumlah"]
    g4.plotly_chart(px.bar(dist, x="kelas", y="jumlah", color="kelas", color_discrete_map=WARNA,
                           title="Distribusi hasil klasifikasi"), use_container_width=True)

    st.subheader("Pengukuran terbaru")
    st.dataframe(df[["waktu", "perangkat", "r", "g", "b", "est_l", "idx_mq2",
                     "kelas_baseline", "kelas_ml", "prob_ml"]].head(20), use_container_width=True)
    if not log.empty:
        with st.expander("Log sistem (data ditolak, peringatan)"):
            st.dataframe(log, use_container_width=True)


tab1, tab2 = st.tabs(["Pemantauan", "Evaluasi model dan peran sensor"])
with tab1:
    panel_langsung()
with tab2:
    m = muat_metrik()
    if m:
        st.write(f"Data pelatihan: {m['jumlah_data']} pengukuran. Validasi: {m['skema_validasi']}.")
        st.write(f"Model dipakai: {m['model_terpilih']} dengan fitur {m['fitur_terpilih']}.")
        st.write(f"Peran MQ-2: **{m['peran_mq2']}** (selisih F1-score makro "
                 f"{m['selisih_f1_mq2']:+.3f}, ambang {m['ambang_selisih_f1']}).")
        st.write("Baseline warna (L* literatur): F1-score makro "
                 f"{m['baseline_warna']['f1_makro']:.3f}, akurasi {m['baseline_warna']['akurasi']:.3f}.")
        st.dataframe(pd.DataFrame(m["perbandingan"]).T.round(3), use_container_width=True)
        for gambar in ("model/ablasi_f1.png", "model/cm_model.png", "model/cm_baseline.png"):
            if os.path.exists(gambar):
                st.image(gambar, width=420)
    else:
        st.info("Belum ada hasil evaluasi. Jalankan train_model.py.")
