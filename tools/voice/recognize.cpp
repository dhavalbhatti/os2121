// Local command recognizer. stdin is 16 kHz mono PCM16. No temporary audio files.
#include "whisper.h"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <string>
#include <vector>

int main(int argc, char **argv) {
    if (argc != 3 || (std::string(argv[2]) != "auto" && whisper_lang_id(argv[2]) < 0)) return 2;
    std::vector<int16_t> raw(16000 * 31);
    std::cin.read(reinterpret_cast<char *>(raw.data()), raw.size()*2);
    const int n = int(std::cin.gcount()/2);
    if (n < 6400 || n > 16000*30) return 3;
    std::vector<float> samples(std::max(n, 17600), 0.0f);
    double energy = 0;
    for (int i=0; i<n; i++) {
        samples[i] = raw[i]/32768.0f;
        energy += samples[i]*samples[i];
    }
    if (std::sqrt(energy/n) < 0.002) return 3;
    auto opts = whisper_context_default_params();
    opts.use_gpu = false;
    auto *ctx = whisper_init_from_file_with_params(argv[1], opts);
    if (!ctx) return 4;
    auto p = whisper_full_default_params(WHISPER_SAMPLING_GREEDY);
    p.n_threads = 2;
    // Budget a short encoder window for short commands and retain trailing silence.
    p.audio_ctx = std::min(1500, std::max(400, ((n + 31999) / 32000 + 1) * 100));
    p.greedy.best_of = 1;
    p.language = argv[2];
    p.translate = false;
    p.no_context = true;
    p.temperature_inc = 0;
    p.print_progress = p.print_realtime = p.print_timestamps = p.print_special = false;
    p.suppress_nst = true;
    if (whisper_full(ctx,p,samples.data(),int(samples.size())) != 0) {
        whisper_free(ctx);
        return 5;
    }
    for (int i=0; i<whisper_full_n_segments(ctx); ++i) {
        if (whisper_full_get_segment_no_speech_prob(ctx,i) < 0.65f)
            std::cout << whisper_full_get_segment_text(ctx,i) << ' ';
    }
    whisper_free(ctx);
    return 0;
}
