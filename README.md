> [!WARNING]
> **AI-Assisted Port Notice:** Parts of the macOS and Ubuntu compatibility layer (`src/macapi.py` and the platform shims) were developed with AI assistance. Review the source before use, especially the credential storage and process launching code.

<p align="center">
  <img src="assets/icon.png" width="112" height="112" alt="Evanovar RAM icon">
</p>

<h1 align="center">Evanovar RAM (macOS & Ubuntu port)</h1>

<p align="center">
  A native macOS (Apple Silicon) and Ubuntu port of Evanovar RAM, an open-source Roblox account manager.<br>
  Organize accounts, manage encrypted account storage, and browse and join games from the app.
</p>

<p align="center">
  <a href="https://github.com/evanovar/RobloxAccountManager">Upstream (Windows)</a> ·
  <a href="https://www.evanovarram.com/documentation">Upstream documentation</a> ·
  <a href="https://discord.gg/SZaZU8zwZA">Discord</a>
</p>

<p align="center">
  <img src="assets/account-manager.png" width="800" alt="Evanovar RAM showing account groups, per-client memory and CPU usage, game launch controls, and recent games">
</p>

## Status

This port is a work in progress. Windows support is dropped in this fork and there is no prebuilt download; run it from source.

| Area | macOS (arm64) | Ubuntu |
| --- | --- | --- |
| Launching the app and UI | Not yet tested on a real Mac | Not yet tested |
| Encrypted account storage (hardware-tied key) | Implemented (`IOPlatformUUID`), unit-tested on Linux only | Implemented (`/etc/machine-id`), unit-tested |
| Native data folder | Implemented: `~/Library/Application Support/Evanovar/RobloxAccountManager` | Implemented: `$XDG_DATA_HOME/Evanovar/RobloxAccountManager` (default `~/.local/share/...`) |
| Launching Roblox games | Not yet implemented | Not yet implemented |
| Multi-instance (cloned clients) | Not yet implemented | Not yet implemented |

Treat "Implemented" as code that exists but has not been checked on that platform. Nothing has been run on macOS yet.

## Run from source

Requirements:
- Python 3.15 (uv installs it automatically)
- [uv](https://docs.astral.sh/uv/) 0.13.0 or newer
- Git

macOS or Ubuntu:

```bash
git clone https://github.com/Belugafan7516/RobloxAccountManager-port.git
cd RobloxAccountManager-port
uv sync --locked
uv run python src/main.py
```

Use a dedicated profile folder with `--data-dir /path/to/folder` or the `RAM_DATA_DIR` environment variable. Otherwise the native data folder above is used.

## Development

Run the test suite with:

```bash
PYTHONPATH=src:. uv run python -m unittest discover -s tests/unit
```

The full suite is not green on macOS or Ubuntu yet: it currently reports about 38 failures and 24 errors, many from tests that import pywin32 or read Windows paths. Those tests still need to be sorted into Windows-only and portable. Run the tests on a headless machine with `QT_QPA_PLATFORM=offscreen`.

[Report a bug](https://github.com/Belugafan7516/RobloxAccountManager-port/issues) · [Report a security issue privately](SECURITY.md)

## Upstream

This fork tracks [evanovar/RobloxAccountManager](https://github.com/evanovar/RobloxAccountManager), which ships signed Windows releases. Those releases, their code signing policy and their privacy policy belong to the upstream project and don't apply to this port.

---

Evanovar RAM is an independent project inspired by ic3w0lf22's Roblox Account Manager. This port is licensed under GPL-3.0, like the upstream project (see [LICENSE](LICENSE)).
