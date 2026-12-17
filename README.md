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
| Launching the app and UI | Builds in CI; not yet run on a real Mac | Builds and starts in CI; not yet run on a real desktop |
| Packaging | `.app` built in CI, not yet run | `.deb` built and started here (amd64) |
| Encrypted account storage | Still uses the host and user key on this branch; the hardware-tied key is in the next PR | Same as macOS |
| Native data folder | Implemented: `~/Library/Application Support/Evanovar/RobloxAccountManager/AccountManagerData` | Implemented: `$XDG_DATA_HOME/Evanovar/RobloxAccountManager/AccountManagerData` (default `~/.local/share/...`) |
| Launching Roblox games | Via `open` on the `roblox-player:` link (unverified on a real Mac) | Via `xdg-open` and Sober (unverified) |
| Multi-instance, anti-AFK, window tools | Removed; not reimplemented | Removed; not reimplemented |

Treat "Implemented" as code that exists but has not been checked on that platform. Nothing has been run on macOS yet.

## Packages

Prebuilt packages are attached to each `v*` tag in the release workflow:

- **macOS (Apple Silicon):** `Evanovar-RAM-<version>-macos-arm64.zip` with `Evanovar RAM.app`. The app is ad-hoc signed and not notarised, so the first launch needs right-click → Open.
- **Ubuntu 24.04 (amd64):** `evanovar-ram_<version>_amd64.deb`. Install with `sudo apt install ./evanovar-ram_*.deb`. For the Roblox launch step, install Sober (Flatpak `org.vinegarhq.Sober`).

To build them yourself: `bash packaging/build-macos-app.sh` on an Apple Silicon Mac, or `bash packaging/build-linux-deb.sh` on Ubuntu amd64.

## Run from source

Requirements:
- macOS 14 (Sonoma) or newer, or Ubuntu 24.04 or newer (the locked PySide6 Linux wheels need glibc 2.39)
- Python 3.15 (uv installs it automatically)
- [uv](https://docs.astral.sh/uv/) 0.13.0 or newer
- Git

Then:

```bash
git clone https://github.com/Belugafan7516/RobloxAccountManager-port.git
cd RobloxAccountManager-port
uv sync --locked
uv run python src/main.py
```

Use a dedicated profile folder with `--data-dir /path/to/folder` or the `RAM_DATA_DIR` environment variable. Otherwise the native data folder above is used. The `--data-dir` argument wins over `RAM_DATA_DIR`, which wins over the native default.

## Development

Run the test suite with:

```bash
QT_QPA_PLATFORM=offscreen uv run --python 3.15 python scripts/run_tests.py --all
```

On this branch the suite still contains Windows-only tests (pywin32 imports and Windows paths). The Windows removal in the next PR deletes them. Use `--suite unit`, `--suite ui`, or `--suite integration` to run one group. Use `QT_QPA_PLATFORM=offscreen` on headless machines.

[Report a bug](https://github.com/Belugafan7516/RobloxAccountManager-port/issues) · [Report a security issue privately](SECURITY.md)

## Upstream

This fork tracks [evanovar/RobloxAccountManager](https://github.com/evanovar/RobloxAccountManager), which ships signed Windows releases. Those releases, their code signing policy and their privacy policy belong to the upstream project and don't apply to this port.

---

Evanovar RAM is an independent project inspired by ic3w0lf22's Roblox Account Manager. This port is licensed under GPL-3.0, like the upstream project (see [LICENSE](LICENSE)).
