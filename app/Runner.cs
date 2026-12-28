using System.Diagnostics;

namespace SampleIndex;

/// <summary>
/// The 'run' command: decode RX2, run stage 1 (output streams to this console), optionally stage 2 (its own Python
/// environment in WSL, .venv-s2), then rebuild the index. The analyzer runs in WSL or directly on Windows.
/// </summary>
internal static class Runner
{
    public static int Run(Options o)
    {
        bool windows = o.Backend == "windows";
        // Checked before any work, so a long run doesn't stop halfway.
        var native = windows ? WindowsAnalyzer(o.Analyzer) : "";
        if (windows && o.Stage2 && !File.Exists(Path.Combine(native, ".venv", "Lib", "site-packages", "basic_pitch", "__init__.py")))
            throw new FileNotFoundException("stage 2 is not set up: run scripts\\setup-windows.ps1 -Stage2 first");

        if (Library.EnumerateFiles(o.Root, o.Packs, [".rx2"]).Any())
        {
            Console.WriteLine("== RX2 decoding");
            if (File.Exists(o.RexDll)) RexCommand.Run(o);
            else
                Console.WriteLine($"""
                    REX Shared Library not found ({o.RexDll}).
                    RX2 files not decoded before are listed as errors; everything else is analyzed.
                    Later: install the library, then run the affected packs again with --pack.
                    """);
        }

        var analyzer = windows ? native : WslAnalyzer(o);
        var root = windows ? o.Root : Library.ToWsl(o.Root);
        int failures = 0;

        Console.WriteLine($"== analysis, stage 1 ({(windows ? "Windows" : "WSL")})");
        var stage1 = new List<List<string>>();
        if (o.Packs.Count > 0)
            foreach (var p in o.Packs)
                stage1.Add(["pack", windows ? Path.Combine(root, p) : $"{root}/{p}", "--root", root, "--workers", o.Workers.ToString()]);
        else
            stage1.Add(["library", "--root", root, "--workers", o.Workers.ToString(), .. o.Redo ? new[] { "--redo" } : []]);
        foreach (var c in stage1)
            failures += windows
                ? Start(WindowsPython(analyzer), analyzer, ["-m", "sa.cli", .. c])
                : Wsl(o.Distro, analyzer, [analyzer + "/.venv/bin/sa", .. c]);

        if (o.Stage2)
        {
            Console.WriteLine($"== analysis, stage 2 ({(windows ? "Windows" : "WSL")})");
            List<string> c = ["-m", "sa.ml.stage2", "--root", root];
            if (o.Redo) c.Add("--redo");
            if (o.Packs.Count > 0) { c.Add("--only"); c.AddRange(o.Packs); }
            failures += windows
                ? Start(WindowsPython(analyzer), analyzer, c)
                : Wsl(o.Distro, analyzer, [analyzer + "/.venv-s2/bin/python", .. c]);
        }

        Console.WriteLine("== index");
        int rc = Indexer.Run(o);
        return failures > 0 ? 2 : rc;
    }

    static readonly string[] Env = ["PYTHONUNBUFFERED=1", "HF_HUB_DISABLE_TELEMETRY=1", "TF_CPP_MIN_LOG_LEVEL=3"];

    static string WindowsPython(string analyzer) => Path.Combine(analyzer, ".venv", "Scripts", "python.exe");

    /// <summary>The analyzer folder on Windows: --analyzer, or the one in the repository above this program.</summary>
    static string WindowsAnalyzer(string? given)
    {
        var dir = given is null ? null : Path.GetFullPath(given);
        for (var d = new DirectoryInfo(AppContext.BaseDirectory); dir is null && d is not null; d = d.Parent)
            if (File.Exists(Path.Combine(d.FullName, "analyzer", "sa", "cli.py"))) dir = Path.Combine(d.FullName, "analyzer");
        if (dir is null) throw new DirectoryNotFoundException("analyzer folder not found: pass it with --analyzer");
        if (!File.Exists(WindowsPython(dir)))
            throw new FileNotFoundException($"no Python environment in {dir}: run scripts\\setup-windows.ps1 first");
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
        foreach (var e in Env) psi.Environment[e.Split('=')[0]] = e.Split('=')[1];
        using var p = Process.Start(psi)!;
        p.WaitForExit();
        if (p.ExitCode == 0) return 0;
        Console.Error.WriteLine($"analyzer exited with code {p.ExitCode}: {string.Join(' ', cmd)}");
        return 1;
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
