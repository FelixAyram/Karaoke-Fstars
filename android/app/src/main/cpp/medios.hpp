// Leer, escribir y cambiar el tono de audio.
#pragma once
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <functional>
#include <string>
#include <vector>

// Cambia la frecuencia de muestreo de estéreo, de a tramos (sinc con ventana)
class Remuestreo {
    static constexpr int FA = 256;
    double paso, pos;
    int hw;
    std::vector<float> tabla, cola;
public:
    Remuestreo(int de, int a) : paso((double)de / a) {
        double fc = std::min(1.0, 1 / paso) * .95;
        hw = (int)ceil(24 / fc);
        int n = 2 * hw;
        tabla.resize((size_t)(FA + 1) * n);
        for (int f = 0; f <= FA; f++) {
            double s = 0;
            float *t = &tabla[(size_t)f * n];
            for (int j = 0; j < n; j++) {
                double x = j - hw + 1 - (double)f / FA, c = x * 3.14159265358979 * fc, w = cos(3.14159265358979 * x / (2 * hw));
                t[j] = fabs(x) >= hw ? 0 : (float)((c == 0 ? 1 : sin(c) / c) * w * w);
                s += t[j];
            }
            for (int j = 0; j < n; j++) t[j] = (float)(t[j] / s);
        }
        cola.assign((size_t)hw * 2, 0);
        pos = hw;
    }
    void pasar(const float *x, size_t n, std::vector<float> &o) {
        o.clear();
        cola.insert(cola.end(), x, x + n * 2);
        const int m = 2 * hw;
        size_t tot = cola.size() / 2;
        while (pos + hw + 1 < tot) {
            size_t i = (size_t)pos;
            double f = (pos - i) * FA;
            int k = (int)f;
            float u = (float)(f - k), l = 0, r = 0;
            const float *a = &tabla[(size_t)k * m], *b = a + m, *z = &cola[(i - hw + 1) * 2];
            for (int j = 0; j < m; j++) { float c = a[j] + u * (b[j] - a[j]); l += c * z[2 * j]; r += c * z[2 * j + 1]; }
            o.push_back(l); o.push_back(r);
            pos += paso;
        }
        size_t q = (size_t)pos > (size_t)hw ? (size_t)pos - hw : 0;
        cola.erase(cola.begin(), cola.begin() + q * 2);
        pos -= q;
    }
    void fin(std::vector<float> &o) { std::vector<float> z((size_t)(hw + 2) * 2, 0.f); pasar(z.data(), hw + 2, o); }
};

// Decodifica a float estéreo de 48 kHz (y 16 kHz si se pide). Vacío = salió bien
std::string decodificar(const char *src, const char *d48, const char *d16);
// Escribe estéreo de 48 kHz: .m4a en Android, .wav en la PC. pide(buf, n) llena n cuadros y devuelve cuántos dio
std::string codificar(const char *dst, const std::function<int(float *, int)> &pide);
