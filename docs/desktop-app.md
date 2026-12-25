# Desktop app

The same tool, installed like any other app: no Python needed. It opens the [setup and sync page](gui.md) in your
browser, and every command of the [command line](usage.md) works with it too.

You still need **git** (the tool reads your repos with it). [Platforms](platforms.md) says how to install it.

## Installing

Download the installer for your system from the project's GitHub **Releases** page:

| System | File | Install |
| --- | --- | --- |
| Windows 10/11 (x64) | `git-contribution-mirror-<version>-windows-x86_64-setup.exe` | Run it. It installs for your user only (no administrator rights). |
| macOS, Apple silicon | `git-contribution-mirror-<version>-macos-arm64.dmg` | Open it and drag **Git Contribution Mirror** to Applications. |
| macOS, Intel | `git-contribution-mirror-<version>-macos-x86_64.dmg` | The same. |
| Ubuntu 22.04+, Debian 12+ (x64) | `git-contribution-mirror_<version>_amd64.deb` | `sudo apt install ./git-contribution-mirror_<version>_amd64.deb` |

Then open **Git Contribution Mirror** from the Start menu, Launchpad or the app menu. The page opens in a window of its own (Chrome, Edge, Brave or Chromium; else a browser tab).
**Quit** at the top of the page stops it. Automatic runs keep working while it is stopped.

The installers are not signed yet, so the system warns you the first time:

- **Windows**: SmartScreen says "Windows protected your PC". Click **More info**, then **Run anyway**.
- **macOS**: "Apple could not verify…". Open **System Settings → Privacy & Security**, and click **Open Anyway** next to
  the message about Git Contribution Mirror.

## On the command line

| System | Command |
| --- | --- |
| Linux | `git-contribution-mirror sync` (the `.deb` puts it on your PATH) |
| macOS | `"/Applications/Git Contribution Mirror.app/Contents/MacOS/git-contribution-mirror" sync` |
| Windows | `"%LOCALAPPDATA%\Programs\Git Contribution Mirror\git-contribution-mirror.exe" sync` |

Started with no command, the app opens the page (`ui`).

## Settings, updates and uninstalling

- The app reads the same settings file and project list as the other ways of running the tool, in your per-user
  folders ([where the files are](configuration.md#where-the-files-are)). An existing setup is picked up as it is.
- **Updating**: install the new version over the old one. Automatic runs keep working, because the program stays at the
  same path.
- **Uninstalling** keeps your settings, logs and kept clones.
  - Windows and Linux (.deb): the uninstaller turns off automatic runs first.
  - macOS: turn them off before uninstalling, on the page's **Schedule** tab or with
    `git-contribution-mirror schedule uninstall`. Otherwise they would try to start a program that is no longer there.

## Building the installers (maintainers)

PyInstaller builds a folder app for each system (`--onedir`, never one file: one file would unpack itself again on
every run). `packaging/build.py` then wraps it in that system's installer. PyInstaller cannot build for another
system, so each system builds its own:

```bash
python -m pip install --require-hashes -r packaging/requirements-build.txt   # PyInstaller, pinned with hashes
python packaging/build.py                                                    # writes dist/installers/
```

On Linux and macOS, `make app` does both steps, with the build tools in `.venv-build/`. For the `.deb` there are
also `make deb-info`, `make deb-install`, `make deb-remove` and `make app-clean` (`make help` describes each).

The build needs `dpkg-deb` on Linux, `hdiutil` on macOS (part of macOS) and [Inno Setup 6](https://jrsoftware.org/isinfo.php)
on Windows. `build/` and `dist/` are the only folders it writes.

**Releasing**: bump `__version__` and add its `CHANGELOG.md` entry, then push a tag `v<version>`.
`.github/workflows/release.yml` builds the four installers on GitHub's machines. It checks that the tag matches the
version, then creates a **draft** release with them. Check the draft, then publish it. To build without releasing, run
the workflow from the Actions tab; the installers are in the run's artifacts.

To update PyInstaller, change `packaging/requirements-build.in`, then regenerate the pinned list:
`uv pip compile packaging/requirements-build.in --universal --generate-hashes --python-version 3.13 --no-header -o packaging/requirements-build.txt`.
