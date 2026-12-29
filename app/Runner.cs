using System.Diagnostics;

namespace SampleIndex;

/// <summary>
/// The 'run' command: decode RX2, run stage 1 (output streams to this console), optionally stage 2 (its own Python
/// environment in WSL, .venv-s2), then rebuild the index. The analyzer runs in WSL or directly on this computer.
/// </summary>
internal static class Runner
{
    public static int Run(Options o)
    {
        bool direct = o.Backend == "native";
        // Checked before any work, so a long run doesn't stop halfway.
        var native = direct ? NativeAnalyzer(o.Analyzer) : "";
        if (direct && o.Stage2 && Installed.Here && !Installed.State.Stage2)
            throw new InvalidOperationException("the models for genre, lyrics and MIDI are not installed: run SampleCompass setup --stage2 first");
        if (direct && o.Stage2 && !File.Exists(Path.Combine(native, ".venv", SitePackages, "basic_pitch", "__init__.py")))
            throw new FileNotFoundException($"stage 2 is not set up: run {SetupScript} {(OperatingSystem.IsWindows() ? "-Stage2" : "--stage2")} first");

        bool rex = RexCommand.Announce(o.RexDll);
        if (Library.EnumerateFiles(o.Root, o.Packs, [".rx2"]).Any())
        {
            Console.WriteLine("== RX2 decoding");
            if (rex) RexCommand.Run(o);
            else Console.WriteLine("RX2 files that were not decoded before are listed as errors; everything else is analyzed.");
        }

        var analyzer = direct ? native : WslAnalyzer(o);
        var root = direct ? o.Root : Library.ToWsl(o.Root);
        int failures = 0;
        bool incomplete = false;

        Console.WriteLine($"== analysis, stage 1, {(direct ? "on this computer" : "in WSL")}");
        var stage1 = new List<List<string>>();
        void OnePack(string p) =>
            stage1.Add(["pack", direct ? Path.Combine(root, p) : $"{root}/{p}", "--root", root, "--workers", o.Workers.ToString()]);
        if (o.Packs.Count > 0)
            o.Packs.ForEach(OnePack);
        else
        {
            stage1.Add(["library", "--root", root, "--workers", o.Workers.ToString(), .. o.Redo ? new[] { "--redo" } : []]);
            if (o.Again.Count > 0 && !o.Redo) o.Again.ForEach(OnePack);
        }
        foreach (var c in stage1)
            failures += (direct
                ? Start(NativePython(analyzer), analyzer, ["-m", "sa.cli", .. c])
                : Wsl(o.Distro, analyzer, [analyzer + "/.venv/bin/sa", .. c])) == 0 ? 0 : 1;

        if (o.Stage2)
        {
            Console.WriteLine($"== analysis, stage 2, {(direct ? "on this computer" : "in WSL")}");
            List<string> c = ["-m", "sa.ml.stage2", "--root", root];
            if (o.Redo) c.Add("--redo");
            if (o.Packs.Count > 0) { c.Add("--only"); c.AddRange(o.Packs); }
            int rc2 = direct
                ? Stage2Here(NativePython(analyzer), analyzer, c)
                : Wsl(o.Distro, analyzer, [analyzer + "/.venv-s2/bin/python", .. c]);
            incomplete = rc2 == Incomplete;
            if (rc2 != 0 && !incomplete) failures++;
        }

        Console.WriteLine("== index");
        int rc = Indexer.Run(o);
        if (!rex && RexCommand.NotDecoded(o) is > 0 and var n)
            Console.WriteLine($"\nNOT ANALYZED: {n} RX2 files, {RexCommand.WhyNot}");
        return failures > 0 ? 2 : rc != 0 ? rc : incomplete ? Incomplete : 0;
    }

    /// <summary>Exit code of stage 2 and of 'run': everything ran, but memory ran out for some samples (INCOMPLETE in stage2.py).</summary>
    public const int Incomplete = 3;

    // Exit codes of stage2.py besides Incomplete
    const int LyricsLeft = 5, SmallerBatch = 6, StartAgain = 7, LyricsLeftFailed = 8;

    /// <summary>This computer's RAM in GB.</summary>
    public static double RamGb => GC.GetGCMemoryInfo().TotalAvailableMemoryBytes / 1e9;

    /// <summary>What to tell someone whose computer probably can't run lyrics detection; null if it has enough memory or an
    /// NVIDIA card does it. An 8 GB computer reports a little under 8.</summary>
    public static string? TooSmallForLyrics(string? device) => device == "nvidia" || RamGb >= 7 ? null :
        $"This computer has {RamGb:0.#} GB of memory. Lyrics detection needs a computer with about 8 GB and may not work here. Everything else does.";

    /// <summary>
    /// Stage 2 on this computer. Without an NVIDIA card, lyrics detection (Whisper) runs in a process of its own after the
    /// other models, so that it has all the memory, and in a new one each time memory runs out: only a new process gets
    /// all memory back. Results are saved in between, so each goes on where the last one stopped.
    /// </summary>
    static int Stage2Here(string python, string analyzer, List<string> c)
    {
        int rc = Start(python, analyzer, [.. c, "--lyrics", "later"]);
        if (rc is not (LyricsLeft or LyricsLeftFailed)) return rc;
        bool failed = rc == LyricsLeftFailed;
        Console.WriteLine("== lyrics and speech, the slowest part without an NVIDIA card");
        if (TooSmallForLyrics(null) is { } warning) Console.WriteLine(warning);
        c = c.Where(a => a != "--redo").ToList();
        for (int batch = 4; ;)
        {
            rc = Start(python, analyzer, [.. c, "--lyrics", "now", "--whisper-batch", batch.ToString()]);
            if (rc is 0 or 1 or Incomplete) return failed ? 1 : rc;
            if (rc == StartAgain) { Console.WriteLine("Memory ran out; going on in a new process."); continue; }
            // SmallerBatch, or a crash: some libraries end Python instead of reporting that memory ran out.
            if (batch == 1)
            {
                Console.WriteLine("INCOMPLETE: not enough memory for lyrics detection. The next run does only that again.");
                return failed ? 1 : Incomplete;
            }
            batch /= 2;
            Console.WriteLine($"Not enough memory; trying again with {batch} at a time.");
        }
    }

    static readonly string[] Env = ["PYTHONUNBUFFERED=1", "HF_HUB_DISABLE_TELEMETRY=1", "TF_CPP_MIN_LOG_LEVEL=3"];

    static readonly string SetupScript = OperatingSystem.IsWindows() ? @"scripts\setup-windows.ps1" : "scripts/setup-mac.sh";
    static readonly string SitePackages = OperatingSystem.IsWindows() ? @"Lib\site-packages" : "lib/python3.14/site-packages";

    static string NativePython(string analyzer) => OperatingSystem.IsWindows()
        ? Path.Combine(analyzer, ".venv", "Scripts", "python.exe")
        : Path.Combine(analyzer, ".venv", "bin", "python");

    /// <summary>The analyzer folder on this computer: --analyzer, or the one in the repository above this program.</summary>
    static string NativeAnalyzer(string? given)
    {
        var dir = given is null ? null : Path.GetFullPath(given);
        for (var d = new DirectoryInfo(AppContext.BaseDirectory); dir is null && d is not null; d = d.Parent)
            if (File.Exists(Path.Combine(d.FullName, "analyzer", "sa", "cli.py"))) dir = Path.Combine(d.FullName, "analyzer");
        if (dir is null) throw new DirectoryNotFoundException("analyzer folder not found: pass it with --analyzer");
        if (!File.Exists(NativePython(dir)))
            throw new FileNotFoundException(Installed.Here ? "run SampleCompass setup first" : $"no Python environment in {dir}: run {SetupScript} first");
        return dir;
    }

    static string WslAnalyzer(Options o)
    {
        var home = Capture(o.Distro, "sh", "-c", "echo $HOME").Trim();
        if (home.Length == 0) throw new InvalidOperationException($"could not start WSL distribution '{o.Distro}'");
        var path = o.Analyzer ?? "~/sample-analyzer";
        return path.StartsWith('~') ? home + path[1..] : path;
    }

    static int Wsl(string distro, string cwd, List<string> cmd) =>
        Start("wsl.exe", null, ["-d", distro, "--cd", cwd, "-e", "env", .. Env, .. cmd]);

    static int Start(string exe, string? cwd, List<string> cmd)
    {
        var psi = new ProcessStartInfo(exe) { UseShellExecute = false, WorkingDirectory = cwd ?? "" };
        foreach (var a in cmd) psi.ArgumentList.Add(a);
        if (Installed.Here)
        {
            Installed.Isolate(psi.Environment);
            psi.Environment["HF_HUB_OFFLINE"] = "1";  // setup downloaded the models, so the analysis needs no internet
        }
        foreach (var e in Env) psi.Environment[e.Split('=')[0]] = e.Split('=')[1];
        using var p = Process.Start(psi)!;
        p.WaitForExit();
        if (p.ExitCode is not (0 or Incomplete or LyricsLeft or SmallerBatch or StartAgain or LyricsLeftFailed)) Console.Error.WriteLine($"analyzer exited with code {p.ExitCode}: {string.Join(' ', cmd)}");
        return p.ExitCode;
    }

    static string Capture(string distro, params string[] cmd)
    {
        var psi = new ProcessStartInfo("wsl.exe") { UseShellExecute = false, RedirectStandardOutput = true, StandardOutputEncoding = System.Text.Encoding.UTF8 };
        foreach (var a in new[] { "-d", distro, "-e" }.Concat(cmd)) psi.ArgumentList.Add(a);
        using var p = Process.Start(psi)!;
        var s = p.StandardOutput.ReadToEnd();
        p.WaitForExit();
        return p.ExitCode == 0 ? s : "";
    }
}
