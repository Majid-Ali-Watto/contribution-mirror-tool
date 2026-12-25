# PyInstaller build of the desktop app: one folder (--onedir), never one file. A one-file program unpacks itself to a
# temporary folder on every start, and this program is started often (every sync from the page, every scheduled run).
# Run it through packaging/build.py, which also makes the installer.
#
#   Linux    dist/git-contribution-mirror/git-contribution-mirror
#   Windows  dist/git-contribution-mirror/git-contribution-mirror.exe     (console: the command line, and the page's runs)
#            dist/git-contribution-mirror/git-contribution-mirror-w.exe   (no console: the app menu entry, scheduled runs)
#   macOS    dist/Git Contribution Mirror.app  (Contents/MacOS/git-contribution-mirror is the command)
import os
import sys

from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.dirname(SPECPATH)
SRC = os.path.join(ROOT, "src")
PKG = os.path.join(SRC, "contribution_mirror")
sys.path.insert(0, SRC)
from contribution_mirror import __version__  # noqa: E402

a = Analysis(
    [os.path.join(SRC, "mirror.py")],
    pathex=[SRC],
    datas=[(os.path.join(PKG, "ui_static"), "contribution_mirror/ui_static"),
           (os.path.join(PKG, "templates"), "contribution_mirror/templates")],
    # Subcommands and providers are imported inside functions; list them all so none is left out.
    hiddenimports=collect_submodules("contribution_mirror"),
    # Standard-library parts the tool never uses: a smaller download.
    excludes=["tkinter", "turtle", "turtledemo", "idlelib", "pydoc_data", "lib2to3", "unittest", "test", "ensurepip",
              "venv", "distutils", "xmlrpc", "curses", "sqlite3", "pydoc"],
    noarchive=False,
)
pyz = PYZ(a.pure)
# Unbuffered (python -u): the page shows a run's output as it is printed. The built program never reads PYTHON*
# variables or the current folder for modules, as python -I would not.
options = [("u", None, "OPTION")]


def program(name, console):
    return EXE(pyz, a.scripts, options, exclude_binaries=True, name=name, console=console, strip=False, upx=False,
               codesign_identity=None, entitlements_file=None)


programs = [program("git-contribution-mirror", console=sys.platform != "darwin")]
if sys.platform == "win32":
    programs.append(program("git-contribution-mirror-w", console=False))

folder = COLLECT(*programs, a.binaries, a.datas, strip=False, upx=False, name="git-contribution-mirror")

if sys.platform == "darwin":
    app = BUNDLE(
        folder,
        name="Git Contribution Mirror.app",
        bundle_identifier="dev.git-contribution-mirror",
        version=__version__,
        info_plist={
            "CFBundleShortVersionString": __version__,
            "CFBundleVersion": __version__,
            # No Dock icon: the app is a local web page in your browser, stopped with Quit on the page.
            "LSUIElement": True,
            "NSHumanReadableCopyright": "MIT License",
        },
    )
