using System.Diagnostics;

namespace SampleIndex;

/// <summary>macOS has no uninstaller for packages, so the installed program removes itself. The two places are fixed in
/// installer/build-mac.sh; the results next to the samples are not touched.</summary>
internal static class MacUninstall
{
    static readonly string User = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);

    public static int Run()
    {
        // Deletes whole folders, so only for a copy that is exactly where the installer puts it.
        var home = Path.Combine(User, "Library", "Application Support", "SampleKompass");
        if (!OperatingSystem.IsMacOS() || !Installed.Here || Installed.Home != home)
            throw new InvalidOperationException("'uninstall' belongs to the installed program on a Mac");
        ClaudeConfig.Disconnect(stopPrograms: true);
        if (ClaudeConfig.ClaudeCode() is not null)
            Console.WriteLine("If you connected Claude Code too, disconnect it with: claude mcp remove --scope user sample-library");
        foreach (var part in new[] { "app", "program" })
            Exec("/usr/sbin/pkgutil", "--volume", User, "--forget", $"io.github.dragankoz.samplekompass.{part}");
        // rm instead of Directory.Delete: this program is in there too, and rm needs nothing more from it.
        int rc = Exec("/bin/rm", "-rf", Path.Combine(User, "Applications", "SampleKompass.app"), home);
        Console.WriteLine(rc == 0 ? "SampleKompass is removed. You can close this window." : "Some files could not be removed (see above).");
        return rc;
    }

    static int Exec(string exe, params string[] args)
    {
        using var p = Process.Start(new ProcessStartInfo(exe, args) { UseShellExecute = false, WorkingDirectory = "/" })!;
        p.WaitForExit();
        return p.ExitCode;
    }
}
