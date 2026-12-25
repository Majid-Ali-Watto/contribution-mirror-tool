"""Desktop notifications on Linux, macOS and Windows. Always optional: a missing tool is silently ignored."""
import subprocess
import sys

from .gitutil import child_env


# Windows: the title and message reach PowerShell through these variables, never inside the script text. PowerShell
# also ends a '...' string at the typographic quotes (U+2018-U+201B), so escaping ' alone is not enough: a folder named
# "Alex’s work" in the message would end the string and the rest would run as code.
WIN_TITLE, WIN_MESSAGE = "MIRROR_NOTIFY_TITLE", "MIRROR_NOTIFY_MESSAGE"
WIN_SCRIPT = ("Add-Type -AssemblyName System.Windows.Forms; $n = New-Object System.Windows.Forms.NotifyIcon; "
              "$n.Icon = [System.Drawing.SystemIcons]::Information; $n.Visible = $true; "
              f"$n.ShowBalloonTip(10000, $env:{WIN_TITLE}, $env:{WIN_MESSAGE}, 'Info'); Start-Sleep -Seconds 11; "
              "$n.Dispose()")


def command(title, message, urgent=False, platform=None):
    """(command, extra environment) that shows a notification on this platform, or (None, {}) if there is no known
    way. The text is never part of a script that is parsed (Windows), or is escaped for the one string it is in
    (macOS), or follows `--` so it cannot be read as an option (Linux)."""
    platform = platform or sys.platform
    if platform.startswith("linux"):
        return ["notify-send", "-u", "critical" if urgent else "normal", "-a", "git-contribution-mirror", "--", title,
                message], {}
    if platform == "darwin":
        esc = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')
        return ["osascript", "-e", f'display notification "{esc(message)}" with title "{esc(title)}"'], {}
    if platform in ("win32", "cygwin"):
        return (["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", WIN_SCRIPT],
                {WIN_TITLE: title, WIN_MESSAGE: message})
    return None, {}


def notify(title, message, urgent=False):
    """Show a notification. Never raises, never blocks the run (Windows' balloon needs a few seconds alive)."""
    cmd, extra = command(title, message, urgent)
    if not cmd:
        return
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={**child_env(), **extra})
    except OSError:
        pass
