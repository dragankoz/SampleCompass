namespace SampleIndex;

/// <summary>What the Start menu shortcut or, on a Mac, the app opens: questions instead of commands. First setup, the
/// sample folder, a first analysis and the connection to Claude; after that a small menu.</summary>
internal static class Guide
{
    static readonly string[] Audio = [".wav", ".wave", ".aif", ".aiff", ".aifc", ".rx2", ".mp3"];  // AUDIO_EXT in sa/pack.py

    static readonly bool Mac = OperatingSystem.IsMacOS();
    static readonly string Slow = Mac ? "slow on a Mac" : "very slow without an NVIDIA card";

    sealed class Closed : Exception;  // end of input: the window is being closed

    public static int Run()
    {
        try
        {
            Console.Title = Program.Title;
            Console.WriteLine($"{Program.Title}\n{new string('=', Program.Title.Length)}");
            if (!Installed.State.Basic) Try(FirstStart);
            while (true)
            {
                var root = Installed.SavedRoot;
                var state = Installed.State;
                Console.WriteLine($"""

                    Sample folder: {root ?? "not chosen yet"}

                      1  Analyze new and changed samples
                      2  Choose the sample folder
                      3  Connect to Claude
                      4  {(state.Stage2 && state.Basic ? "Check the installation" : state.Basic ? "Add genre, mood, instruments, lyrics and MIDI (about 2.5 GB)" : "Finish the setup")}
                      5  Analyze a pack again from scratch
                    {(Mac ? "  6  Uninstall SampleCompass\n" : "")}  0  Close
                    """);
                switch (Ask("Your choice:"))
                {
                    case "1": Try(Analyze); break;
                    case "5": Try(Rescan); break;
                    case "2": Try(() => ChooseFolder()); break;
                    case "3": Try(Connect); break;
                    case "4": Try(() => { if (!state.Basic) FirstStart(); else { RunSetup(true); if (state.Stage2) Setup.Check(); } }); break;
                    case "6" when Mac:
                        bool gone = false;
                        Try(() => gone = Yes($"Remove SampleCompass and everything in {Installed.Home}? Your samples and their results stay.", false) && MacUninstall.Run() == 0);
                        if (gone) return 0;
                        break;
                    case "0" or "q": return 0;
                }
            }
        }
        catch (Closed) { return 0; }
    }

    static string Packs(int n) => n == 1 ? "1 pack" : $"{n} packs";

    static void Try(Action a)
    {
        try { a(); }
        catch (Exception e) when (e is not Closed) { Console.WriteLine($"\nThat didn't work: {e.Message}"); }
    }

    static string Ask(string question)
    {
        Console.Write($"{question} ");
        return (Console.ReadLine() ?? throw new Closed()).Trim();
    }

    static bool Yes(string question, bool byDefault)
    {
        while (true)
        {
            var a = Ask($"{question} [{(byDefault ? "Y/n" : "y/N")}]").ToLowerInvariant();
            if (a == "") return byDefault;
            if (a is "y" or "yes") return true;
            if (a is "n" or "no") return false;
        }
    }

    static void FirstStart()
    {
        var (gpu, why) = Setup.Nvidia();
        var device = gpu ? "nvidia" : "cpu";
        Console.WriteLine($"""

            Before the first use, SampleCompass downloads Python, PyTorch and the models that listen to your samples.
            Everything goes into {Installed.Home}
            and is removed again when you uninstall SampleCompass.

            {(Mac ? "On a Mac, the analysis runs on the processor." : $"Graphics card: {why}.")}

            The basic setup finds tempo, key, root note, loudness, category and tags. It needs about {Setup.NeededGb(device, false)} GB of disk space.
            The full setup adds genre, mood, instruments, lyrics and MIDI. It needs about {Setup.NeededGb(device, true)} GB{(gpu ? "" : $", and that part of the\nanalysis is {Slow}")}.

            The models come from their authors and keep their own terms. The models for genre, mood, instruments and drums
            are for non-commercial use only. The drum transcription comes from a project that states no licence.

            """);
        bool full = Yes("Full setup? (No = basic, you can add the rest later)", gpu);
        if (!Yes("Start the download?", true)) return;
        RunSetup(full);
        if (ChooseFolder()) Analyze();
        if (Installed.SavedRoot is not null && Yes("\nConnect SampleCompass to Claude now?", true)) Connect();
    }

    static void RunSetup(bool stage2) => Setup.Run(Options.Parse(stage2 ? ["--stage2"] : [], needRoot: false));

    static bool ChooseFolder()
    {
        Console.WriteLine($"""

            Which folder holds your samples? Each pack must be a folder of its own directly inside it, like {(Mac ? "/Users/you/Samples/<pack>/..." : @"D:\Samples\<pack>\...")}
            Your audio files are never changed. SampleCompass adds a metadata.json to each pack, and a folder _analysis and the
            file samples.db next to the packs.{(Mac ? "\nIf macOS asks whether Terminal may open the folder, allow it." : "")}
            """);
        while (true)
        {
            var a = Ask("Type the path, or drag the folder into this window (empty = not now):").Trim('"', '\'', ' ');
            if (a == "") return false;
            if (Mac) a = FromTerminal(a);
            if (Problem(a) is { } problem) { Console.WriteLine(problem); continue; }
            var root = Path.GetFullPath(a);
            Console.WriteLine($"{Packs(Library.PackDirs(root).Count())} found.");
            var loose = Directory.EnumerateFiles(root).Count(f => Audio.Contains(Path.GetExtension(f), StringComparer.OrdinalIgnoreCase));
            if (loose > 0) Console.WriteLine($"{loose} audio files are directly in this folder, not in a pack. They are left out.");
            if (!Yes($"Use {root}?", true)) continue;
            Installed.SavedRoot = root;
            return true;
        }
    }

    /// <summary>Terminal writes a dragged folder like in a command: My\ Samples. "~" is the home folder.</summary>
    static string FromTerminal(string path)
    {
        if (path == "~" || path.StartsWith("~/")) path = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile) + path[1..];
        return Directory.Exists(path) ? path : System.Text.RegularExpressions.Regex.Replace(path, @"\\(.)", "$1");
    }

    static string? Problem(string path)
    {
        if (!Path.IsPathFullyQualified(path)) return $"Please give the full path, starting with {(Mac ? "/" : "the drive letter")}.";
        path = Path.GetFullPath(path);
        if (!Directory.Exists(path)) return "There is no such folder.";
        var windows = Environment.GetFolderPath(Environment.SpecialFolder.Windows);
        var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        string[] notThese = Mac
            ? ["/", "/Applications", "/Library", "/System", "/Users", "/Volumes", home, Path.Combine(home, "Library")]
            : [Path.GetPathRoot(windows)!, windows, home,
                Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86)];
        if (notThese.Contains(Path.TrimEndingDirectorySeparator(path), StringComparer.OrdinalIgnoreCase))
            return "That folder holds much more than samples. Please choose the folder with your packs.";
        try
        {
            if (!Library.PackDirs(path).Any()) return "There are no folders in it. Each pack must be a folder of its own.";
            var test = Path.Combine(path, $".samplecompass-{Guid.NewGuid():N}");
            File.WriteAllText(test, "");
            File.Delete(test);
        }
        catch (Exception e) when (e is UnauthorizedAccessException or IOException) { return $"SampleCompass can't write there: {e.Message}"; }
        return null;
    }

    static void Analyze()
    {
        if (!Installed.State.Basic) { Console.WriteLine("Finish the setup first."); return; }
        if (Installed.SavedRoot is not { } root || !Directory.Exists(root))
        {
            if (Installed.SavedRoot is { } gone) Console.WriteLine($"{gone} is not there (is the drive connected?).");
            if (!ChooseFolder()) return;
            root = Installed.SavedRoot!;
        }
        var state = Installed.State;
        var todo = Library.PackDirs(root).Where(d => !File.Exists(Path.Combine(d, "metadata.json"))).Select(d => Path.GetFileName(d)!).ToList();
        List<string> args = ["--root", root];
        Console.WriteLine($"\n{todo.Count} of {Library.PackDirs(root).Count()} packs are not analyzed yet. The others are checked for new, changed and removed files.");
        if (RexLib.TryLoad(null) is null && RexCommand.PacksWithout(root) is { Count: > 0 } again)
            Console.WriteLine($"RX2 files can be read now. Those of {Packs(again.Count)} analyzed without them are added too: {string.Join(", ", again.Take(5))}{(again.Count > 5 ? ", ..." : "")}");
        if (todo.Count > 1)
        {
            var a = Ask($"Analyze all of them, or first only \"{todo[0]}\" to see how long it takes? [all/one/no]").ToLowerInvariant();
            if (a is "one" or "o") args.AddRange(["--pack", todo[0]]);
            else if (a is not ("all" or "a")) return;
        }
        Start(args);
    }

    static void Rescan()
    {
        if (!Installed.State.Basic) { Console.WriteLine("Finish the setup first."); return; }
        if (Installed.SavedRoot is not { } root || !Directory.Exists(root)) { Console.WriteLine("Choose the sample folder first."); return; }
        Console.WriteLine("\nThis is only needed when results look wrong: choice 1 finds new, changed and removed files by itself.");
        var a = Ask("Name of the pack's folder, or \"all\" for every pack (empty = back):").Trim('"', ' ');
        if (a == "") return;
        if (Mac) a = FromTerminal(a);
        if (a.Equals("all", StringComparison.OrdinalIgnoreCase))
        {
            if (Yes($"Analyze all {Library.PackDirs(root).Count()} packs from scratch? That can take many hours.", false)) Start(["--root", root, "--redo"]);
            return;
        }
        var pack = Library.PackDirs(root).Select(d => Path.GetFileName(d)!).FirstOrDefault(p => p.Equals(Path.GetFileName(a.TrimEnd('\\', '/')), StringComparison.OrdinalIgnoreCase));
        if (pack is null) { Console.WriteLine($"There is no pack folder {a} in {root}."); return; }
        Start(["--root", root, "--pack", pack]);
    }

    static void Start(List<string> args)
    {
        var state = Installed.State;
        if (state.Stage2 && Runner.TooSmallForLyrics(state.Device) is { } warning) Console.WriteLine(warning);
        if (state.Stage2 && Yes(state.Device == "nvidia"
                ? "Include genre, mood, instruments, lyrics and MIDI?"
                : $"Include genre, mood, instruments, lyrics and MIDI? That is {Slow}.", state.Device == "nvidia"))
            args.Add("--stage2");
        Console.WriteLine("You can close this window at any time. Finished packs stay finished, and lyrics go on where they stopped.\n");
        var rc = Runner.Run(Options.Parse([.. args]));
        Console.WriteLine(rc switch
        {
            0 => "\nDone. Your samples can be searched from Claude (choice 3 connects it).",
            Runner.Incomplete => $"""

                NOT QUITE DONE: this computer ran out of memory for some samples (see INCOMPLETE above).
                Everything else is finished and can be searched.
                {Runner.TooSmallForLyrics(state.Device) ?? "To do the missed samples, close other programs and choose 1 again: finished samples are not done twice."}
                """,
            _ => "\nDone, but something failed: look for FAILED or \"exited with code\" above.",
        });
    }

    static void Connect()
    {
        if (Installed.SavedRoot is not { } root) { Console.WriteLine("Choose the sample folder first."); return; }
        if (!File.Exists(Path.Combine(root, "samples.db"))) Console.WriteLine("Nothing is analyzed yet, so Claude finds samples only after the first analysis.");
        ClaudeConfig.Connect(root, q => Yes(q, false));
        if (ClaudeConfig.ClaudeCode() is { } code && Yes("Claude Code is installed too. Connect it?", false)) ClaudeConfig.ConnectClaudeCode(code, root);
    }
}
