"""Driver sederhana sensor warna TCS3200: keluaran berupa frekuensi per filter warna."""
import time
from machine import Pin, time_pulse_us

_FILTER = {"r": (0, 0), "b": (0, 1), "c": (1, 0), "g": (1, 1)}   # (S2, S3)
_SKALA = {100: (1, 1), 20: (1, 0), 2: (0, 1)}                     # (S0, S1)


class TCS3200:
    def __init__(self, s0, s1, s2, s3, out, skala=20):
        self.s0 = Pin(s0, Pin.OUT)
        self.s1 = Pin(s1, Pin.OUT)
        self.s2 = Pin(s2, Pin.OUT)
        self.s3 = Pin(s3, Pin.OUT)
        self.out = Pin(out, Pin.IN)
        a, b = _SKALA[skala]
        self.s0.value(a)
        self.s1.value(b)

    def frekuensi(self, warna, n=10):
        """Frekuensi rata-rata (Hz) untuk filter 'r', 'g', 'b', atau 'c'. 0 bila tidak terbaca."""
        a, b = _FILTER[warna]
        self.s2.value(a)
        self.s3.value(b)
        time.sleep_ms(60)
        total, ok = 0, 0
        for _ in range(n):
            rendah = time_pulse_us(self.out, 0, 100000)
            tinggi = time_pulse_us(self.out, 1, 100000)
            if rendah > 0 and tinggi > 0:
                total += rendah + tinggi
                ok += 1
        return 1000000.0 / (total / ok) if ok else 0.0

    def baca_rgb_hz(self, n=10):
        return (self.frekuensi("r", n), self.frekuensi("g", n), self.frekuensi("b", n))
