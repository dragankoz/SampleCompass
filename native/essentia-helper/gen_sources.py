"""Work out which Essentia algorithms the helper needs and write the registration file + source list."""
import os, re, sys
src, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
os.chdir(src); sys.path.insert(0, src)
from utils.algorithms_info import get_all_algorithms, create_registration_cpp, create_version_h
A = get_all_algorithms(os.path.join(src, "src/algorithms"), root_dir=os.path.join(src, "src"))
ALIAS = {"FFT": "FFTW", "IFFT": "IFFTW", "FFTC": "FFTWComplex", "IFFTC": "IFFTWComplex"}
todo = ["OnsetRate", "RhythmExtractor2013", "KeyExtractor", "PitchYinProbabilistic", "PitchYinFFT",
        "Windowing", "Spectrum", "FrameCutter", "TensorflowInputMusiCNN"]
seen = {}
while todo:
    a = ALIAS.get(todo[-1], todo[-1]); todo.pop()
    if a in seen: continue
    if a not in A: sys.exit("unknown algorithm " + a)
    seen[a] = A[a]
    for f in (A[a]["source"], A[a]["source"][:-4] + ".h"):
        todo += re.findall(r'create\w*\s*\(\s*"(\w+)"', open("src/" + f, errors="replace").read())
os.makedirs(out, exist_ok=True)
create_registration_cpp(seen, out + "/reg.cpp")
create_version_h(out + "/version.h", open("VERSION").read().strip(), "helper")
srcs = sorted({os.path.join(src, "src", a["source"]) for a in seen.values()})
for d, _, fs in os.walk("src/essentia"):
    for f in fs:
        if f.endswith(".cpp") and not re.search("audiocontext|yaml|jsonconvert", f):
            srcs.append(os.path.join(src, d, f))
open(out + "/sources.txt", "w").write("\n".join(srcs))
print(len(seen), "algorithms,", len(srcs), "source files")
