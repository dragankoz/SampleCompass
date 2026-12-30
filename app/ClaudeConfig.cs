using System.Diagnostics;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace SampleIndex;

/// <summary>'connect' and 'disconnect': the sample-library entry in the Claude desktop app's settings file.</summary>
internal static class ClaudeConfig
{
    const string Name = "sample-library";
    const string FileName = "claude_desktop_config.json";

    static string Exe => Environment.ProcessPath!;
    static string[] ServeArgs(string root) => ["serve", "--root", root];

    /// <summary>The settings folders of the Claude app that exist: the Microsoft Store style installation has its own.</summary>
    static List<string> Folders()
    {
        var found = new List<string>();
        if (OperatingSystem.IsWindows())
        {
            var packages = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Packages");
            if (Directory.Exists(packages))
                found.AddRange(Directory.EnumerateDirectories(packages, "Claude_*").Select(d => Path.Combine(d, "LocalCache", "Roaming", "Claude")));
        }
        found.Add(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "Claude"));  // on a Mac: Library/Application Support
        return found.Where(Directory.Exists).ToList();
    }

    static JsonObject? Load(string file)
    {
        if (!File.Exists(file) || new FileInfo(file).Length == 0) return [];
        try { return JsonNode.Parse(File.ReadAllText(file)) as JsonObject; }
        catch (JsonException) { return null; }
    }

    static void Save(string file, JsonObject o)
    {
        if (File.Exists(file)) File.Copy(file, file + ".before-samplekompass", overwrite: true);
        File.WriteAllText(file, o.ToJsonString(Json.Indented));
    }

    static bool IsOurs(JsonNode? entry) => (entry as JsonObject)?["command"]?.ToString() is { } command
        && new[] { Exe, Path.Combine(Installed.Home, Installed.OldName + ".exe") }.Contains(command, StringComparer.OrdinalIgnoreCase);

    /// <summary>Adds the server to the Claude app. confirmReplace is asked before an entry of another program is replaced.</summary>
    public static int Connect(string root, Func<string, bool> confirmReplace)
    {
        var folders = Folders();
        if (folders.Count == 0)
        {
            Console.WriteLine("The Claude desktop app was not found. Install it from https://claude.com/download, start it once, then connect again.");
            return 1;
        }
        foreach (var folder in folders)
        {
            var file = Path.Combine(folder, FileName);
            var config = Load(file);
            if (config is null || config["mcpServers"] is not (null or JsonObject))
                throw new InvalidDataException($"{file} is not a settings file this program understands, so it was left alone");
            var servers = config["mcpServers"] as JsonObject ?? [];
            if (servers[Name] is { } old && !IsOurs(old)
                && !confirmReplace($"Claude already has a \"{Name}\" that starts {(old as JsonObject)?["command"]}. Replace it?"))
            {
                Console.WriteLine("Left as it is.");
                return 1;
            }
            servers[Name] = new JsonObject { ["command"] = Exe, ["args"] = new JsonArray([.. ServeArgs(root).Select(a => (JsonNode)a!)]) };
            config["mcpServers"] ??= servers;
            Save(file, config);
            Console.WriteLine($"Added to {file}");
        }
        Console.WriteLine("Quit the Claude app completely (" + (OperatingSystem.IsMacOS() ? "Command-Q" : "right-click its icon near the clock, then Quit") + ") and start it again to use it.");
        return 0;
    }

    /// <summary>Removes the entry again if it starts this program; used by the uninstaller.</summary>
    public static int Disconnect(bool stopPrograms)
    {
        foreach (var folder in Folders())
        {
            var file = Path.Combine(folder, FileName);
            if (Load(file) is not { } config || config["mcpServers"] is not JsonObject servers || !IsOurs(servers[Name])) continue;
            servers.Remove(Name);
            Save(file, config);
            Console.WriteLine($"Removed from {file}");
        }
        if (stopPrograms && Installed.Here)
            foreach (var p in Process.GetProcesses())
                try
                {
                    if (p.Id != Environment.ProcessId && p.MainModule?.FileName is { } f
                        && f.StartsWith(Installed.Home + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase)
                        && !Path.GetFileName(f).StartsWith("unins", StringComparison.OrdinalIgnoreCase)) p.Kill();
                }
                catch (Exception e) when (e is System.ComponentModel.Win32Exception or InvalidOperationException) { }  // not ours, or gone
        return 0;
    }

    /// <summary>The program of Claude Code, or null. On Windows, an npm installation (claude.cmd) gets the command to run by hand.</summary>
    public static string? ClaudeCode()
    {
        var dirs = (Environment.GetEnvironmentVariable("PATH") ?? "").Split(Path.PathSeparator, StringSplitOptions.RemoveEmptyEntries)
            .Append(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".local", "bin"));
        return dirs.SelectMany(d => (OperatingSystem.IsWindows() ? new[] { "claude.exe", "claude.cmd" } : ["claude"]).Select(n => Path.Combine(d.Trim('"'), n)))
            .FirstOrDefault(File.Exists);
    }

    public static void ConnectClaudeCode(string claude, string root)
    {
        string[] args = ["mcp", "add", "--scope", "user", Name, "--", Exe, .. ServeArgs(root)];
        if (claude.EndsWith(".cmd", StringComparison.OrdinalIgnoreCase))
        {
            Console.WriteLine("For Claude Code, run this in a terminal:\n  claude " + string.Join(' ', args.Select(a => a.Contains(' ') || a.Contains('\\') ? $"\"{a}\"" : a)));
            return;
        }
        var psi = new ProcessStartInfo(claude) { UseShellExecute = false };
        foreach (var a in args) psi.ArgumentList.Add(a);
        using var p = Process.Start(psi)!;
        p.WaitForExit();
        if (p.ExitCode != 0) Console.WriteLine($"Claude Code refused (see above). If it already has a {Name}, remove that first: claude mcp remove --scope user {Name}");
    }
}
