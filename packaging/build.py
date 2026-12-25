"""Build the desktop app and its installer for the operating system this runs on.

    python -m pip install --require-hashes -r packaging/requirements-build.txt    # the build tools (PyInstaller)
    python packaging/build.py

The installer is written to dist/installers/:
    Linux    git-contribution-mirror_<version>_<arch>.deb      (needs dpkg-deb)
    macOS    git-contribution-mirror-<version>-macos-<arch>.dmg (needs hdiutil, part of macOS)
    Windows  git-contribution-mirror-<version>-windows-<arch>-setup.exe (needs Inno Setup 6: iscc)

Each operating system builds its own: PyInstaller cannot build for another one (.github/workflows/release.yml builds
all of them). Only build/ and dist/ of the project folder are written to. The app itself stays standard library only:
PyInstaller is a build tool, never part of the tool's code."""
import os
import platform
import shutil
import stat
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGING = os.path.join(ROOT, "packaging")
BUILD = os.path.join(ROOT, "build")
DIST = os.path.join(ROOT, "dist")
OUT = os.path.join(DIST, "installers")
APP_NAME = "Git Contribution Mirror"
NAME = "git-contribution-mirror"
OLD_NAME = "contribution-mirror"        # the .deb package's name before: installing the new one replaces it
DESCRIPTION = "Copy the timestamps of your work activity into a personal repo, so your contribution graph shows it"


def version():
    sys.path.insert(0, os.path.join(ROOT, "src"))
    from contribution_mirror import __version__
    return __version__


def arch():
    m = platform.machine().lower()
    return {"amd64": "x86_64", "x64": "x86_64", "aarch64": "arm64"}.get(m, m)


def run(cmd, **kw):
    print("+ " + " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, **kw)


def pyinstaller():
    for d in (BUILD, DIST):
        shutil.rmtree(d, ignore_errors=True)
    run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", DIST,
         "--workpath", os.path.join(BUILD, "pyinstaller"), os.path.join(PACKAGING, f"{NAME}.spec")])


def program():
    """The built command-line program."""
    if sys.platform == "darwin":
        return os.path.join(DIST, f"{APP_NAME}.app", "Contents", "MacOS", NAME)
    return os.path.join(DIST, NAME, NAME + (".exe" if os.name == "nt" else ""))


def smoke_test(ver):
    """The built program starts, finds its package and prints its version: a broken build never becomes an installer."""
    out = subprocess.run([program(), "--version"], check=True, capture_output=True, text=True).stdout.strip()
    if out != f"{NAME} {ver}":
        sys.exit(f"the built program printed {out!r}, expected '{NAME} {ver}'")
    print(f"built program ok: {out}")


# Removing the package (not upgrading: the program keeps its path) turns off every user's automatic runs, which would
# otherwise start a program that is gone. Settings, logs and clones stay.
PRERM = """#!/bin/sh
set -e
[ "$1" = remove ] || exit 0
getent passwd | while IFS=: read -r user _ uid _ _ home _; do
    d="$home/.config/systemd/user"
    [ -f "$d/@NAME@.timer" ] || [ -f "$d/@NAME@.service" ] || continue
    runuser -u "$user" -- env HOME="$home" XDG_RUNTIME_DIR="/run/user/$uid" \\
        /opt/@NAME@/@NAME@ schedule uninstall >/dev/null 2>&1 || true
done
exit 0
"""


def deb(ver):
    """A .deb: the program in /opt/git-contribution-mirror, the command in /usr/bin, an entry in the app menu."""
    deb_arch = {"x86_64": "amd64"}.get(arch(), arch())
    root = os.path.join(BUILD, "deb")
    shutil.rmtree(root, ignore_errors=True)
    opt = os.path.join(root, "opt", NAME)
    shutil.copytree(os.path.join(DIST, NAME), opt, symlinks=True)
    os.makedirs(os.path.join(root, "usr", "bin"))
    os.symlink(f"/opt/{NAME}/{NAME}", os.path.join(root, "usr", "bin", NAME))
    icons = os.path.join(root, "usr", "share", "icons", "hicolor", "scalable", "apps")
    os.makedirs(icons)
    shutil.copy(os.path.join(ROOT, "src", "contribution_mirror", "ui_static", "favicon.svg"), os.path.join(icons, f"{NAME}.svg"))
    apps = os.path.join(root, "usr", "share", "applications")
    os.makedirs(apps)
    with open(os.path.join(apps, f"{NAME}.desktop"), "w", encoding="utf-8") as f:
        f.write(f"[Desktop Entry]\nType=Application\nName={APP_NAME}\nComment={DESCRIPTION}\n"
                f"Exec={NAME} ui\nIcon={NAME}\nTerminal=false\nCategories=Development;\n")
    os.chmod(root, 0o755)
    for dirpath, dirs, files in os.walk(root):          # the same modes whatever the build machine's umask
        for d in dirs:
            os.chmod(os.path.join(dirpath, d), 0o755)
        for n in files:
            p = os.path.join(dirpath, n)
            if not os.path.islink(p):
                executable = os.stat(p).st_mode & stat.S_IXUSR
                os.chmod(p, 0o755 if executable else 0o644)
    size_kb = sum(os.lstat(os.path.join(d, n)).st_size for d, _, ns in os.walk(root) for n in ns) // 1024 + 1
    os.makedirs(os.path.join(root, "DEBIAN"))
    with open(os.path.join(root, "DEBIAN", "control"), "w", encoding="utf-8") as f:
        f.write(f"Package: {NAME}\nVersion: {ver}\nArchitecture: {deb_arch}\n"
                f"Maintainer: Majid Ali <Majid-Ali-Watto@users.noreply.github.com>\n"
                f"Installed-Size: {size_kb}\nDepends: git\nSection: devel\nPriority: optional\n"
                f"Conflicts: {OLD_NAME}\nReplaces: {OLD_NAME}\n"
                f"Description: {DESCRIPTION}\n Desktop app: open {APP_NAME} from the app menu, or run `{NAME}`.\n")
    with open(os.path.join(root, "DEBIAN", "prerm"), "w", encoding="utf-8") as f:
        f.write(PRERM.replace("@NAME@", NAME))
    os.chmod(os.path.join(root, "DEBIAN", "prerm"), 0o755)
    os.makedirs(OUT, exist_ok=True)
    run(["dpkg-deb", "--root-owner-group", "--build", root, os.path.join(OUT, f"{NAME}_{ver}_{deb_arch}.deb")])


def dmg(ver):
    """A .dmg holding the app and a link to /Applications, to drag it there."""
    stage = os.path.join(BUILD, "dmg")
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    run(["cp", "-R", os.path.join(DIST, f"{APP_NAME}.app"), stage])     # cp keeps the app's links and signature
    os.symlink("/Applications", os.path.join(stage, "Applications"))
    os.makedirs(OUT, exist_ok=True)
    run(["hdiutil", "create", "-volname", APP_NAME, "-srcfolder", stage, "-ov", "-format", "UDZO",
         os.path.join(OUT, f"{NAME}-{ver}-macos-{arch()}.dmg")])


def inno(ver):
    """A setup .exe that installs for the current user only (no administrator rights needed)."""
    iscc = shutil.which("iscc") or os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                                                "Inno Setup 6", "ISCC.exe")
    if not os.path.isfile(iscc):
        sys.exit("Inno Setup 6 is needed to make the installer (iscc was not found)")
    run([iscc, f"/DAppVersion={ver}", f"/DSourceDir={os.path.join(DIST, NAME)}", f"/DOutputDir={OUT}",
         f"/DOutputName={NAME}-{ver}-windows-{arch()}-setup", os.path.join(PACKAGING, "windows", f"{NAME}.iss")])


def main():
    ver = version()
    pyinstaller()
    smoke_test(ver)
    if sys.platform.startswith("linux"):
        deb(ver)
    elif sys.platform == "darwin":
        dmg(ver)
    elif os.name == "nt":
        inno(ver)
    else:
        sys.exit(f"no installer for {sys.platform}; the app is in {DIST}")
    for n in sorted(os.listdir(OUT)):
        print(f"installer: {os.path.join(OUT, n)} ({os.path.getsize(os.path.join(OUT, n)) / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
