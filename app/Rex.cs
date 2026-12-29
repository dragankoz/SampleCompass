using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;

namespace SampleIndex;

/// <summary>Thin wrapper over Propellerhead's REX Shared Library (REX SDK 1.x, x64).</summary>
internal static unsafe class RexLib
{
    public const int PPQ = 15360;

    [StructLayout(LayoutKind.Sequential)]
    public struct Info
    {
        public int Channels, SampleRate, SliceCount, Tempo, OriginalTempo, PPQLength, TimeSigNom, TimeSigDenom, BitDepth;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct SliceInfo
    {
        public int PPQPos, SampleLength;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct CreatorInfo
    {
        public fixed byte Name[256];
        public fixed byte Copyright[256];
        public fixed byte Url[256];
        public fixed byte Email[256];
        public fixed byte FreeText[256];
    }

    static nint _lib;
    static delegate* unmanaged<void> _close;
    static delegate* unmanaged<nint*, byte*, int, delegate* unmanaged<int, nint, int>, nint, int> _create;
    static delegate* unmanaged<nint*, void> _delete;
    static delegate* unmanaged<nint, int, Info*, int> _getInfo;
    static delegate* unmanaged<nint, int, CreatorInfo*, int> _getCreatorInfo;
    static delegate* unmanaged<nint, int, int, SliceInfo*, int> _getSliceInfo;
    static delegate* unmanaged<nint, int, int> _setOutputSampleRate;
    static delegate* unmanaged<nint, int, int, float**, int> _renderSlice;

    public static string Version { get; private set; } = "";
    public static string Location { get; private set; } = "";

    /// <summary>
    /// Finds the user's own copy of the library (it is not shipped with this program) and loads it.
    /// Returns null when RX2 files can be read, else what went wrong.
    /// </summary>
    public static string? TryLoad(string? given)
    {
        if (_lib != 0) return null;
        if (!OperatingSystem.IsWindows()) return "reading RX2 files works only on Windows so far";
        string? problem = null;
        // Newest first: 1.8.1 renders some loops more accurately than 1.7.0 (compared with the original WAVs of a pack).
        var found = (given is null ? Candidates() : [given]).Where(File.Exists).OrderByDescending(FileVersion);
        foreach (var dll in found)
        {
            try { Load(dll); return null; }
            catch (BadImageFormatException) { problem ??= $"{dll} is a 32-bit library; the 64-bit one is needed"; }
            catch (Exception e) when (e is DllNotFoundException or EntryPointNotFoundException or InvalidOperationException)
            {
                problem ??= $"{dll} could not be used: {e.Message}";
            }
        }
        return problem ?? (given is null ? "the REX Shared Library is not installed" : $"{given} does not exist");
    }

    static Version FileVersion(string dll)
    {
        var v = System.Diagnostics.FileVersionInfo.GetVersionInfo(dll);
        return new Version(v.FileMajorPart, v.FileMinorPart, v.FileBuildPart);
    }

    /// <summary>
    /// The shared place, then the music programs known to bring their own copy. A 32-bit one is skipped on loading.
    /// </summary>
    static IEnumerable<string> Candidates()
    {
        var common = Environment.GetFolderPath(Environment.SpecialFolder.CommonProgramFiles);
        yield return Path.Combine(common, "Propellerhead Software", "Rex", "REX Shared Library.dll");
        // One folder per program version, newest name first ("Live 12 Suite" before "Live 11 Suite")
        (string Parent, string Sub)[] places =
        [
            (Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData), "Ableton"), "Program"),
            (Path.Combine(common, "Native Instruments"), ""),
        ];
        foreach (var (parent, sub) in places)
        {
            if (!Directory.Exists(parent)) continue;
            // The parent folder too: that is where someone copying the file by hand may put it.
            foreach (var dir in Directory.GetDirectories(parent).OrderDescending(StringComparer.OrdinalIgnoreCase).Append(parent))
                foreach (var name in new[] { "REX Shared Library 64.dll", "REX Shared Library.dll" })
                    yield return Path.Combine(dir, dir == parent ? "" : sub, name);
        }
    }

    static void Load(string dllPath)
    {
        var lib = NativeLibrary.Load(dllPath);
        try { Bind(lib); }
        catch { NativeLibrary.Free(lib); throw; }
        _lib = lib;
        Location = dllPath;
        Version = System.Diagnostics.FileVersionInfo.GetVersionInfo(dllPath).FileVersion?.Replace(" build PROPBUILDNUMBER", "") ?? "";
    }

    static void Bind(nint lib)
    {
        _create = (delegate* unmanaged<nint*, byte*, int, delegate* unmanaged<int, nint, int>, nint, int>)NativeLibrary.GetExport(lib, "REXCreate");
        _delete = (delegate* unmanaged<nint*, void>)NativeLibrary.GetExport(lib, "REXDelete");
        _getInfo = (delegate* unmanaged<nint, int, Info*, int>)NativeLibrary.GetExport(lib, "REXGetInfo");
        _getCreatorInfo = (delegate* unmanaged<nint, int, CreatorInfo*, int>)NativeLibrary.GetExport(lib, "REXGetCreatorInfo");
        _getSliceInfo = (delegate* unmanaged<nint, int, int, SliceInfo*, int>)NativeLibrary.GetExport(lib, "REXGetSliceInfo");
        _setOutputSampleRate = (delegate* unmanaged<nint, int, int>)NativeLibrary.GetExport(lib, "REXSetOutputSampleRate");
        _renderSlice = (delegate* unmanaged<nint, int, int, float**, int>)NativeLibrary.GetExport(lib, "REXRenderSlice");
        // 1.7 exports Open/Close; 1.8 exports REXInitializeDLL/REXUninitializeDLL instead.
        if (NativeLibrary.TryGetExport(lib, "REXInitializeDLL", out var init))
        {
            _close = (delegate* unmanaged<void>)NativeLibrary.GetExport(lib, "REXUninitializeDLL");
            Check(((delegate* unmanaged<int>)init)(), "REXInitializeDLL");
        }
        else
        {
            var open = (delegate* unmanaged<byte>)NativeLibrary.GetExport(lib, "Open");
            _close = (delegate* unmanaged<void>)NativeLibrary.GetExport(lib, "Close");
            if (open() == 0) throw new InvalidOperationException("REX library failed to initialize (Open returned 0)");
        }
    }

    public static void Unload()
    {
        if (_lib == 0) return;
        _close();
        NativeLibrary.Free(_lib);
        _lib = 0;
    }

    [UnmanagedCallersOnly]
    static int ContinueCallback(int percent, nint userData) => 2; // kREXCallback_Continue

    public static string ErrorName(int code) => code switch
    {
        1 => "NoError",
        2 => "OperationAbortedByUser",
        3 => "NoCreatorInfoAvailable",
        100 => "NotEnoughMemoryForDLL",
        101 => "UnableToLoadDLL",
        102 => "DLLTooOld",
        103 => "DLLNotFound",
        104 => "APITooOld",
        105 => "OutOfMemory",
        106 => "FileCorrupt",
        107 => "REX2FileTooNew",
        108 => "FileHasZeroLoopLength",
        109 => "OSVersionNotSupported",
        200 => "DLLNotInitialized",
        202 => "InvalidHandle",
        203 => "InvalidSize",
        204 => "InvalidArgument",
        205 => "InvalidSlice",
        206 => "InvalidSampleRate",
        207 => "BufferTooSmall",
        _ => $"error {code}",
    };

    static void Check(int err, string what)
    {
        if (err != 1) throw new InvalidOperationException($"{what}: {ErrorName(err)}");
    }

    static string CStr(byte* p, int max)
    {
        int n = 0;
        while (n < max && p[n] != 0) n++;
        return Encoding.Latin1.GetString(p, n).Trim();
    }

    public sealed record Decoded(Info Info, double RenderTempo, float[][] Channels, int[] SlicePositions, Dictionary<string, string> Creator);

    /// <summary>Decode a whole REX2 file: render every slice and place it at its position at the loop's original tempo.</summary>
    public static Decoded Decode(byte[] data)
    {
        nint h = 0;
        int err;
        fixed (byte* p = data)
            err = _create(&h, p, data.Length, &ContinueCallback, 0);
        Check(err, "REXCreate");
        try
        {
            Info info;
            Check(_getInfo(h, sizeof(Info), &info), "REXGetInfo");
            Check(_setOutputSampleRate(h, info.SampleRate), "REXSetOutputSampleRate");
            int tempoMilli = info.OriginalTempo > 0 ? info.OriginalTempo : info.Tempo;
            if (tempoMilli <= 0) throw new InvalidOperationException("file has no tempo");
            double tempo = tempoMilli / 1000.0;
            double framesPerPpq = 60.0 / tempo * info.SampleRate / PPQ;
            int total = (int)Math.Round(info.PPQLength * framesPerPpq);
            if (total <= 0) throw new InvalidOperationException("zero loop length");
            int chans = Math.Clamp(info.Channels, 1, 2);
            var outCh = new float[chans][];
            for (int c = 0; c < chans; c++) outCh[c] = new float[total];
            var positions = new int[info.SliceCount];
            float** bufs = stackalloc float*[2];

            for (int i = 0; i < info.SliceCount; i++)
            {
                SliceInfo si;
                Check(_getSliceInfo(h, i, sizeof(SliceInfo), &si), $"REXGetSliceInfo({i})");
                if (si.SampleLength <= 0) continue;
                var l = new float[si.SampleLength];
                var r = new float[si.SampleLength];
                fixed (float* pl = l, pr = r)
                {
                    bufs[0] = pl;
                    bufs[1] = chans == 2 ? pr : null;
                    Check(_renderSlice(h, i, si.SampleLength, bufs), $"REXRenderSlice({i})");
                }
                int pos = (int)Math.Round(si.PPQPos * framesPerPpq);
                positions[i] = pos;
                int n = Math.Min(si.SampleLength, total - pos);
                for (int k = 0; k < n; k++)
                {
                    outCh[0][pos + k] += l[k];
                    if (chans == 2) outCh[1][pos + k] += r[k];
                }
            }

            var creator = new Dictionary<string, string>();
            CreatorInfo ci;
            if (_getCreatorInfo(h, sizeof(CreatorInfo), &ci) == 1)
            {
                void Add(string k, string v) { if (v.Length > 0) creator[k] = v; }
                Add("name", CStr(ci.Name, 256));
                Add("copyright", CStr(ci.Copyright, 256));
                Add("url", CStr(ci.Url, 256));
                Add("email", CStr(ci.Email, 256));
                Add("free_text", CStr(ci.FreeText, 256));
            }
            return new Decoded(info, tempo, outCh, positions, creator);
        }
        finally
        {
            _delete(&h);
        }
    }
}

/// <summary>The 'rex' command: decode every .rx2 under the library into _analysis\rex\ (float WAV + info JSON).</summary>
internal static class RexCommand
{
    public static int Run(Options o)
    {
        if (RexLib.Location == "" && !Announce(o.RexDll)) return 1;
        var outRoot = Path.Combine(o.Root, "_analysis", "rex");
        var files = Library.EnumerateFiles(o.Root, o.Packs, [".rx2"]).ToList();
        Console.WriteLine($"RX2 files: {files.Count}");
        var newlyDecoded = new SortedSet<string>(StringComparer.OrdinalIgnoreCase);
        int done = 0, skipped = 0, failed = 0;
        var sw = System.Diagnostics.Stopwatch.StartNew();
        foreach (var f in files)
        {
            var rel = Path.GetRelativePath(o.Root, f);
            var wav = Path.Combine(outRoot, Path.ChangeExtension(rel, ".wav"));
            var json = Path.ChangeExtension(wav, ".json");
            var fi = new FileInfo(f);
            long mtime = new DateTimeOffset(fi.LastWriteTimeUtc).ToUnixTimeSeconds();
            if (!o.Force && File.Exists(json) && UpToDate(json, fi.Length, mtime) && File.Exists(wav)) { skipped++; continue; }
            Directory.CreateDirectory(Path.GetDirectoryName(wav)!);
            var meta = new Dictionary<string, object?>
            {
                ["source"] = rel, ["source_size"] = fi.Length, ["source_mtime"] = mtime,
                ["decoder"] = $"REX Shared Library {RexLib.Version}",
            };
            try
            {
                var d = RexLib.Decode(File.ReadAllBytes(f));
                Wav.WriteFloat(wav + ".tmp", d.Info.SampleRate, d.Channels);
                File.Move(wav + ".tmp", wav, overwrite: true);
                var i = d.Info;
                meta["tempo"] = Math.Round(d.RenderTempo, 3);
                meta["export_tempo"] = i.Tempo / 1000.0;
                meta["original_tempo"] = i.OriginalTempo / 1000.0;
                meta["slices"] = i.SliceCount;
                meta["ppq_length"] = i.PPQLength;
                meta["beats"] = Math.Round(i.PPQLength / (double)RexLib.PPQ, 4);
                meta["time_signature"] = $"{i.TimeSigNom}/{i.TimeSigDenom}";
                meta["bit_depth"] = i.BitDepth;
                meta["sample_rate"] = i.SampleRate;
                meta["channels"] = i.Channels;
                meta["frames"] = d.Channels[0].Length;
                meta["slice_positions_frames"] = d.SlicePositions;
                if (d.Creator.Count > 0) meta["creator"] = d.Creator;
                done++;
                newlyDecoded.Add(rel.Split(Path.DirectorySeparatorChar)[0]);
            }
            catch (Exception e)
            {
                meta["error"] = e.Message;
                failed++;
                Console.WriteLine($"  FAILED {rel}: {e.Message}");
            }
            File.WriteAllText(json, JsonSerializer.Serialize(meta, Json.Indented));
            if ((done + failed) % 200 == 0) Console.WriteLine($"  {done + failed + skipped}/{files.Count}  {sw.Elapsed:mm\\:ss}");
        }
        Console.WriteLine($"decoded {done}, up to date {skipped}, failed {failed}  in {sw.Elapsed:mm\\:ss}");
        // Without --pack, stage 1 adds RX2 files that it could not read before, but not files new to a finished pack.
        var without = o.Backend == "native" ? PacksWithout(o.Root) : [];  // the analyzer in WSL may be an older one
        var redo = o.Packs.Count > 0 || o.Redo ? [] : newlyDecoded.Except(without, StringComparer.OrdinalIgnoreCase)
            .Where(p => File.Exists(Path.Combine(o.Root, p, "metadata.json"))).ToList();
        if (redo.Count > 0)
            Console.WriteLine($"These packs were analyzed before and have new or changed RX2 files. To add those files, run them again with: "
                              + string.Join(' ', redo.Select(p => $"--pack \"{p}\"")));
        return failed > 0 && done == 0 ? 1 : 0;
    }

    /// <summary>How many RX2 files of this run have no decoded copy.</summary>
    public static int NotDecoded(Options o) => Library.EnumerateFiles(o.Root, o.Packs, [".rx2"])
        .Count(f => !File.Exists(Path.Combine(o.Root, "_analysis", "rex", Path.ChangeExtension(Path.GetRelativePath(o.Root, f), ".wav"))));

    /// <summary>Packs that were analyzed while the REX library was missing. The text is NOT_DECODED in sa/pack.py.</summary>
    public static List<string> PacksWithout(string root) => Library.PackDirs(root)
        .Where(d => Path.Combine(d, "metadata.json") is var m && File.Exists(m)
                    && Library.EnumerateFiles(root, [Path.GetFileName(d)], [".rx2"]).Any()
                    && File.ReadLines(m).Any(l => l.Contains("RX2 not decoded")))
        .Select(d => Path.GetFileName(d)).ToList();

    public static string WhyNot => !OperatingSystem.IsWindows()
        ? "because RX2 files can only be read on Windows."
        : "because no usable REX library was found.\nThe free Kontakt 8 Player installs it: https://www.native-instruments.com/products/kontakt-player\n"
          + (Installed.Here ? "After that, choose 1 again: only these files are analyzed then." : "After that, run this again: only these files are analyzed then.");

    /// <summary>Says whether RX2 files can be read and, if not, how to change that.</summary>
    public static bool Announce(string? dll)
    {
        if (RexLib.TryLoad(dll) is not { } problem)
        {
            Console.WriteLine($"RX2 support: yes (REX library {RexLib.Version}, {RexLib.Location})");
            return true;
        }
        Console.WriteLine($"RX2 support: no, {problem}.");
        if (OperatingSystem.IsWindows()) Console.WriteLine(HowToGet);
        return false;
    }

    const string HowToGet = """
          RX2 files are read with Reason Studios' REX library, which SampleCompass may not include. The free Kontakt 8
          Player from Native Instruments installs it: https://www.native-instruments.com/products/kontakt-player
          Ableton Live Standard and Suite come with it too. SampleCompass then finds the library by itself. If you have
          the 64-bit "REX Shared Library.dll" somewhere else, add --rex-dll "<path to the file>".
        """;

    static bool UpToDate(string json, long size, long mtime)
    {
        try
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(json));
            var r = doc.RootElement;
            return r.TryGetProperty("source_size", out var s) && s.GetInt64() == size
                && r.TryGetProperty("source_mtime", out var m) && m.GetInt64() == mtime
                && !r.TryGetProperty("error", out _);
        }
        catch { return false; }
    }
}

internal static class Wav
{
    /// <summary>Write a 32-bit float WAV (WAVE_FORMAT_IEEE_FLOAT).</summary>
    public static void WriteFloat(string path, int sampleRate, float[][] ch)
    {
        int chans = ch.Length, frames = ch[0].Length;
        int dataBytes = frames * chans * 4;
        using var fs = new FileStream(path, FileMode.Create, FileAccess.Write, FileShare.None, 1 << 20);
        using var w = new BinaryWriter(fs);
        w.Write("RIFF"u8); w.Write(4 + 26 + 12 + 8 + dataBytes); w.Write("WAVE"u8);
        w.Write("fmt "u8); w.Write(18); w.Write((short)3); w.Write((short)chans); w.Write(sampleRate);
        w.Write(sampleRate * chans * 4); w.Write((short)(chans * 4)); w.Write((short)32); w.Write((short)0);
        w.Write("fact"u8); w.Write(4); w.Write(frames);
        w.Write("data"u8); w.Write(dataBytes);
        var buf = new float[frames * chans];
        for (int i = 0; i < frames; i++)
            for (int c = 0; c < chans; c++) buf[i * chans + c] = ch[c][i];
        w.Write(MemoryMarshal.AsBytes(buf.AsSpan()));
    }
}
