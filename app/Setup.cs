using System.Formats.Tar;
using System.IO.Compression;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace SampleIndex;

/// <summary>
/// Where an installed copy (installer/SampleCompass.iss, installer/build-mac.sh) keeps its parts. Everything is in the
/// installation folder: analyzer, native, scripts and tools\uv.exe come with the installer; python, analyzer\.venv, models
/// and downloads are filled by 'setup'. A build from source has no tools\uv.exe and is set up by scripts\setup-* instead.
/// On a Mac that folder is ~/Library/Application Support/SampleCompass; the app in ~/Applications only opens it in Terminal.
/// </summary>
internal static class Installed
{
    public static readonly string Home = Path.TrimEndingDirectorySeparator(AppContext.BaseDirectory);
    public static readonly string Uv = Path.Combine(Home, "tools", OperatingSystem.IsWindows() ? "uv.exe" : "uv");
    public static readonly bool Here = (OperatingSystem.IsWindows() || OperatingSystem.IsMacOS()) && File.Exists(Uv);
    public static string Analyzer => Path.Combine(Home, "analyzer");
    public static string Venv => Path.Combine(Analyzer, ".venv");
    public static string Python => OperatingSystem.IsWindows() ? Path.Combine(Venv, "Scripts", "python.exe") : Path.Combine(Venv, "bin", "python");

    /// <summary>What 'setup' finished. Packages is a checksum of the installed set, so a new version installs again.</summary>
    public sealed record SetupState(string Packages = "", string Device = "", bool Basic = false, bool Stage2 = false);

    static string StatePath => Path.Combine(Home, "setup.json");
    static string SettingsPath => Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SampleCompass", "settings.json");

    public static SetupState State
    {
        get => Read<SetupState>(StatePath) ?? new();
        set => File.WriteAllText(StatePath, JsonSerializer.Serialize(value, Json.Indented));
    }

    public sealed record UserSettings(string? Root);

    /// <summary>The sample folder chosen in the guided window; null before that.</summary>
    public static string? SavedRoot
    {
        get => Here ? Read<UserSettings>(SettingsPath)?.Root : null;
        set
        {
            Directory.CreateDirectory(Path.GetDirectoryName(SettingsPath)!);
            File.WriteAllText(SettingsPath, JsonSerializer.Serialize(new UserSettings(value), Json.Indented));
        }
    }

    static T? Read<T>(string path) where T : class
    {
        try { return JsonSerializer.Deserialize<T>(File.ReadAllText(path)); }
        catch (Exception e) when (e is IOException or JsonException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>Keeps the private Python and uv apart from any other Python on the computer, in both directions.</summary>
    public static void Isolate(IDictionary<string, string?> env)
    {
        foreach (var name in env.Keys.ToList())
            if (name.StartsWith("PYTHON", StringComparison.OrdinalIgnoreCase) || name.StartsWith("UV_", StringComparison.OrdinalIgnoreCase)
                || name.StartsWith("PIP_", StringComparison.OrdinalIgnoreCase)
                || name.ToUpperInvariant() is "VIRTUAL_ENV" or "CONDA_PREFIX" or "HF_HUB_CACHE" or "HF_HUB_OFFLINE" or "TRANSFORMERS_CACHE")
                env.Remove(name);
        env["PYTHONUNBUFFERED"] = "1";
        env["PYTHONNOUSERSITE"] = "1";
        env["HF_HOME"] = Path.Combine(Home, "downloads", "huggingface");
        env["HF_HUB_DISABLE_TELEMETRY"] = "1";
        env["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1";
        env["TF_CPP_MIN_LOG_LEVEL"] = "3";
        env["UV_NO_CONFIG"] = "1";
        env["UV_CACHE_DIR"] = Path.Combine(Home, "downloads", "uv");
        env["UV_PYTHON_INSTALL_DIR"] = Path.Combine(Home, "python");
        env["UV_PYTHON_INSTALL_BIN"] = "0";
        env["UV_PYTHON_INSTALL_REGISTRY"] = "0";
        env["UV_SYSTEM_CERTS"] = "1";  // the system's own certificate check, which also knows an antivirus program's certificate
        env["UV_HTTP_TIMEOUT"] = "300";
    }
}

/// <summary>
/// The 'setup' command of an installed copy: downloads Python, PyTorch, the other packages and the models. Every step is
/// skipped when it is already done, so after a lost connection it is enough to run it again.
/// </summary>
internal static class Setup
{
    // PyPI's Windows build of PyTorch is the one without NVIDIA support; the NVIDIA build is on PyTorch's own server.
    const string TorchVersion = "2.15.0";
    const string TorchCuda = "cu132";
    const int CudaMajor = 13;

    static readonly bool Mac = OperatingSystem.IsMacOS();

    static readonly string FpcalcName = "chromaprint-fpcalc-1.6.0-" + (Mac ? "macos-universal" : "windows-x86_64");
    static readonly string FpcalcUrl = $"https://github.com/acoustid/chromaprint/releases/download/v1.6.0/{FpcalcName}{(Mac ? ".tar.gz" : ".zip")}";
    static readonly string FpcalcSha256 = Mac ? "31F654CCE8308FCB22869D043770EB66AFFFED95E8A548FD877F0E670C16D7EC"
                                              : "30179D3D0DC4CC92F1A0995C1A2E523FB4867724C2EE6A6CEAE474F8E4D6937A";

    static readonly string[] PackageLists = Mac ? ["requirements-mac.txt", "requirements-stage2-mac.txt"]
                                                : ["requirements-windows.txt", "requirements-stage2-windows.txt"];

    public static int Run(Options o)
    {
        if (!Installed.Here)
            throw new InvalidOperationException("'setup' belongs to the installed program; this copy was built from source. Use "
                + (OperatingSystem.IsWindows() ? @"scripts\setup-windows.ps1" : "scripts/setup-mac.sh"));
        if (Mac && o.Device == "nvidia") throw new ArgumentException("--device nvidia only exists on Windows");
        using var mutex = new Mutex(true, @"Local\SampleCompassSetup", out bool first);
        if (!first) throw new InvalidOperationException("setup is already running in another window");

        var state = Installed.State;
        var (gpu, why) = Nvidia();
        // An earlier decision stands (the card may have failed its test) until the packages change or --device is given.
        var device = o.Device ?? (state.Device != "" && state.Packages == Fingerprint(state.Device) ? state.Device : gpu ? "nvidia" : "cpu");
        if (!Mac) Console.WriteLine($"Graphics card: {why}");
        CheckDisk(state, device, o.Stage2);

        if (state.Packages != Fingerprint(device) || !File.Exists(Installed.Python))
        {
            Installed.State = state = state with { Packages = "", Basic = false };
            InstallPackages(device);
            if (device == "nvidia" && Python("test of the NVIDIA card", CudaTest) != 0)
            {
                Console.WriteLine("The NVIDIA card can't be used: it is too old for this version of PyTorch, or its driver is. "
                    + "Switching to the version that runs on the processor.");
                device = "cpu";
                InstallPackages(device);
            }
            Must(Python("test of the packages", "-c", PackageTest), "the installed packages don't work");
            Installed.State = state = state with { Packages = Fingerprint(device), Device = device };
        }

        if (!state.Basic)
        {
            Fpcalc();
            Step("Sound model (CLAP), about 1 GB");
            Must(Download("-c", "from sa.ml.clap import Clap; Clap('cpu')"), "downloading the CLAP model failed");
            ExportTextModel();
            Installed.State = state = state with { Basic = true };
        }
        if (o.Stage2 && !state.Stage2)
        {
            Step("Models for genre, mood, instruments, lyrics and MIDI, about 2.5 GB");
            foreach (var s in new[] { "fetch_adtof.py", "fetch_essentia_models.py" })
                Must(Download(Path.Combine(Installed.Home, "scripts", s)), $"{s} failed");
            Must(Download("-m", "sa.ml.stage2", "--check"), "a model could not be downloaded or started");
            Installed.State = state = state with { Stage2 = true };
        }

        // Packages are installed by now; what is left of the download cache only takes up space.
        try { Directory.Delete(Path.Combine(Installed.Home, "downloads", "uv"), true); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        Console.WriteLine($"\nSetup is complete. The analysis runs on the {(state.Device == "nvidia" ? "NVIDIA card" : "processor")}.");
        return 0;
    }

    /// <summary>Starts every package and model once.</summary>
    public static void Check()
    {
        Must(Python("test of the packages", "-c", PackageTest), "the installed packages don't work");
        Must(Python("test of the models", "-m", "sa.ml.stage2", "--check"), "a model doesn't work");
        Console.WriteLine("\nEverything works.\n");
        RexCommand.Announce(null);
    }

    static void Step(string s) => Console.WriteLine($"\n== {s}");

    static void Must(int exitCode, string message)
    {
        if (exitCode != 0) throw new InvalidOperationException($"{message} (see above). Setup continues where it stopped when you start it again.");
    }

    static string Requirement(string name) => Path.Combine(Installed.Analyzer, name);

    static string Fingerprint(string device) => Convert.ToHexString(SHA256.HashData(
        [.. PackageLists.SelectMany(l => File.ReadAllBytes(Requirement(l))),
         .. File.ReadAllBytes(Requirement(".python-version")), .. Encoding.UTF8.GetBytes($"{device} {TorchVersion} {TorchCuda}")]))[..16];

    static void InstallPackages(string device)
    {
        Step("Python");
        var version = File.ReadAllText(Requirement(".python-version")).Trim();
        Must(Uv("python", "install", version), "installing Python failed");
        Must(Uv("venv", "--clear", "--managed-python", "--python", version, Installed.Venv), "creating the Python environment failed");
        if (Mac)
        {
            Step("PyTorch and the other packages");
            Must(Uv(["pip", "install", "--python", Installed.Python, "--no-deps", "--only-binary", ":all:", "--require-hashes",
                "--index-url", "https://pypi.org/simple", .. PackageLists.SelectMany(l => new[] { "-r", Requirement(l) })]), "installing the packages failed");
            return;
        }
        AddVisualCppRuntime();

        Step(device == "nvidia" ? "PyTorch for NVIDIA cards (the largest download, a few GB)" : "PyTorch");
        string[] pip = ["pip", "install", "--python", Installed.Python, "--no-deps"];
        Must(device == "nvidia"
            ? Uv([.. pip, "--index-url", $"https://download.pytorch.org/whl/{TorchCuda}", $"torch=={TorchVersion}+{TorchCuda}"])
            : Uv([.. pip, "--index-url", "https://pypi.org/simple", $"torch=={TorchVersion}"]), "installing PyTorch failed");

        Step("Other packages");
        // The NVIDIA build of ONNX Runtime uses the CUDA files that come with PyTorch's NVIDIA build.
        var stage2 = File.ReadAllText(Requirement("requirements-stage2-windows.txt"));
        if (device == "cpu") stage2 = stage2.Replace("onnxruntime-gpu==", "onnxruntime==");
        var list = Path.Combine(Installed.Home, "downloads", "requirements-stage2.txt");
        Directory.CreateDirectory(Path.GetDirectoryName(list)!);
        File.WriteAllText(list, stage2);
        Must(Uv([.. pip, "--only-binary", ":all:", "--require-hashes", "-r", Requirement("requirements-windows.txt")]), "installing the packages failed");
        Must(Uv([.. pip, "-r", list]), "installing the packages failed");
    }

    /// <summary>PyTorch needs Microsoft's Visual C++ runtime, which a new Windows lacks. The installer brings it for this
    /// program; Python gets the same copy next to python.exe, where Windows looks first.</summary>
    static void AddVisualCppRuntime()
    {
        var home = File.ReadLines(Path.Combine(Installed.Venv, "pyvenv.cfg")).Select(l => l.Split('=', 2))
            .First(p => p[0].Trim() == "home")[1].Trim();
        foreach (var pattern in new[] { "msvcp140*.dll", "vcruntime140*.dll", "concrt140.dll" })
            foreach (var f in Directory.EnumerateFiles(Installed.Home, pattern))
                File.Copy(f, Path.Combine(home, Path.GetFileName(f)), overwrite: true);
    }

    const string PackageTest = """
        import numpy as np, torch, transformers, onnxruntime, numba, sklearn, soundfile
        from sa import ess
        ess.onset_rate(np.zeros(44100, np.float32))
        print('PyTorch', torch.__version__, '| ONNX Runtime', onnxruntime.__version__, '| Essentia works')
        """;

    static readonly string[] CudaTest = ["-c", """
        import sys, torch
        if not torch.cuda.is_available(): sys.exit('PyTorch finds no usable NVIDIA card')
        x = torch.ones(1, 4, 64, 64, device='cuda', dtype=torch.float16)
        y = torch.nn.Conv2d(4, 4, 3).cuda().half()(x) @ torch.ones(62, 8, device='cuda', dtype=torch.float16)
        y.sum().item()
        print('works:', torch.cuda.get_device_name(0))
        """];

    static void Fpcalc()
    {
        var target = Path.Combine(Installed.Home, "native", "fpcalc", Mac ? "fpcalc" : "fpcalc.exe");
        if (File.Exists(target)) return;
        Step("fpcalc (audio fingerprints)");
        using var http = new HttpClient { Timeout = TimeSpan.FromMinutes(5) };
        var package = http.GetByteArrayAsync(FpcalcUrl).GetAwaiter().GetResult();
        if (Convert.ToHexString(SHA256.HashData(package)) != FpcalcSha256) throw new InvalidDataException($"{FpcalcUrl} has an unexpected checksum");
        Directory.CreateDirectory(Path.GetDirectoryName(target)!);
        if (Mac)
        {
            using var tar = new TarReader(new GZipStream(new MemoryStream(package), CompressionMode.Decompress));
            while (tar.GetNextEntry() is { } entry)
                if (entry.Name.EndsWith($"{FpcalcName}/fpcalc")) entry.ExtractToFile(target + ".tmp", overwrite: true);  // keeps "executable"
        }
        else
        {
            using var archive = new ZipArchive(new MemoryStream(package));
            archive.GetEntry($"{FpcalcName}/fpcalc.exe")!.ExtractToFile(target + ".tmp", overwrite: true);
        }
        File.Move(target + ".tmp", target);
    }

    /// <summary>The part of CLAP that turns a description into numbers, converted for the search (describe_sound).</summary>
    static void ExportTextModel()
    {
        var target = Path.Combine(Installed.Home, "models", "clap-text");
        if (File.Exists(Path.Combine(target, "clap_text.onnx"))) return;
        Step("Preparing the search by description");
        var tmp = Path.Combine(Installed.Home, "downloads", "clap-text");
        Must(Python(null, Path.Combine(Installed.Analyzer, "scripts", "export_clap_text.py"), tmp), "converting the CLAP text model failed");
        Directory.CreateDirectory(target);
        foreach (var f in Directory.EnumerateFiles(tmp).OrderBy(f => f.EndsWith(".onnx")))  // the model last: it marks the step as done
            File.Move(f, Path.Combine(target, Path.GetFileName(f)), overwrite: true);
        Directory.Delete(tmp, true);
    }

    static int Uv(params string[] args) => Exec(Installed.Uv, args);

    static int Python(string? what, params string[] args)
    {
        if (what is not null) Step(char.ToUpperInvariant(what[0]) + what[1..]);
        return Exec(Installed.Python, args);
    }

    /// <summary>Runs a Python step that downloads, with a second try. That one uses certifi's certificates: a new Windows only
    /// fetches a root certificate when one of its own programs needs it, so Python may not find it there.</summary>
    static int Download(params string[] args)
    {
        if (Exec(Installed.Python, args) == 0) return 0;
        Console.WriteLine("That didn't work; trying once more.");
        return Exec(Installed.Python, args, ("SSL_CERT_FILE", Path.Combine(Installed.Venv, Runner.SitePackages, "certifi", "cacert.pem")));
    }

    static int Exec(string exe, string[] args, params (string, string)[] extra)
    {
        var psi = new System.Diagnostics.ProcessStartInfo(exe) { UseShellExecute = false, WorkingDirectory = Installed.Analyzer };
        foreach (var a in args) psi.ArgumentList.Add(a);
        Installed.Isolate(psi.Environment);
        foreach (var (k, v) in extra) psi.Environment[k] = v;
        using var p = System.Diagnostics.Process.Start(psi)!;
        p.WaitForExit();
        return p.ExitCode;
    }

    /// <summary>GB of free disk space to ask for. Measured in December 2026 for the full setup: 8 with NVIDIA, 5.6 without.</summary>
    public static int NeededGb(string device, bool stage2) => (device == "nvidia" ? 7 : 4) + (stage2 ? 3 : 0);

    static void CheckDisk(Installed.SetupState state, string device, bool stage2)
    {
        int need = state.Basic && state.Packages == Fingerprint(device) ? (stage2 && !state.Stage2 ? 3 : 0) : NeededGb(device, stage2);
        var drive = Mac ? Installed.Home : Path.GetPathRoot(Installed.Home)!;
        double free;
        try { free = new DriveInfo(drive).AvailableFreeSpace / 1e9; }
        catch (Exception e) when (e is ArgumentException or IOException) { return; }  // a network folder
        if (free < need) throw new IOException($"not enough free space on {drive}: about {need} GB needed, {free:F1} GB free");
    }

    /// <summary>Is there an NVIDIA card whose driver is new enough? Asks the driver itself, which needs nothing installed.</summary>
    public static (bool usable, string why) Nvidia()
    {
        if (Mac) return (false, "the analysis runs on the processor");
        if (!NativeLibrary.TryLoad("nvcuda.dll", out var lib)) return (false, "no NVIDIA driver found, so the analysis runs on the processor (slower)");
        try
        {
            unsafe
            {
                var init = (delegate* unmanaged<uint, int>)NativeLibrary.GetExport(lib, "cuInit");
                var count = (delegate* unmanaged<int*, int>)NativeLibrary.GetExport(lib, "cuDeviceGetCount");
                var version = (delegate* unmanaged<int*, int>)NativeLibrary.GetExport(lib, "cuDriverGetVersion");
                int n = 0, v = 0;
                if (init(0) != 0 || count(&n) != 0 || n == 0) return (false, "no NVIDIA card found, so the analysis runs on the processor (slower)");
                if (version(&v) != 0 || v / 1000 < CudaMajor)
                    return (false, $"NVIDIA, but its driver is too old (CUDA {v / 1000}.{v % 1000 / 10}, {CudaMajor}.0 needed). To use the card, update the "
                        + "driver from nvidia.com and run setup again. Until then the analysis runs on the processor (slower)");
                return (true, "NVIDIA");
            }
        }
        catch (EntryPointNotFoundException) { return (false, "the NVIDIA driver doesn't answer, so the analysis runs on the processor (slower)"); }
        finally { NativeLibrary.Free(lib); }
    }
}
