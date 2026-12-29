// SampleCompass.app: opens the program, which lives in ~/Library/Application Support/SampleCompass, in a Terminal window.
#include <pwd.h>
#include <stdio.h>
#include <unistd.h>

int main(void)
{
    char program[1024];
    struct passwd *user = getpwuid(getuid());
    if (!user) return 1;
    snprintf(program, sizeof program, "%s/Library/Application Support/SampleCompass/SampleCompass", user->pw_dir);
    if (access(program, X_OK) == 0)
        execl("/usr/bin/open", "open", "-a", "Terminal", program, (char *)NULL);
    else
        execl("/usr/bin/osascript", "osascript", "-e",
              "display alert \"SampleCompass is incomplete\" message \"Please run the SampleCompass installer again.\"", (char *)NULL);
    return 1;
}
