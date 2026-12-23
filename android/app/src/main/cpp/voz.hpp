// Procesamiento de voz: traducción de app/dsp.py. pruebas_movil/comparar.py verifica que den lo mismo.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

constexpr int FS = 48000, B = 256, NFFT = 512, NB = NFFT / 2 + 1, PART = 36, RING = 8192, NYIN = 1100;
enum { P_GAIN, P_MON, P_PAN, P_MUTE, P_AEC, P_SUPP, P_DEN, P_GATE, P_HPF, P_EQL, P_EQM, P_EQH, P_CTHR, P_CRAT, P_MAKE, P_DEESS,
       P_TUNE, P_TSPD, P_TMODE, P_TKEY, P_TSCALE, P_SHIFT, P_ROBOT, P_DBL, P_HARM, P_HMIX, P_REV, P_DEL, P_DRIVE, P_RADIO, P_AGC, P_FB, NP_ };
constexpr double PI = 3.14159265358979323846;

struct Tablas {
    float cr[NFFT], ci[NFFT], win[NFFT];                 // giros de cada etapa, seguidos
    int rev[NFFT];
    double dec[48];
    Tablas() {
        for (int h = 1; h < NFFT; h <<= 1)
            for (int j = 0; j < h; j++) {
                cr[h + j] = (float)cos(PI * j / h);
                ci[h + j] = (float)-sin(PI * j / h);
            }
        for (int i = 0; i < NFFT; i++) {
            int r = 0;
            for (int b = 0; b < 9; b++) r |= ((i >> b) & 1) << (8 - b);
            rev[i] = r;
            win[i] = (float)sqrt(0.5 - 0.5 * cos(2 * PI * i / NFFT));
        }
        double s = 0;
        for (int i = 0; i < 48; i++) {
            double t = (i - 23.5) * 2 * 6500 / FS, v = t == 0 ? 1 : sin(PI * t) / (PI * t);
            dec[i] = v * (0.54 - 0.46 * cos(2 * PI * i / 47));
            s += dec[i];
        }
        for (double &d : dec) d /= s;
    }
};
inline const Tablas TB;

struct Esp { float r[NFFT], i[NFFT]; };

inline void fft(const Esp &x, bool inv, Esp &o) {
    const float sg = inv ? -1.f : 1.f;
    for (int k = 0; k < NFFT; k++) { o.r[TB.rev[k]] = x.r[k]; o.i[TB.rev[k]] = x.i[k]; }
    for (int h = 1; h < NFFT; h <<= 1) {
        const float *wr = TB.cr + h, *wi = TB.ci + h;
        for (int s = 0; s < NFFT; s += 2 * h) {
            float *__restrict ar = o.r + s, *__restrict ai = o.i + s, *__restrict br = o.r + s + h, *__restrict bi = o.i + s + h;
            for (int j = 0; j < h; j++) {
                float c = wr[j], d = wi[j] * sg;
                float tr = br[j] * c - bi[j] * d, ti = br[j] * d + bi[j] * c;
                br[j] = ar[j] - tr; bi[j] = ai[j] - ti;
                ar[j] += tr; ai[j] += ti;
            }
        }
    }
    if (inv) for (int k = 0; k < NFFT; k++) { o.r[k] /= NFFT; o.i[k] /= NFFT; }
}

inline void a_tiempo(const float *r, const float *i, Esp &t, Esp &o) {
    for (int k = 0; k < NB; k++) { t.r[k] = r[k]; t.i[k] = i[k]; }
    for (int k = 1; k < NB - 1; k++) { t.r[NFFT - k] = r[k]; t.i[NFFT - k] = -i[k]; }
    fft(t, true, o);
}

inline double cubica(const float *b, int mask, double pos) {
    int64_t i = (int64_t)floor(pos);
    double f = pos - i, a = b[(i - 1) & mask], c0 = b[i & mask], c = b[(i + 1) & mask], d = b[(i + 2) & mask];
    return c0 + 0.5 * f * (c - a + f * (2 * a - 5 * c0 + 4 * c - d + f * (3 * (c0 - c) + d - a)));
}

// Nota de una ventana (solo calibración): devuelve frecuencia y claridad
inline void yin(const double *h, double thr, double *f, double *cl) {
    const int W = 560, tmin = 14, tmax = 232;
    const double *base = h + NYIN - W - tmax;
    double d[tmax + 1], e = 0, acc = 0;
    *f = *cl = 0;
    for (int i = 0; i < W; i++) e += base[tmax + i] * base[tmax + i];
    if (e / W < 1e-9) return;
    d[0] = 1;
    for (int t = 1; t <= tmax; t++) {
        double s = 0;
        for (int i = 0; i < W; i++) { double v = base[tmax + i] - base[tmax - t + i]; s += v * v; }
        acc += s;
        d[t] = s * t / (acc + 1e-15);
    }
    int best = -1;
    for (int t = tmin; t < tmax; t++)
        if (d[t] < thr) {
            while (t + 1 < tmax && d[t + 1] < d[t]) t++;
            best = t;
            break;
        }
    if (best < 0) {
        best = tmin;
        for (int t = tmin; t < tmax; t++) if (d[t] < d[best]) best = t;
        if (d[best] > 0.45) { *cl = 1 - std::min(1.0, d[best]); return; }
    }
    double a = d[best - 1], b = d[best], c = d[best + 1], den = a - 2 * b + c;
    double sh = fabs(den) > 1e-12 ? 0.5 * (a - c) / den : 0;
    sh = std::max(-0.5, std::min(0.5, sh));
    *f = (FS / 3.0) / (best + sh);
    *cl = 1 - std::min(1.0, b);
}

inline const int ESC[3][12] = {{1, 0, 1, 0, 1, 1, 0, 1, 0, 1, 0, 1}, {1, 0, 1, 1, 0, 1, 0, 1, 1, 0, 1, 0}, {1, 0, 0, 1, 0, 1, 0, 1, 0, 0, 1, 0}};

struct Voz {
    double p[NP_] = {0, .8, 0, 0, 0, .7, .25, -48, 90, 0, 1, 2, -22, 3, 5, .3, 0, .5, 0, 0, 0, 0, 0, 0, 0, 0, .22, 0, 0, 0, .8, 0};
    double st[24];
    float Xr[2][PART][NB], Xi[2][PART][NB], Wr[2][PART][NB], Wi[2][PART][NB], Pk[2][PART][NB];
    float ap[NB], prev[2][B], S[7][NB];
    int aptr, ares;
    double aEe, aEx;
    float yh[NYIN], dl[48];
    double tk[2][6];
    int tkn, tkmal;
    float rg[RING];
    double H[4][5], C[5][5], Z[5][2];
    Esp t1, t2;

    Voz() { cero(); }
    void cero() {
        memset(st, 0, sizeof st);
        st[21] = st[22] = 1;
        st[14] = RING * 4;
        memset(S, 0, sizeof S);
        for (int k = 0; k < NB; k++) { S[2][k] = 1; S[6][k] = .1f; }
        memset(yh, 0, sizeof yh);
        memset(dl, 0, sizeof dl);
        memset(tk, 0, sizeof tk);
        tkn = tkmal = 0;
        memset(rg, 0, sizeof rg);
        memset(H, 0, sizeof H);
        for (auto &h : H) { h[0] = 20; h[4] = 1; }
        memset(Z, 0, sizeof Z);
        cero_aec();
        coefs();
    }
    void cero_aec() {
        memset(Xr, 0, sizeof Xr); memset(Xi, 0, sizeof Xi);
        cero_filtro();
        memset(ap, 0, sizeof ap); memset(prev, 0, sizeof prev);
        aptr = ares = 0;
        aEe = aEx = 0;
    }
    void cero_filtro() {
        memset(Wr, 0, sizeof Wr); memset(Wi, 0, sizeof Wi);
        for (auto &a : Pk) for (auto &b : a) for (float &v : b) v = .05f;
    }

    static void pone(double *c, double b0, double b1, double b2, double a0, double a1, double a2) {
        c[0] = b0 / a0; c[1] = b1 / a0; c[2] = b2 / a0; c[3] = a1 / a0; c[4] = a2 / a0;
    }
    static void nada(double *c) { c[0] = 1; c[1] = c[2] = c[3] = c[4] = 0; }
    static void hpf(double *o, double f) {
        double w = 2 * PI * f / FS, c = cos(w), al = sin(w) / sqrt(2.0);
        pone(o, (1 + c) / 2, -(1 + c), (1 + c) / 2, 1 + al, -2 * c, 1 - al);
    }
    static void repisa(double *o, double f, double db, bool alta) {
        if (fabs(db) < .05) return nada(o);
        double A = pow(10, db / 40), w = 2 * PI * f / FS, c = cos(w), s = sin(w) / 2 * sqrt(2.0), q = 2 * sqrt(A) * s, k = alta ? -1 : 1;
        pone(o, A * ((A + 1) - k * (A - 1) * c + q), k * 2 * A * ((A - 1) - k * (A + 1) * c), A * ((A + 1) - k * (A - 1) * c - q),
             (A + 1) + k * (A - 1) * c + q, -k * 2 * ((A - 1) + k * (A + 1) * c), (A + 1) + k * (A - 1) * c - q);
    }
    static void pico(double *o, double f, double db, double q = .9) {
        if (fabs(db) < .05) return nada(o);
        double A = pow(10, db / 40), w = 2 * PI * f / FS, c = cos(w), al = sin(w) / (2 * q);
        pone(o, 1 + al * A, -2 * c, 1 - al * A, 1 + al / A, -2 * c, 1 - al / A);
    }
    void coefs() {
        hpf(C[0], 60);
        hpf(C[1], std::max(30.0, p[P_HPF]));
        repisa(C[2], 220, p[P_EQL], false);
        pico(C[3], 2800, p[P_EQM]);
        repisa(C[4], 7500, p[P_EQH], true);
    }
    void filtros(float *x, int a, int b) {
        for (int s = a; s < b; s++) {
            const double *c = C[s];
            if (c[0] == 1 && c[1] == 0 && c[3] == 0) continue;
            double z1 = Z[s][0], z2 = Z[s][1];
            for (int i = 0; i < B; i++) {
                double v = x[i], y = c[0] * v + z1;
                z1 = c[1] * v - c[3] * y + z2;
                z2 = c[2] * v - c[4] * y;
                x[i] = (float)y;
            }
            Z[s][0] = z1 + 1e-30; Z[s][1] = z2;
        }
    }

    // Cancelador de eco: Kalman por particiones en frecuencia, dos referencias
    void aec(float *x, const float *const ref[2], float *Yr, float *Yi) {
        aptr = (aptr + PART - 1) % PART;
        double pw = 0;
        for (int ch = 0; ch < 2; ch++) {
            for (int i = 0; i < B; i++) {
                float v = ref[ch][i];
                t1.r[i] = prev[ch][i];
                t1.r[B + i] = v;
                prev[ch][i] = v;
                pw += v * v;
            }
            memset(t1.i, 0, sizeof t1.i);
            fft(t1, false, t2);
            memcpy(Xr[ch][aptr], t2.r, sizeof(float) * NB);
            memcpy(Xi[ch][aptr], t2.i, sizeof(float) * NB);
        }
        memset(Yr, 0, sizeof(float) * NB); memset(Yi, 0, sizeof(float) * NB);
        for (int ch = 0; ch < 2; ch++)
            for (int m = 0; m < PART; m++) {
                int q = (aptr + m) % PART;
                const float *__restrict xr = Xr[ch][q], *__restrict xi = Xi[ch][q], *__restrict wr = Wr[ch][m], *__restrict wi = Wi[ch][m];
                float *__restrict yr = Yr, *__restrict yi = Yi;
                for (int k = 0; k < NB; k++) { yr[k] += wr[k] * xr[k] - wi[k] * xi[k]; yi[k] += wr[k] * xi[k] + wi[k] * xr[k]; }
            }
        a_tiempo(Yr, Yi, t1, t2);
        float e[B];
        double Ee = 0, Ex = 0;
        for (int i = 0; i < B; i++) { e[i] = x[i] - t2.r[B + i]; Ee += e[i] * e[i]; Ex += x[i] * x[i]; }
        aEe = .95 * aEe + .05 * Ee;
        aEx = .95 * aEx + .05 * Ex;
        if (aEe > 2 * aEx + 1e-8) {                          // empeora: volver a empezar
            cero_filtro();
            aEe = aEx;
            memset(Yr, 0, sizeof(float) * NB); memset(Yi, 0, sizeof(float) * NB);
            return;
        }
        memcpy(x, e, sizeof e);
        if (pw < 1e-8) return;
        memset(&t1, 0, sizeof t1);
        memcpy(t1.r + B, e, sizeof e);
        fft(t1, false, t2);
        float Er[NB], Ei[NB], G[NB];
        for (int k = 0; k < NB; k++) {
            Er[k] = t2.r[k]; Ei[k] = t2.i[k];
            ap[k] = .8f * ap[k] + .2f * (Er[k] * Er[k] + Ei[k] * Ei[k]);
            G[k] = ap[k] + 1e-7f;
        }
        for (int ch = 0; ch < 2; ch++)
            for (int m = 0; m < PART; m++) {
                int q = (aptr + m) % PART;
                const float *__restrict xr = Xr[ch][q], *__restrict xi = Xi[ch][q], *__restrict pk = Pk[ch][m];
                float *__restrict g = G;
                for (int k = 0; k < NB; k++) g[k] += .5f * pk[k] * (xr[k] * xr[k] + xi[k] * xi[k]);
            }
        for (int k = 0; k < NB; k++) G[k] = 1.f / G[k];
        for (int ch = 0; ch < 2; ch++)
            for (int m = 0; m < PART; m++) {
                int q = (aptr + m) % PART;
                const float *__restrict xr = Xr[ch][q], *__restrict xi = Xi[ch][q], *__restrict ig = G, *__restrict er = Er, *__restrict ei = Ei;
                float *__restrict wr = Wr[ch][m], *__restrict wi = Wi[ch][m], *__restrict pk = Pk[ch][m];
                for (int k = 0; k < NB; k++) {
                    float g = pk[k] * ig[k];
                    float a = wr[k] + g * (xr[k] * er[k] + xi[k] * ei[k]), b = wi[k] + g * (xr[k] * ei[k] - xi[k] * er[k]);
                    wr[k] = a; wi[k] = b;
                    pk[k] = .9999f * (1.f - .5f * g * (xr[k] * xr[k] + xi[k] * xi[k])) * pk[k] + .00012f * (a * a + b * b) + 1e-9f;
                }
            }
        for (int r = 0; r < 8; r++) {                        // restricción temporal, por turnos
            int j = ares;
            ares = (j + 1) % (2 * PART);
            float *wr = Wr[j / PART][j % PART], *wi = Wi[j / PART][j % PART];
            a_tiempo(wr, wi, t1, t2);
            memset(&t1, 0, sizeof t1);
            memcpy(t1.r, t2.r, sizeof(float) * B);
            fft(t1, false, t2);
            memcpy(wr, t2.r, sizeof(float) * NB); memcpy(wi, t2.i, sizeof(float) * NB);
        }
    }

    // Reduce eco residual y ruido de fondo
    void espectral(float *x, const float *Yr, const float *Yi, double supp, double den) {
        for (int i = 0; i < B; i++) {
            t1.r[i] = S[0][i] * TB.win[i];
            t1.r[B + i] = x[i] * TB.win[B + i];
            S[0][i] = x[i];
        }
        memset(t1.i, 0, sizeof t1.i);
        fft(t1, false, t2);
        float Gr[NB], Gi[NB];
        for (int k = 0; k < NB; k++) {
            float cr = t2.r[k], ci = t2.i[k];
            double pp = cr * cr + ci * ci, ps = S[4][k] = (float)(.7 * S[4][k] + .3 * pp), nf = S[3][k];
            if (ps < nf || nf == 0) nf = nf > 0 ? .8 * nf + .2 * ps : ps;
            else nf = std::min(nf * 1.0025 + 1e-13, ps);
            S[3][k] = (float)nf;
            double y2 = Yr[k] * Yr[k] + Yi[k] * Yi[k], ec = S[5][k] = (float)std::max(.75 * S[5][k], y2), g = 1;
            if (den > 0) g = std::min(g, std::max(1 - 3 * den * 2 * nf / (ps + 1e-15), 1 - .94 * den));
            if (supp > 0) {
                double r = ps / (ec + 1e-12), lk = S[6][k];
                lk = r < lk ? lk + .05 * (r - lk) : std::min(lk * 1.0015 + 1e-6, 1.0);
                S[6][k] = (float)lk;
                g = std::min(g, std::max(1 - supp * 4 * lk * ec / (ps + 1e-15), 1 - .97 * supp));
            }
            g = std::max(g, .03);
            double old = S[2][k], a = g > old ? .5 : .3;
            old = a * old + (1 - a) * g;
            S[2][k] = (float)old;
            Gr[k] = (float)(cr * old); Gi[k] = (float)(ci * old);
        }
        a_tiempo(Gr, Gi, t1, t2);
        for (int i = 0; i < B; i++) {
            x[i] = t2.r[i] * TB.win[i] + S[1][i];
            S[1][i] = t2.r[B + i] * TB.win[B + i];
        }
    }

    // Nota en vivo: varias candidatas y se queda con la que mejor continúa lo que venías cantando
    void seguir(double *f, double *cl) {
        const int W = 800, TX = 232, K = 6;
        const float *z = yh + NYIN - W;
        float e = 0;
        for (int i = 0; i < W; i++) e += z[i] * z[i];
        int pn = tkn, m = 0;
        double cm[K] = {0}, cc[K], cd[K];
        for (int i = 0; i < K; i++) { cc[i] = 1e9; cd[i] = 1; }
        if (e / W > 1e-9f) {
            double d[TX + 1], acc = 0;
            d[0] = 1;
            for (int t = 1; t <= TX; t++) {
                float s = 0;
                const float *q = z - t;
                for (int i = 0; i < W; i++) { float v = z[i] - q[i]; s += v * v; }
                acc += s;
                d[t] = s * t / (acc + 1e-15);
            }
            for (int t = 14; t < TX; t++)
                if (d[t] < .7 && d[t] <= d[t - 1] && d[t] < d[t + 1]) {
                    double den = d[t - 1] - 2 * d[t] + d[t + 1], sh = fabs(den) > 1e-12 ? .5 * (d[t - 1] - d[t + 1]) / den : 0;
                    double v = d[t] + .03 * log2(t / 14.0);
                    int j = -1;
                    if (m < K) j = m++;
                    else {
                        int w = (int)(std::max_element(cc, cc + K) - cc);
                        if (cc[w] > v) j = w;
                    }
                    if (j >= 0) {
                        cm[j] = 69 + 12 * log2(FS / 3.0 / (t + std::max(-.5, std::min(.5, sh))) / 440);
                        cc[j] = v;
                        cd[j] = d[t];
                    }
                }
        }
        if (!m) {
            if (++tkmal > 8) tkn = 0;
            *f = *cl = 0;
            return;
        }
        double nc[K];
        for (int j = 0; j < m; j++) {
            double o = 1;
            for (int i = 0; i < pn; i++) o = std::min(o, tk[1][i] + std::min(1.0, .12 * std::max(0.0, fabs(cm[j] - tk[0][i]) - .3)));
            nc[j] = cc[j] + (pn ? .85 * o : 0);
        }
        int j = (int)(std::min_element(nc, nc + m) - nc);
        for (int i = 0; i < m; i++) { tk[0][i] = cm[i]; tk[1][i] = nc[i] - nc[j]; }
        tkn = m;
        tkmal = 0;
        *f = 440 * pow(2, (cm[j] - 69) / 12);
        *cl = 1 - std::min(1.0, cd[j]);
    }

    void cambiar(int64_t wpos, double *h, double ratio, double period, float *out) {
        double P = std::min(std::max(period, 44.0), 720.0);
        for (int i = 0; i < B; i++) {
            h[4] += .02 * (ratio - h[4]);
            double r = h[4], L = std::min(P, 260.0), dmin = 6 + L * std::max(0.0, r - 1);
            int64_t w = wpos + i;
            if (h[2] <= 0) {
                if (h[0] < dmin) {
                    h[1] = h[0] + ceil((dmin - h[0]) / P + .01) * P;
                    h[2] = h[3] = L;
                } else if (h[0] > dmin + 1.25 * P + 8) {
                    h[1] = h[0] - std::max(1.0, floor((h[0] - dmin - 2) / P)) * P;
                    h[2] = h[3] = L;
                }
            }
            double y = cubica(rg, RING - 1, w - h[0] - 2);
            if (h[2] > 0) {
                double f = 1 - h[2] / h[3];
                f = f * f * (3 - 2 * f);
                y = y * (1 - f) + f * cubica(rg, RING - 1, w - h[1] - 2);
                h[1] += 1 - r;
                h[2] -= 1;
                if (h[2] <= 0) { h[0] = h[1]; out[i] = (float)y; continue; }
            }
            h[0] += 1 - r;
            out[i] = (float)y;
        }
    }

    double ajustar(double m, double target) const {
        int mode = (int)p[P_TMODE], key = (int)p[P_TKEY], sc = std::max(0, std::min(2, (int)p[P_TSCALE]));
        if (mode == 0) return target > 0 ? target + 12 * nearbyint((m - target) / 12) : m;
        if (mode != 1) return nearbyint(m);
        double best = m, bd = 99;
        int c = (int)nearbyint(m);
        for (int n = c - 3; n < c + 4; n++)
            if (ESC[sc][(((n - key) % 12) + 12) % 12] && fabs(n - m) < bd) { bd = fabs(n - m); best = n; }
        return best;
    }

    // Cadena completa de un micrófono. Devuelve true cuando hay medición nueva de nota
    bool correr(float *x, const float *const ref[2], double target, float *dry) {
        double g = pow(10, p[P_GAIN] / 20), pk = 0;
        for (int i = 0; i < B; i++) { x[i] = (float)(x[i] * g); pk = std::max(pk, (double)fabsf(x[i])); }
        st[0] = std::max(pk, st[0] * .92);
        filtros(x, 0, 1);
        float Yr[NB] = {0}, Yi[NB] = {0};
        if (p[P_AEC] > 0) {
            aec(x, ref, Yr, Yi);
            double ye = 0;
            for (int k = 8; k < 170; k++) ye += Yr[k] * Yr[k] + Yi[k] * Yi[k];
            st[19] = .7 * st[19] + .3 * ye * 2 / NFFT / NFFT;
        } else st[19] = 0;
        if (p[P_DEN] > .01 || p[P_AEC] > 0) espectral(x, Yr, Yi, p[P_AEC] > 0 ? p[P_SUPP] : 0, p[P_DEN]);
        double rms = 0;
        for (int i = 0; i < B; i++) rms += x[i] * x[i];
        st[9] = .6 * st[9] + .4 * rms / B;
        double db = 10 * log10(st[9] + 1e-12);
        st[1] = db;
        // --- detección de nota (16 kHz) ---
        float lin[48 + B], r16[B / 3 + 2];
        memcpy(lin, dl, sizeof dl);
        memcpy(lin + 48, x, sizeof(float) * B);
        int n16 = 0, ph = (int)st[2];
        for (int i = 0; i < B; i++)
            if (++ph == 3) {
                ph = 0;
                double s = 0;
                for (int j = 0; j < 48; j++) s += TB.dec[j] * lin[i + 1 + j];
                r16[n16++] = (float)s;
            }
        memcpy(dl, lin + B, sizeof dl);
        st[2] = ph;
        memmove(yh, yh + n16, sizeof(float) * (NYIN - n16));
        memcpy(yh + NYIN - n16, r16, sizeof(float) * n16);
        st[3] += 1;
        bool fresca = false;
        if ((int64_t)st[3] % 2 == 0) {
            fresca = true;
            double f, cl;
            seguir(&f, &cl);
            if (db < p[P_GATE]) f = 0;
            if (f > 0) {
                st[4] = 69 + 12 * log2(f / 440);
                if (cl > .5) st[7] = FS / f;
            } else st[4] = 0;
            st[5] = cl;
        }
        double midi = st[5] > .5 ? st[4] : 0;
        // --- puerta ---
        if (db > p[P_GATE]) st[8] = 40;
        else if (st[8] > 0) st[8] -= 1;
        double tg = st[8] > 0 ? 1 : 0, gg = st[10];
        for (int i = 0; i < B; i++) { gg += (tg > gg ? .01 : .0006) * (tg - gg); x[i] = (float)(x[i] * gg); }
        st[10] = gg;
        // --- nivel automático ---
        if (p[P_AGC] > 0) {
            if (st[8] > 30 && midi > 0) {
                double want = std::max(-18.0, std::min(p[P_FB] > 0 ? 0.0 : 15.0, -24 - db));
                st[20] += (want < st[20] ? .02 : .0025) * (want - st[20]);
            }
            double ag = pow(10, st[20] * p[P_AGC] / 20);
            for (int i = 0; i < B; i++) { st[21] += .002 * (ag - st[21]); x[i] = (float)(x[i] * st[21]); }
        }
        filtros(x, 1, 5);
        // --- de-esser + compresor ---
        if (p[P_DEESS] > 0) {
            double lp = st[11], env = st[12];
            for (int i = 0; i < B; i++) {
                lp += .45 * (x[i] - lp);
                double hi = x[i] - lp;
                env = std::max(fabs(hi), env * .997);
                x[i] = (float)(lp + hi * (env > .03 ? 1 - p[P_DEESS] * (1 - .03 / env) : 1));
            }
            st[11] = lp; st[12] = env;
        }
        double env = st[13], thr = p[P_CTHR], sl = 1 - 1 / std::max(1.0, p[P_CRAT]), mk = pow(10, p[P_MAKE] / 20);
        for (int i = 0; i < B; i++) {
            double a = fabsf(x[i]);
            env += (a > env ? .008 : .00025) * (a - env);
            double lv = 20 * log10(env + 1e-9) + 3;
            x[i] = (float)(x[i] * mk * (lv > thr ? pow(10, -sl * (lv - thr) / 20) : 1));
        }
        st[13] = env;
        if (p[P_DRIVE] > 0) {
            double k = 1 + 14 * p[P_DRIVE];
            for (int i = 0; i < B; i++) x[i] = (float)(tanh(x[i] * k) / (1 + .45 * (k - 1)) * 1.4);
        }
        // --- autotune / cambio de voz ---
        int64_t wp = (int64_t)st[14];
        for (int i = 0; i < B; i++) rg[(wp + i) & (RING - 1)] = x[i];
        st[14] = (double)(wp + B);
        double corr = 0;
        if (midi > 0 && p[P_TUNE] > 0) {
            double goal = ajustar(midi, target);
            corr = fabs(goal - midi) > 5.5 ? 0 : (goal - midi) * p[P_TUNE];
        }
        double sp = p[P_TSPD], k = 1 - exp(-(double)B / FS / (.002 + .16 * (1 - sp) * (1 - sp)));
        st[15] += (midi > 0 ? k : .08) * (corr - st[15]);
        if (p[P_ROBOT] > 0 && midi > 0) {
            double base = target > 0 ? target : 48;
            base += 12 * nearbyint((midi - base) / 12);
            st[15] = (1 - p[P_ROBOT]) * st[15] + p[P_ROBOT] * (base - midi);
        }
        double tot = st[15] + p[P_SHIFT], per = st[7] > 0 ? st[7] : 300;
        st[16] = st[15];
        if (fabs(tot) > .01 || p[P_TUNE] > 0 || fabs(p[P_SHIFT]) > 0 || p[P_ROBOT] > 0) cambiar(wp, H[0], pow(2, tot / 12), per, dry);
        else memcpy(dry, x, sizeof(float) * B);
        float y2[B];
        auto suma = [&](int64_t w, double *h, double semi, double vol) {
            cambiar(w, h, pow(2, semi / 12), per, y2);
            for (int i = 0; i < B; i++) dry[i] += (float)(vol * y2[i]);
        };
        if (p[P_DBL] > 0) {
            suma(wp - 900, H[1], tot + .13, .6 * p[P_DBL]);
            suma(wp - 1300, H[2], tot - .11, .5 * p[P_DBL]);
        }
        if (p[P_HMIX] > 0 && p[P_HARM] != 0) suma(wp - 300, H[3], tot + p[P_HARM], p[P_HMIX]);
        if (p[P_RADIO] > 0) {
            double a = st[17], b = st[18], q = p[P_RADIO];
            for (int i = 0; i < B; i++) {
                a += .045 * (dry[i] - a);
                b += .33 * (dry[i] - a - b);
                dry[i] = (float)(dry[i] * (1 - q) + q * tanh(b * 5) * .5);
            }
            st[17] = a; st[18] = b;
        }
        double lg = st[22];                                  // la voz nunca satura la mezcla
        for (int i = 0; i < B; i++) {
            double a = fabsf(dry[i]), need = a > .6 ? .6 / a : 1;
            lg += (need < lg ? .35 : .0002) * (need - lg);
            double y = dry[i] * lg;
            if (fabs(y) > .6) y = copysign(.6 + .25 * tanh((fabs(y) - .6) / .25), y);
            dry[i] = (float)y;
        }
        st[22] = lg;
        return fresca;
    }
};

struct Reverb {
    float cb[2][8][2048], ab[2][4][1024];
    double cs[2][8];
    int ix[2][12];
    Reverb() { memset(this, 0, sizeof *this); }
    void correr(const float *x, double size, double damp, float *L, float *R) {
        static const int CO[8] = {1116 * 48 / 44, 1188 * 48 / 44, 1277 * 48 / 44, 1356 * 48 / 44, 1422 * 48 / 44, 1491 * 48 / 44, 1557 * 48 / 44, 1617 * 48 / 44};
        static const int AP[4] = {556 * 48 / 44, 441 * 48 / 44, 341 * 48 / 44, 225 * 48 / 44};
        double fb = .7 + .28 * size;
        for (int ch = 0; ch < 2; ch++) {
            float *o = ch ? R : L;
            for (int i = 0; i < B; i++) {
                double in = x[i] * .018 + 1e-25, s = 0;
                for (int c = 0; c < 8; c++) {
                    int &k = ix[ch][c];
                    double y = cb[ch][c][k];
                    cs[ch][c] = y * (1 - damp) + cs[ch][c] * damp;
                    cb[ch][c][k] = (float)(in + cs[ch][c] * fb);
                    if (++k >= CO[c] + 23 * ch) k = 0;
                    s += y;
                }
                for (int c = 0; c < 4; c++) {
                    int &k = ix[ch][8 + c];
                    double y = ab[ch][c][k];
                    ab[ch][c][k] = (float)(s + y * .5);
                    s = y - s;
                    if (++k >= AP[c] + 23 * ch) k = 0;
                }
                o[i] += (float)s;
            }
        }
    }
};

struct Eco {
    static constexpr int N = FS * 2;
    std::vector<float> b[2] = {std::vector<float>(N), std::vector<float>(N)};
    int w = 0;
    void correr(const float *x, double t, double fb, float *L, float *R) {
        int d = std::min(N - 1, (int)(t * FS));
        for (int i = 0; i < B; i++) {
            int r = (w + N - d) % N;
            float a = b[0][r], c = b[1][r];
            b[0][w] = (float)(x[i] + c * fb);
            b[1][w] = a * .9f;
            L[i] += a; R[i] += c;
            w = (w + 1) % N;
        }
    }
};

struct Limitador {
    double g = 1;
    double correr(float *L, float *R) {
        double pk = 0;
        for (int i = 0; i < B; i++) {
            double a = std::max(fabsf(L[i]), fabsf(R[i])), need = a > .94 ? .94 / a : 1;
            g = need < g ? need : g + .00008 * (1 - g);
            L[i] = (float)(L[i] * g); R[i] = (float)(R[i] * g);
            pk = std::max(pk, a * g);
        }
        return pk;
    }
};
