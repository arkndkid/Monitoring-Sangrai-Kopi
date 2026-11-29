#ifndef TCS3200_H
#define TCS3200_H

#include <Arduino.h>

// Struktur data untuk menampung hasil pembacaan frekuensi RGB (Hz)
struct RGBFreq {
  float r;
  float g;
  float b;
};

class TCS3200 {
  private:
    int _s0, _s1, _s2, _s3, _out;
    int _skala;

    // Mengatur kombinasi pin S0 dan S1 berdasarkan skala frekuensi (%)
    void aturSkala(int skala) {
      if (skala == 100) {
        digitalWrite(_s0, HIGH);
        digitalWrite(_s1, HIGH);
      } else if (skala == 20) {
        digitalWrite(_s0, HIGH);
        digitalWrite(_s1, LOW);
      } else if (skala == 2) {
        digitalWrite(_s0, LOW);
        digitalWrite(_s1, HIGH);
      } else {
        // Default ke 20% jika nilai skala tidak sesuai
        digitalWrite(_s0, HIGH);
        digitalWrite(_s1, LOW);
      }
    }

    // Mengatur kombinasi pin S2 dan S3 berdasarkan filter warna
    void aturFilter(char warna) {
      switch (warna) {
        case 'r': // Merah (0, 0)
          digitalWrite(_s2, LOW);
          digitalWrite(_s3, LOW);
          break;
        case 'b': // Biru (0, 1)
          digitalWrite(_s2, LOW);
          digitalWrite(_s3, HIGH);
          break;
        case 'c': // Clear / Tanpa filter (1, 0)
          digitalWrite(_s2, HIGH);
          digitalWrite(_s3, LOW);
          break;
        case 'g': // Hijau (1, 1)
          digitalWrite(_s2, HIGH);
          digitalWrite(_s3, HIGH);
          break;
      }
    }

  public:
    // Konstruktor untuk menyimpan nomor pin dan skala frekuensi
    TCS3200(int s0, int s1, int s2, int s3, int out, int skala = 20) {
      _s0 = s0;
      _s1 = s1;
      _s2 = s2;
      _s3 = s3;
      _out = out;
      _skala = skala;
    }

    // Inisialisasi mode pin (dipanggil di dalam void setup())
    void begin() {
      pinMode(_s0, OUTPUT);
      pinMode(_s1, OUTPUT);
      pinMode(_s2, OUTPUT);
      pinMode(_s3, OUTPUT);
      pinMode(_out, INPUT);
      aturSkala(_skala);
    }

    // Membaca frekuensi rata-rata (Hz) untuk filter 'r', 'g', 'b', atau 'c'
    float frekuensi(char warna, int n = 10) {
      aturFilter(warna);
      delay(60); // Jeda stabilisasi filter (60 ms)

      unsigned long total = 0;
      int ok = 0;

      for (int i = 0; i < n; i++) {
        // Mengukur durasi pulsa LOW dan HIGH dalam mikrodetik (timeout 100.000 us)
        unsigned long rendah = pulseIn(_out, LOW, 100000);
        unsigned long tinggi = pulseIn(_out, HIGH, 100000);

        if (rendah > 0 && tinggi > 0) {
          total += (rendah + tinggi);
          ok++;
        }
      }

      if (ok > 0) {
        float rataPeriodeUs = (float)total / (float)ok;
        return 1000000.0 / rataPeriodeUs;
      }
      return 0.0;
    }

    // Membaca frekuensi untuk ketiga warna (Merah, Hijau, Biru) sekaligus
    RGBFreq baca_rgb_hz(int n = 10) {
      RGBFreq hasil;
      hasil.r = frekuensi('r', n);
      hasil.g = frekuensi('g', n);
      hasil.b = frekuensi('b', n);
      return hasil;
    }
};

#endif