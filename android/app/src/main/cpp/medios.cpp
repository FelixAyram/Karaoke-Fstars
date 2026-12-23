#include "medios.hpp"
#include "signalsmith-stretch.h"
#include <algorithm>
#include <cstring>
#include <memory>
#ifdef __ANDROID__
#include <fcntl.h>
#include <media/NdkMediaCodec.h>
#include <media/NdkMediaExtractor.h>
#include <media/NdkMediaMuxer.h>
#include <sys/stat.h>
#include <unistd.h>

std::string decodificar(const char *src, const char *d48, const char *d16) {
    int fd = open(src, O_RDONLY);
    if (fd < 0) return "no se pudo abrir el audio";
    struct stat s;
    fstat(fd, &s);
    AMediaExtractor *ex = AMediaExtractor_new();
    AMediaCodec *co = nullptr;
    FILE *f48 = nullptr, *f16 = nullptr;
    std::string err;
    auto fin = [&]() {
        if (co) { AMediaCodec_stop(co); AMediaCodec_delete(co); }
        AMediaExtractor_delete(ex);
        close(fd);
        if (f48 && fclose(f48)) err = "no queda lugar en el celular";
        if (f16 && fclose(f16)) err = "no queda lugar en el celular";
        return err;
    };
    if (AMediaExtractor_setDataSourceFd(ex, fd, 0, s.st_size) != AMEDIA_OK) { err = "el archivo de audio no se reconoce"; return fin(); }
    int32_t sr = 0, ch = 0, enc = 2;
    for (size_t i = 0; i < AMediaExtractor_getTrackCount(ex) && !co; i++) {
        AMediaFormat *f = AMediaExtractor_getTrackFormat(ex, i);
        const char *mime = nullptr;
        if (AMediaFormat_getString(f, AMEDIAFORMAT_KEY_MIME, &mime) && !strncmp(mime, "audio/", 6)) {
            AMediaFormat_getInt32(f, AMEDIAFORMAT_KEY_SAMPLE_RATE, &sr);
            AMediaFormat_getInt32(f, AMEDIAFORMAT_KEY_CHANNEL_COUNT, &ch);
            AMediaExtractor_selectTrack(ex, i);
            co = AMediaCodec_createDecoderByType(mime);
            if (co && (AMediaCodec_configure(co, f, nullptr, nullptr, 0) != AMEDIA_OK || AMediaCodec_start(co) != AMEDIA_OK)) {
                AMediaCodec_delete(co);
                co = nullptr;
            }
        }
        AMediaFormat_delete(f);
    }
    if (!co) { err = "este celular no puede leer el formato de audio"; return fin(); }
    f48 = fopen(d48, "wb");
    if (d16) f16 = fopen(d16, "wb");
    if (!f48 || (d16 && !f16)) { err = "no se pudo guardar el audio"; return fin(); }
    std::unique_ptr<Remuestreo> r48, r16;
    std::vector<float> x, o;
    bool ent = false, sal = false;
    int quieto = 0;
    size_t total = 0;
    while (!sal && quieto < 2000) {
        quieto++;
        if (!ent) {
            ssize_t i = AMediaCodec_dequeueInputBuffer(co, 0);
            if (i >= 0) {
                quieto = 0;
                size_t cap;
                uint8_t *b = AMediaCodec_getInputBuffer(co, i, &cap);
                ssize_t n = AMediaExtractor_readSampleData(ex, b, cap);
                if (n < 0) { ent = true; AMediaCodec_queueInputBuffer(co, i, 0, 0, 0, AMEDIACODEC_BUFFER_FLAG_END_OF_STREAM); }
                else { AMediaCodec_queueInputBuffer(co, i, 0, n, AMediaExtractor_getSampleTime(ex), 0); AMediaExtractor_advance(ex); }
            }
        }
        AMediaCodecBufferInfo inf;
        ssize_t j = AMediaCodec_dequeueOutputBuffer(co, &inf, quieto ? 5000 : 0);
        if (j == AMEDIACODEC_INFO_OUTPUT_FORMAT_CHANGED) {
            AMediaFormat *f = AMediaCodec_getOutputFormat(co);
            AMediaFormat_getInt32(f, AMEDIAFORMAT_KEY_SAMPLE_RATE, &sr);
            AMediaFormat_getInt32(f, AMEDIAFORMAT_KEY_CHANNEL_COUNT, &ch);
            enc = 2;
            AMediaFormat_getInt32(f, "pcm-encoding", &enc);
            AMediaFormat_delete(f);
        } else if (j >= 0) {
            quieto = 0;
            size_t cap;
            uint8_t *b = AMediaCodec_getOutputBuffer(co, j, &cap);
            if (inf.size > 0 && ch > 0 && sr > 0) {
                b += inf.offset;
                size_t n = inf.size / (enc == 4 ? 4 : 2) / ch;
                x.resize(n * 2);
                for (size_t k = 0; k < n; k++)
                    for (int c = 0; c < 2; c++) {
                        size_t q = k * ch + (ch > 1 ? c : 0);
                        x[2 * k + c] = enc == 4 ? ((float *)b)[q] : ((int16_t *)b)[q] / 32768.f;
                    }
                if (sr != 48000 && !r48) r48 = std::make_unique<Remuestreo>(sr, 48000);
                if (f16 && !r16) r16 = std::make_unique<Remuestreo>(sr, 16000);
                size_t w = n * 2;
                const float *p = x.data();
                if (r48) { r48->pasar(x.data(), n, o); w = o.size(); p = o.data(); }
                if (fwrite(p, 4, w, f48) != w) { err = "no queda lugar en el celular"; sal = true; }
                total += w;
                if (r16) { r16->pasar(x.data(), n, o); fwrite(o.data(), 4, o.size(), f16); }
            }
            if (inf.flags & AMEDIACODEC_BUFFER_FLAG_END_OF_STREAM) sal = true;
            AMediaCodec_releaseOutputBuffer(co, j, false);
        }
    }
    if (r48) { r48->fin(o); fwrite(o.data(), 4, o.size(), f48); }
    if (r16) { r16->fin(o); fwrite(o.data(), 4, o.size(), f16); }
    if (err.empty() && (!total || !sal)) err = "el audio se cortó al leerlo";
    return fin();
}

std::string codificar(const char *dst, const std::function<int(float *, int)> &pide) {
    AMediaFormat *f = AMediaFormat_new();
    AMediaFormat_setString(f, AMEDIAFORMAT_KEY_MIME, "audio/mp4a-latm");
    AMediaFormat_setInt32(f, AMEDIAFORMAT_KEY_SAMPLE_RATE, 48000);
    AMediaFormat_setInt32(f, AMEDIAFORMAT_KEY_CHANNEL_COUNT, 2);
    AMediaFormat_setInt32(f, AMEDIAFORMAT_KEY_BIT_RATE, 192000);
    AMediaFormat_setInt32(f, AMEDIAFORMAT_KEY_AAC_PROFILE, 2);
    AMediaFormat_setInt32(f, AMEDIAFORMAT_KEY_MAX_INPUT_SIZE, 16384);
    AMediaCodec *co = AMediaCodec_createEncoderByType("audio/mp4a-latm");
    bool ok = co && AMediaCodec_configure(co, f, nullptr, nullptr, AMEDIACODEC_CONFIGURE_FLAG_ENCODE) == AMEDIA_OK && AMediaCodec_start(co) == AMEDIA_OK;
    AMediaFormat_delete(f);
    int fd = ok ? open(dst, O_RDWR | O_CREAT | O_TRUNC, 0600) : -1;
    if (fd < 0) { if (co) AMediaCodec_delete(co); return "no se pudo crear la grabación"; }
    AMediaMuxer *mu = AMediaMuxer_new(fd, AMEDIAMUXER_OUTPUT_FORMAT_MPEG_4);
    ssize_t pista = -1;
    bool ent = false, sal = false;
    int64_t n = 0;
    int quieto = 0;
    std::vector<float> x;
    std::string err;
    while (!sal && quieto < 2000) {
        quieto++;
        if (!ent) {
            ssize_t i = AMediaCodec_dequeueInputBuffer(co, 0);
            if (i >= 0) {
                quieto = 0;
                size_t cap;
                int16_t *b = (int16_t *)AMediaCodec_getInputBuffer(co, i, &cap);
                int c = (int)std::min<size_t>(cap / 4, 4096);
                x.resize((size_t)c * 2);
                int m = pide(x.data(), c);
                for (int k = 0; k < m * 2; k++) b[k] = (int16_t)lrintf(std::max(-1.f, std::min(1.f, x[k])) * 32767);
                ent = m == 0;
                AMediaCodec_queueInputBuffer(co, i, 0, (size_t)m * 4, n * 1000000 / 48000, ent ? AMEDIACODEC_BUFFER_FLAG_END_OF_STREAM : 0);
                n += m;
            }
        }
        AMediaCodecBufferInfo inf;
        ssize_t j = AMediaCodec_dequeueOutputBuffer(co, &inf, quieto ? 5000 : 0);
        if (j == AMEDIACODEC_INFO_OUTPUT_FORMAT_CHANGED) {
            AMediaFormat *g = AMediaCodec_getOutputFormat(co);
            pista = AMediaMuxer_addTrack(mu, g);
            AMediaMuxer_start(mu);
            AMediaFormat_delete(g);
        } else if (j >= 0) {
            quieto = 0;
            size_t cap;
            uint8_t *b = AMediaCodec_getOutputBuffer(co, j, &cap);
            if (inf.size > 0 && pista >= 0 && !(inf.flags & 2) && AMediaMuxer_writeSampleData(mu, pista, b, &inf) != AMEDIA_OK) err = "no queda lugar en el celular";
            if (inf.flags & AMEDIACODEC_BUFFER_FLAG_END_OF_STREAM) sal = true;
            AMediaCodec_releaseOutputBuffer(co, j, false);
        }
    }
    if (pista < 0 || !sal || AMediaMuxer_stop(mu) != AMEDIA_OK) err = "no se pudo terminar la grabación";
    AMediaMuxer_delete(mu);
    AMediaCodec_stop(co);
    AMediaCodec_delete(co);
    close(fd);
    return err;
}
#else
std::string decodificar(const char *, const char *, const char *) { return "solo en Android"; }
std::string codificar(const char *dst, const std::function<int(float *, int)> &pide) {
    FILE *f = fopen(dst, "wb");
    if (!f) return "no se pudo crear la grabación";
    uint32_t h[11] = {0x46464952, 0, 0x45564157, 0x20746d66, 16, 0x00020001, 48000, 192000, 0x00100004, 0x61746164, 0}, n = 0;
    fwrite(h, 4, 11, f);
    std::vector<float> x(8192);
    std::vector<int16_t> y(8192);
    for (int m; (m = pide(x.data(), 4096)) > 0; n += m * 4) {
        for (int k = 0; k < m * 2; k++) y[k] = (int16_t)lrintf(std::max(-1.f, std::min(1.f, x[k])) * 32767);
        fwrite(y.data(), 4, m, f);
    }
    h[1] = n + 36; h[10] = n;
    rewind(f);
    fwrite(h, 4, 11, f);
    fclose(f);
    return "";
}
#endif

#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C" __attribute__((visibility("default")))
#endif

// Cambia el tono de un trozo sin cambiar la velocidad. Entrada y salida estéreo intercaladas de 48 kHz
API void k_tono(const float *x, int64_t n, double semis, float *y) {
    signalsmith::stretch::SignalsmithStretch<float> s;
    s.presetDefault(2, 48000);
    s.setTransposeSemitones((float)semis, 8000.f / 48000);
    const int64_t lat = s.inputLatency() + s.outputLatency();
    const int M = 2048;
    std::vector<float> a[2] = {std::vector<float>(M), std::vector<float>(M)}, b[2] = {std::vector<float>(M), std::vector<float>(M)};
    for (int64_t i = 0; i < n + lat; i += M) {
        for (int k = 0; k < M; k++)
            for (int c = 0; c < 2; c++) a[c][k] = i + k < n ? x[(i + k) * 2 + c] : 0;
        s.process(a, M, b, M);
        for (int k = 0; k < M; k++) {
            int64_t q = i + k - lat;
            if (q >= 0 && q < n) { y[q * 2] = b[0][k]; y[q * 2 + 1] = b[1][k]; }
        }
    }
}

API void k_remuestrear(const float *x, int64_t n, int de, int a, float *y, int64_t *m) {   // para las pruebas
    Remuestreo r(de, a);
    std::vector<float> o;
    int64_t c = 0;
    auto va = [&]() { for (float v : o) if (c < *m * 2) y[c++] = v; };
    for (int64_t i = 0; i < n; i += 1024) { r.pasar(x + i * 2, (size_t)std::min<int64_t>(1024, n - i), o); va(); }
    r.fin(o); va();
    *m = c / 2;
}

API int k_decodificar(const char *src, const char *d48, const char *d16, char *msg) {
    std::string e = decodificar(src, d48, d16);
    snprintf(msg, 200, "%s", e.c_str());
    return e.empty();
}
