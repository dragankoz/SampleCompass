// Runs the Essentia algorithms that analyzer/sa/ess.py needs, for systems without Essentia's Python package.
// AGPLv3, like Essentia itself.
//
// "essentia-helper serve" answers requests on stdin/stdout until stdin closes (little-endian):
//   request : u32 op, u32 n, n * f32 (mono samples)
//   response: u32 status (0 ok, 1 error), u32 text length, text (UTF-8), u32 array count, then per array: u32 length, f32 values
// ops: see OPS in analyzer/sa/ess.py.
#include <cstdint>
#include <cstdio>
#include <memory>
#include <string>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#define dup _dup
#define dup2 _dup2
#define fdopen _fdopen
#else
#include <unistd.h>
#endif
#include <essentia/algorithmfactory.h>
#include <essentia/essentia.h>
using namespace essentia;
using namespace essentia::standard;
typedef std::vector<Real> V;

static const uint32_t PROTOCOL = 1;
struct Reply { std::string text; std::vector<V> arrays; };
typedef std::unique_ptr<Algorithm> Algo;

static void onsets(const V& x, Reply& r) {
  Algo a(AlgorithmFactory::create("OnsetRate"));
  V on; Real rate;
  a->input("signal").set(x); a->output("onsets").set(on); a->output("onsetRate").set(rate); a->compute();
  r.arrays = {on, V{rate}};
}

static void rhythm(const V& x, Reply& r) {
  Algo a(AlgorithmFactory::create("RhythmExtractor2013", "method", "multifeature"));
  V ticks, est, iv; Real bpm, conf;
  a->input("signal").set(x); a->output("bpm").set(bpm); a->output("ticks").set(ticks); a->output("confidence").set(conf);
  a->output("estimates").set(est); a->output("bpmIntervals").set(iv); a->compute();
  r.arrays = {V{bpm, conf}, ticks};
}

static void key(const V& x, Reply& r) {
  Algo a(AlgorithmFactory::create("KeyExtractor", "profileType", "edma", "sampleRate", 44100.));
  std::string k, scale; Real strength;
  a->input("audio").set(x); a->output("key").set(k); a->output("scale").set(scale); a->output("strength").set(strength); a->compute();
  r.text = k + " " + scale; r.arrays = {V{strength}};
}

static void pyin(const V& x, Reply& r) {
  Algo a(AlgorithmFactory::create("PitchYinProbabilistic", "frameSize", 2048, "hopSize", 256, "sampleRate", 44100., "outputUnvoiced", "zero"));
  V pitch, prob;
  a->input("signal").set(x); a->output("pitch").set(pitch); a->output("voicedProbabilities").set(prob); a->compute();
  r.arrays = {pitch, prob};
}

static void yinfft(const V& x, Reply& r) {
  Algo cut(AlgorithmFactory::create("FrameCutter", "frameSize", 4096, "hopSize", 1024, "startFromZero", true)),
       win(AlgorithmFactory::create("Windowing", "type", "hann")), spec(AlgorithmFactory::create("Spectrum")),
       yin(AlgorithmFactory::create("PitchYinFFT", "frameSize", 4096, "sampleRate", 44100.));
  V frame, wf, sp, hz, cf; Real h, c;
  cut->input("signal").set(x); cut->output("frame").set(frame);
  win->input("frame").set(frame); win->output("frame").set(wf);
  spec->input("frame").set(wf); spec->output("spectrum").set(sp);
  yin->input("spectrum").set(sp); yin->output("pitch").set(h); yin->output("pitchConfidence").set(c);
  while (cut->compute(), !frame.empty()) { win->compute(); spec->compute(); yin->compute(); hz.push_back(h); cf.push_back(c); }
  r.arrays = {hz, cf};
}

static void mel(const V& x, Reply& r) {
  Algo cut(AlgorithmFactory::create("FrameCutter", "frameSize", 512, "hopSize", 256, "startFromZero", true, "lastFrameToEndOfFile", true)),
       m(AlgorithmFactory::create("TensorflowInputMusiCNN"));
  V frame, bands, all;
  cut->input("signal").set(x); cut->output("frame").set(frame);
  m->input("frame").set(frame); m->output("bands").set(bands);
  while (cut->compute(), !frame.empty()) { m->compute(); all.insert(all.end(), bands.begin(), bands.end()); }
  r.arrays = {all};
}

static void about(const V&, Reply& r) { r.text = std::string("essentia ") + essentia::version; r.arrays = {V{Real(PROTOCOL)}}; }

static void (*const OPS[])(const V&, Reply&) = {about, onsets, rhythm, key, pyin, yinfft, mel};

static void put32(FILE* o, uint32_t v) { fwrite(&v, 4, 1, o); }

static int serve() {
  // Essentia may print to stdout; keep the protocol on a private copy and send everything else to stderr.
  FILE* out = fdopen(dup(1), "wb");
  dup2(2, 1);
#ifdef _WIN32
  _setmode(_fileno(stdin), _O_BINARY); _setmode(_fileno(out), _O_BINARY);
#endif
  uint32_t head[2];
  while (fread(head, 4, 2, stdin) == 2) {
    V x(head[1]);
    if (head[1] && fread(x.data(), 4, x.size(), stdin) != x.size()) return 3;
    Reply r; uint32_t status = 0;
    try {
      if (head[0] >= sizeof(OPS) / sizeof(*OPS)) throw EssentiaException("unknown operation");
      OPS[head[0]](x, r);
    } catch (const std::exception& e) { status = 1; r.text = e.what(); r.arrays.clear(); }
    put32(out, status); put32(out, uint32_t(r.text.size())); fwrite(r.text.data(), 1, r.text.size(), out);
    put32(out, uint32_t(r.arrays.size()));
    for (const V& a : r.arrays) { put32(out, uint32_t(a.size())); if (!a.empty()) fwrite(a.data(), 4, a.size(), out); }
    if (fflush(out)) return 3;
  }
  return 0;
}

int main(int argc, char** argv) {
  if (argc != 2 || std::string(argv[1]) != "serve") { fprintf(stderr, "usage: essentia-helper serve\n"); return 2; }
  essentia::init();
  essentia::infoLevelActive = false;
  int rc = serve();
  essentia::shutdown();
  return rc;
}
