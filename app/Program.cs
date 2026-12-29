using System.Text.Encodings.Web;
using System.Text.Json;

namespace SampleIndex;

internal static class Program
{
    /// <summary>Name and version, from the project file.</summary>
    public static readonly string Title = $"SampleCompass {typeof(Program).Assembly.GetName().Version!.ToString(3)}";

    static readonly string Usage = $"""
        {Title} - sample library tools

        Usage:
          SampleCompass rex   [--root J:\Wav] [--pack NAME]... [--force]
              Decode RX2 files with the REX library into <root>\_analysis\rex\ (needed before analysis).
          SampleCompass run   [--root J:\Wav] [--pack NAME]... [--stage2] [--redo] [--workers N]
              Decode RX2, run the analyzer on every pack (or the named ones), then build the index.
          SampleCompass index [--root J:\Wav] [--db PATH]
              Build the SQLite index (default <root>\samples.db) from every pack's metadata.json.
          SampleCompass serve [--root J:\Wav] [--db PATH] [--selftest]
              MCP server (stdio) for searching the index. --selftest checks the CLAP text model and exits.

        Only in the installed program; without a command it opens a window that guides you through all of it:
          SampleCompass setup [--stage2] [--device nvidia|cpu]
              Download Python, PyTorch and the models. --stage2 adds the models for genre, lyrics and MIDI.
          SampleCompass connect [--root PATH] [--force]
              Add the MCP server to the Claude desktop app. --force replaces an entry of another program.
          SampleCompass disconnect
              Remove it again. The uninstaller does this, with --force to also stop this program's other processes.
          SampleCompass uninstall
              Mac only: remove the program and everything setup downloaded. The results next to your samples stay.

        Options:
          --backend NAME    where the analyzer runs: wsl (default on Windows when built from source) or native, which
                            is directly on this computer (the default when installed, and the only choice on a Mac;
                            "windows" means the same)
          --distro NAME     WSL distribution (default Ubuntu-26.04)
          --analyzer PATH   analyzer folder (default: ~/sample-analyzer in WSL; for native, the analyzer folder
                            of the repository this program was built in)
          --rex-dll PATH    REX Shared Library, for RX2 files (default: search where Reason Studios installs it)
        """;

    static int Main(string[] args)
    {
        // 'guide' by name also accepts piped answers, for the test in .github/workflows/windows.yml and mac-installer.yml.
        if (Installed.Here && (args is ["guide"] || args.Length == 0 && !Console.IsInputRedirected))
        {
            Console.OutputEncoding = System.Text.Encoding.UTF8;
            if (OperatingSystem.IsWindows() && !Console.IsInputRedirected) Console.InputEncoding = System.Text.Encoding.Unicode;  // any character in a typed path
            return Guide.Run();
        }
        if (args.Length == 0 || args[0] is "-h" or "--help" or "help")
        {
            Console.WriteLine(Usage);
            return args.Length == 0 ? 1 : 0;
        }
        try
        {
            var command = args[0].ToLowerInvariant();
            var o = Options.Parse(args.Skip(1).ToArray(), needRoot: !(command is "setup" or "disconnect" or "uninstall" || args.Contains("--selftest")));
            return command switch
            {
                "setup" => Setup.Run(o),
                "connect" => ClaudeConfig.Connect(o.Root, _ => o.Force),
                "disconnect" => ClaudeConfig.Disconnect(stopPrograms: o.Force),
                "uninstall" => MacUninstall.Run(),
                "rex" => RexCommand.Run(o),
                "index" => Indexer.Run(o),
                "run" => Runner.Run(o),
                "serve" => o.SelfTest ? Serve.Server.SelfTest() : Serve.Server.Run(o),
                _ => Fail($"unknown command '{args[0]}'\n\n{Usage}"),
            };
        }
        catch (Exception e)
        {
            return Fail(e.Message);
        }
    }

    static int Fail(string msg)
    {
        Console.Error.WriteLine("error: " + msg);
        return 1;
    }
}

internal sealed class Options
{
    public string Root = Installed.Here ? Installed.SavedRoot ?? "" : OperatingSystem.IsWindows() ? @"J:\Wav" : "";
    public string? Db;
    public List<string> Packs = [];
    public bool Force, Stage2, Redo, SelfTest;
    public int Workers = 0;  // set by Parse
    public string Distro = "Ubuntu-26.04";
    public string Backend = OperatingSystem.IsWindows() && !Installed.Here ? "wsl" : "native";
    public string? Device;
    public string? Analyzer;
    public string? RexDll;

    public string DbPath => Db ?? Path.Combine(Root, "samples.db");

    /// <summary>16 as tuned on the owner's PC, but no more than the processor and memory of a smaller one can take:
    /// a worker holds up to about 0.5 GB, the models and Windows about 4 GB.</summary>
    static int DefaultWorkers()
    {
        var gb = Runner.RamGb;
        return Math.Clamp(Math.Min(Environment.ProcessorCount, (int)((gb - 4) * 2)), 2, 16);
    }

    public static Options Parse(string[] a, bool needRoot = true)
    {
        var o = new Options();
        for (int i = 0; i < a.Length; i++)
        {
            string Next() => i + 1 < a.Length ? a[++i] : throw new ArgumentException($"{a[i]} needs a value");
            switch (a[i])
            {
                case "--root": o.Root = Path.GetFullPath(Next()); break;
                case "--db": o.Db = Path.GetFullPath(Next()); break;
                case "--pack": o.Packs.Add(Next().TrimEnd('\\', '/')); break;
                case "--force": o.Force = true; break;
                case "--stage2": o.Stage2 = true; break;
                case "--redo": o.Redo = true; break;
                case "--selftest": o.SelfTest = true; break;
                case "--workers": o.Workers = int.Parse(Next()); break;
                case "--backend":
                    o.Backend = Next().ToLowerInvariant();
                    if (o.Backend == "windows") o.Backend = "native";
                    if (o.Backend is not ("wsl" or "native")) throw new ArgumentException("--backend must be wsl or native");
                    if (o.Backend == "wsl" && !OperatingSystem.IsWindows()) throw new ArgumentException("--backend wsl only exists on Windows");
                    break;
                case "--device":
                    o.Device = Next().ToLowerInvariant();
                    if (o.Device is not ("nvidia" or "cpu")) throw new ArgumentException("--device must be nvidia or cpu");
                    break;
                case "--distro": o.Distro = Next(); break;
                case "--analyzer": o.Analyzer = Next(); break;
                case "--rex-dll": o.RexDll = Next(); break;
                default: throw new ArgumentException($"unknown option '{a[i]}'");
            }
        }
        if (o.Workers == 0) o.Workers = o.Backend == "wsl" ? 16 : DefaultWorkers();
        if (!needRoot) return o;
        if (o.Root == "") throw new ArgumentException("add --root <the folder that holds your sample packs>");
        if (!Directory.Exists(o.Root)) throw new DirectoryNotFoundException($"library root not found: {o.Root}");
        foreach (var p in o.Packs)
            if (!Directory.Exists(Path.Combine(o.Root, Path.GetFileName(p))))
                throw new DirectoryNotFoundException($"pack not found: {p}");
        o.Packs = o.Packs.Select(Path.GetFileName).ToList()!;
        return o;
    }
}

internal static class Library
{
    public const string AnalysisDir = "_analysis";

    public static IEnumerable<string> PackDirs(string root, IReadOnlyCollection<string>? only = null) =>
        Directory.EnumerateDirectories(root)
            .Where(d => !Path.GetFileName(d).Equals(AnalysisDir, StringComparison.OrdinalIgnoreCase)
                        && !Path.GetFileName(d).StartsWith('.')
                        && (only is null || only.Count == 0 || only.Contains(Path.GetFileName(d), StringComparer.OrdinalIgnoreCase)))
            .OrderBy(d => d, StringComparer.OrdinalIgnoreCase);

    /// <summary>Files with the given extensions in the selected packs; skips unreadable folders instead of failing.</summary>
    public static IEnumerable<string> EnumerateFiles(string root, IReadOnlyCollection<string>? packs, string[] exts)
    {
        var opts = new EnumerationOptions { RecurseSubdirectories = true, IgnoreInaccessible = true, AttributesToSkip = FileAttributes.System };
        foreach (var pack in PackDirs(root, packs))
            foreach (var f in Directory.EnumerateFiles(pack, "*", opts))
                if (exts.Contains(Path.GetExtension(f), StringComparer.OrdinalIgnoreCase) && !Path.GetFileName(f).StartsWith("._"))
                    yield return f;
    }

    /// <summary>A path as stored in the index (relative, with backslashes on every system) -> the full path on this one.</summary>
    public static string FullPath(string root, string rel) =>
        Path.Combine(root, OperatingSystem.IsWindows() ? rel : rel.Replace('\\', '/'));

    /// <summary>J:\Wav\x -> /mnt/j/Wav/x</summary>
    public static string ToWsl(string winPath)
    {
        var full = Path.GetFullPath(winPath);
        if (full.Length < 2 || full[1] != ':') throw new ArgumentException($"not a drive path: {winPath}");
        return "/mnt/" + char.ToLowerInvariant(full[0]) + full[2..].Replace('\\', '/');
    }
}

internal static class Json
{
    public static readonly JsonSerializerOptions Indented = new()
    {
        WriteIndented = true,
        Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
    };
}
