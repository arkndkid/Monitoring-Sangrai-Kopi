"""Firmware ESP32 (MicroPython): akuisisi TCS3200 dan sensor gas, komputasi edge, kirim MQTT.

Alur: pemanasan -> nilai dasar gas -> tunggu tombol -> ukur -> hitung fitur ->
      kirim MQTT (QoS 1) atau simpan ke buffer bila jaringan gagal.
"""
import json
import os
import time

import network
import ntptime
from machine import ADC, Pin
from umqtt.simple import MQTTClient

import config as cfg
from tcs3200 import TCS3200

EPOCH_2000 = 946684800   # MicroPython ESP32 memakai epoch 2000-01-01

tcs = TCS3200(cfg.PIN_S0, cfg.PIN_S1, cfg.PIN_S2, cfg.PIN_S3, cfg.PIN_OUT_WARNA, cfg.SKALA_FREKUENSI)
adc_gas = {}
for nama, (pin, _faktor) in cfg.SENSOR_GAS.items():
    a = ADC(Pin(pin))
    a.atten(ADC.ATTN_11DB)
    adc_gas[nama] = a
tombol = Pin(cfg.PIN_TOMBOL, Pin.IN, Pin.PULL_UP)
led = Pin(cfg.PIN_LED, Pin.OUT)
wlan = network.WLAN(network.STA_IF)

klien = None
waktu_valid = False
dasar_gas = {}


# ---------- Akuisisi sensor gas ----------
def baca_gas_mv(nama, n=20):
    """Rata-rata n pembacaan (mV), dipulihkan ke tegangan sensor sebelum pembagi tegangan."""
    total = 0
    for _ in range(n):
        try:
            total += adc_gas[nama].read_uv() / 1000
        except AttributeError:               # firmware lama tanpa read_uv
            total += adc_gas[nama].read() * 3300 / 4095
        time.sleep_ms(10)
    return total / n * cfg.SENSOR_GAS[nama][1]


def ambil_dasar():
    for nama in cfg.SENSOR_GAS:
        dasar_gas[nama] = max(50.0, baca_gas_mv(nama))
    print("Nilai dasar gas (mV):", {k: round(v) for k, v in dasar_gas.items()})


def baca_dht22():
    if not cfg.PAKAI_DHT22:
        return None, None
    try:
        import dht
        d = dht.DHT22(Pin(cfg.PIN_DHT22))
        d.measure()
        return d.temperature(), d.humidity()
    except (OSError, ImportError):
        return None, None


# ---------- Komputasi edge: warna ----------
def normalisasi(f, f_hitam, f_putih):
    """Pantulan relatif 0..1 dari frekuensi, dengan acuan hitam dan putih."""
    if f_putih <= f_hitam:
        return 0.0
    return max(0.0, min(1.0, (f - f_hitam) / (f_putih - f_hitam)))


def estimasi_l(r, g, b):
    """L* CIE dari pantulan relatif (r, g, b dalam 0..1) lewat luminansi relatif Y."""
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    l = 116.0 * (y ** (1.0 / 3.0)) - 16.0 if y > 0.008856 else 903.3 * y
    return max(0.0, min(100.0, l))


def kelas_warna(l):
    if l > cfg.BATAS_L_TERANG:
        return "Light"
    return "Medium" if l >= cfg.BATAS_L_GELAP else "Dark"


# ---------- Jaringan ----------
def hubungkan_wifi(batas=15):
    if wlan.isconnected():
        return True
    wlan.active(True)
    wlan.connect(cfg.WIFI_SSID, cfg.WIFI_PASS)
    mulai = time.time()
    while not wlan.isconnected() and time.time() - mulai < batas:
        time.sleep_ms(300)
    return wlan.isconnected()


def sinkron_waktu():
    global waktu_valid
    try:
        ntptime.settime()
        waktu_valid = True
    except OSError:
        waktu_valid = False


def sambung_mqtt():
    global klien
    try:
        klien = MQTTClient(cfg.DEVICE_ID, cfg.MQTT_SERVER, keepalive=60)
        klien.connect()
        return True
    except OSError:
        klien = None
        return False


def kirim(pesan):
    """Mengirim satu pesan (QoS 1). Mengembalikan True bila berhasil."""
    global klien
    if not hubungkan_wifi():
        return False
    if klien is None and not sambung_mqtt():
        return False
    try:
        klien.publish(cfg.MQTT_TOPIK, pesan, qos=1)
        return True
    except OSError:
        klien = None
        return False


# ---------- Buffer lokal (pemulihan saat jaringan gagal) ----------
def simpan_buffer(pesan):
    try:
        if cfg.BUFFER_FILE in os.listdir() and os.stat(cfg.BUFFER_FILE)[6] > cfg.BUFFER_MAKS_BYTE:
            print("Buffer penuh, data tidak disimpan")
            return
        with open(cfg.BUFFER_FILE, "a") as f:
            f.write(pesan + "\n")
        print("Jaringan gagal, data disimpan di buffer")
    except OSError as e:
        print("Gagal menulis buffer:", e)


def kirim_buffer():
    if cfg.BUFFER_FILE not in os.listdir():
        return
    sisa = []
    with open(cfg.BUFFER_FILE) as f:
        baris = [b.strip() for b in f if b.strip()]
    for b in baris:
        if not kirim(b):
            sisa.append(b)
    if sisa:
        with open(cfg.BUFFER_FILE, "w") as f:
            f.write("\n".join(sisa) + "\n")
    else:
        os.remove(cfg.BUFFER_FILE)
    print("Buffer: terkirim", len(baris) - len(sisa), "tersisa", len(sisa))


# ---------- Siklus pengukuran ----------
def ukur():
    led.value(1)
    time.sleep(3)
    fr, fg, fb = tcs.baca_rgb_hz(10)
    if fr == 0 or fg == 0 or fb == 0:
        print("PERINGATAN: TCS3200 tidak terbaca, periksa kabel")
    r = normalisasi(fr, cfg.F_HITAM[0], cfg.F_PUTIH[0])
    g = normalisasi(fg, cfg.F_HITAM[1], cfg.F_PUTIH[1])
    b = normalisasi(fb, cfg.F_HITAM[2], cfg.F_PUTIH[2])
    l = estimasi_l(r, g, b)

    gas, idx = {}, {}
    for nama in cfg.SENSOR_GAS:
        v = baca_gas_mv(nama)
        gas[nama] = round(v, 1)
        idx[nama] = round(v / dasar_gas[nama], 3)
        if v < 10:
            print("PERINGATAN: sensor", nama, "tidak terbaca, periksa kabel")
    suhu, rh = baca_dht22()

    kelas = kelas_warna(l)
    ts = int(time.time() + EPOCH_2000) if waktu_valid else 0
    pesan = json.dumps({"dev": cfg.DEVICE_ID, "ts": ts,
                        "fr": round(fr, 1), "fg": round(fg, 1), "fb": round(fb, 1),
                        "r": round(r * 255, 2), "g": round(g * 255, 2), "b": round(b * 255, 2),
                        "est_l": round(l, 2), "kelas": kelas,
                        "gas": gas, "dasar": {k: round(v, 1) for k, v in dasar_gas.items()},
                        "idx": idx, "suhu": suhu, "rh": rh})
    print("Hasil edge (kelas warna):", kelas, "|", pesan)
    if not kirim(pesan):
        simpan_buffer(pesan)
        for _ in range(3):                       # LED berkedip = kirim gagal
            led.value(0); time.sleep_ms(150); led.value(1); time.sleep_ms(150)
    led.value(0)


def main():
    if cfg.F_PUTIH[0] <= cfg.F_HITAM[0]:
        print("PERINGATAN: TCS3200 belum dikalibrasi (jalankan kalibrasi.py)")
    print("Pemanasan sensor...")
    hubungkan_wifi()
    sinkron_waktu()
    for sisa in range(cfg.WARMUP_DETIK, 0, -1):
        if sisa % 10 == 0:
            print("Sisa:", sisa, "detik")
        time.sleep(1)
    ambil_dasar()
    print("Siap. Tekan tombol untuk mengukur.")
    while True:
        if tombol.value() == 0:
            time.sleep_ms(30)
            if tombol.value() == 0:
                ukur()
                kirim_buffer()
                time.sleep(5)
                print("Angkat sampel. Mengambil nilai dasar baru...")
                time.sleep(5)
                ambil_dasar()
                print("Siap. Tekan tombol untuk mengukur.")
        time.sleep_ms(50)


main()
