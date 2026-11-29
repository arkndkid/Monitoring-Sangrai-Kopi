"""Jalankan di ESP32 untuk mengukur frekuensi referensi TCS3200.

1) Letakkan kertas putih di posisi sampel, tutup kotak, jalankan: import kalibrasi; kalibrasi.ukur()
   -> salin hasilnya ke F_PUTIH pada config.py
2) Kosongkan posisi sampel dan tutup rapat (atau pasang penutup hitam), ulangi
   -> salin hasilnya ke F_HITAM pada config.py
"""
import config as cfg
from tcs3200 import TCS3200


def ukur(ulang=5):
    t = TCS3200(cfg.PIN_S0, cfg.PIN_S1, cfg.PIN_S2, cfg.PIN_S3, cfg.PIN_OUT_WARNA, cfg.SKALA_FREKUENSI)
    hasil = [t.baca_rgb_hz(20) for _ in range(ulang)]
    for h in hasil:
        print("R=%.0f G=%.0f B=%.0f Hz" % h)
    rata = tuple(sum(h[i] for h in hasil) / len(hasil) for i in range(3))
    print("Rata-rata: (%.0f, %.0f, %.0f)" % rata)
    return rata
