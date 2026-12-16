"""
features/account_actions.py
Logic for all account related actions
"""

from __future__ import annotations

import json
import os
import threading
import time
import re
import requests


from typing import Callable
from classes.operation_result import OperationResult, ensure_result, unexpected_result
from classes.roblox_api import RobloxAPI
import features.browsers as browsers_mod
import features.presence as presence_mod
import features.settings_store as settings_store_mod
from utils.app_paths import get_data_dir
from utils.atomic_io import quarantine_corrupt, write_json_atomic
from utils.process_control import terminate_process_tree

# Paths
_DATA_DIR = get_data_dir()
_RECENT_GAMES_FILE = os.path.join(_DATA_DIR, "recent_games.json")
_RECENT_GAMES_LOCK = threading.RLock()

# Recent games
def get_recent_games_limit(settings: dict | None = None) -> int:
    if settings is None:
        settings = load_ui_settings()
    try:
        limit = int(settings.get("max_recent_games", 10))
    except (TypeError, ValueError, OverflowError):
        return 10
    return max(5, min(50, limit))


def _load_recent_games_unlocked() -> list[dict]:
    try:
        if os.path.exists(_RECENT_GAMES_FILE):
            with open(_RECENT_GAMES_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
            quarantine_corrupt(_RECENT_GAMES_FILE)
    except ValueError:
        quarantine_corrupt(_RECENT_GAMES_FILE)
    except Exception:
        pass
    return []


def load_recent_games() -> list[dict]:
    with _RECENT_GAMES_LOCK:
        games = _load_recent_games_unlocked()
        limited = games[:get_recent_games_limit()]
        if len(limited) < len(games):
            try:
                write_json_atomic(_RECENT_GAMES_FILE, limited, prefix=".recent_games.")
            except OSError as exc:
                print(f"[WARNING] Recent games history could not be trimmed: {exc}")
        return limited


def save_recent_game(place_id: str, name: str, private_server: str = "") -> None:
    if not place_id:
        return
    with _RECENT_GAMES_LOCK:
        games = [
            g for g in _load_recent_games_unlocked()
            if not (str(g.get("place_id")) == str(place_id)
                    and str(g.get("private_server", "")) == str(private_server))
        ]
        games.insert(0, {
            "place_id": place_id,
            "name": name,
            "private_server": private_server,
            "private": bool(private_server),
        })
        write_json_atomic(_RECENT_GAMES_FILE, games[:get_recent_games_limit()], prefix=".recent_games.")


def remove_recent_game(place_id: str, private_server: str = "") -> None:
    with _RECENT_GAMES_LOCK:
        games = _load_recent_games_unlocked()
        remaining = [
            game for game in games
            if not (str(game.get("place_id")) == str(place_id)
                    and str(game.get("private_server", "")) == str(private_server))
        ]
        if len(remaining) != len(games):
            write_json_atomic(_RECENT_GAMES_FILE, remaining[:get_recent_games_limit()], prefix=".recent_games.")

# UI settings persistence

def load_ui_settings() -> dict:
    return settings_store_mod.load()


def get_ui_setting(key: str, default=None):
    return settings_store_mod.get(key, default)


def save_ui_setting(key: str, value) -> None:
    settings_store_mod.save(key, value)


# Game name lookup
def fetch_game_name(place_id: str) -> str:
    try:
        name = RobloxAPI.get_game_name(str(place_id))
        if name:
            return name
    except Exception as e:
        print(f"[ERROR] Failed to fetch game name for place {place_id}: {e}")
    return ""


# Launch / join
def _batch_launch_result(
    action: str,
    total: int,
    success_count: int,
    failures: list[tuple[str, OperationResult]],
) -> OperationResult:
    failures = list(failures)
    summary = f"{action} {success_count}/{total} accounts."
    if not failures:
        return OperationResult.success(summary)

    detail = "\n".join(
        f"{username}: {result.code} - {result.message}"
        for username, result in failures
    )
    if success_count:
        return OperationResult.failure(
            "PARTIAL_LAUNCH_FAILURE",
            "Some Accounts Failed to Launch",
            summary,
            detail=detail,
        )

    first_result = failures[0][1]
    return OperationResult.failure(
        first_result.code or "ROBLOX_LAUNCH_FAILED",
        first_result.title or "Roblox Could Not Start",
        first_result.message or "Roblox could not be launched.",
        detail=detail,
        retryable=first_result.retryable,
    )


def get_launch_delay_seconds(settings: dict | None = None) -> float:
    if settings is None:
        settings = load_ui_settings()
    try:
        delay = float(settings.get("launch_delay_seconds", 0.5))
    except (TypeError, ValueError):
        return 0.5
    if delay != delay:
        return 0.5
    return max(0.0, min(300.0, delay))


def _wait_between_launches(
    index: int,
    total: int,
    delay: float,
    next_username: str,
) -> None:
    if index >= total - 1 or delay <= 0:
        return
    print(
        f"[INFO] Waiting {delay:g}s before launching {next_username}..."
    )
    time.sleep(delay)


def join_place(manager, username: str, place_id: str, private_server_key: str = "", on_done: Callable[[bool, str], None] = lambda *_: None) -> None:
    S = load_ui_settings()
    launcher = S.get("roblox_launcher", "default")
    custom_path = S.get("custom_roblox_launcher_path", "")
    print(f"[INFO] join_place: {username} -> place {place_id} (launcher={launcher}, ps={bool(private_server_key)})")
    def _worker():
        try:
            result = ensure_result(manager.launch_roblox(
                username, place_id,
                private_server_id=private_server_key or "",
                launcher_preference=launcher,
                custom_launcher_path=custom_path,
            ))
            print(f"[{'SUCCESS' if result else 'ERROR'}] join_place {username}: {'OK' if result else 'FAIL'}")
            on_done(bool(result), result)
        except Exception as exc:
            print(f"[ERROR] join_place exception for {username}: {exc}")
            result = unexpected_result(f"Joining place for {username}", exc)
            on_done(False, result)

    threading.Thread(target=_worker, daemon=True, name=f"join-{username}").start()


def join_place_all(manager, usernames: list[str], place_id: str, private_server_key: str = "", on_done: Callable[[bool, str], None] = lambda *_: None) -> None:
    S = load_ui_settings()
    launcher = S.get("roblox_launcher", "default")
    custom_path = S.get("custom_roblox_launcher_path", "")
    launch_delay = get_launch_delay_seconds(S)
    print(f"[INFO] join_place_all: {len(usernames)} accounts -> place {place_id}")
    def _worker():
        success = 0
        failures: list[tuple[str, OperationResult]] = []
        for index, u in enumerate(usernames):
            try:
                result = ensure_result(manager.launch_roblox(
                    u, place_id,
                    private_server_id=private_server_key or "",
                    launcher_preference=launcher,
                    custom_launcher_path=custom_path,
                ))
                if result:
                    success += 1
                else:
                    failures.append((u, result))
                print(f"[{'SUCCESS' if result else 'ERROR'}] join_place_all {u}: {'OK' if result else 'FAIL'}")
            except Exception as exc:
                print(f"[ERROR] join_place_all {u}: {exc}")
                failures.append((u, unexpected_result(f"Joining place for {u}", exc)))
            if index < len(usernames) - 1:
                _wait_between_launches(
                    index,
                    len(usernames),
                    launch_delay,
                    usernames[index + 1],
                )
        result = _batch_launch_result(
            "Joined",
            len(usernames),
            success,
            failures,
        )
        print(f"[INFO] join_place_all done: {result.message}")
        on_done(bool(result), result)

    threading.Thread(target=_worker, daemon=True, name="join-all").start()


def join_vip_server(manager, username: str, vip_url: str, on_done: Callable[[bool, str], None] = lambda *_: None) -> None:
    S = load_ui_settings()
    launcher = S.get("roblox_launcher", "default")
    custom_path = S.get("custom_roblox_launcher_path", "")
    print(f"[INFO] join_vip_server: {username} -> {vip_url}")
    def _worker():
        try:
            result = ensure_result(manager.launch_roblox(
                username, "",
                private_server_id=vip_url,
                launcher_preference=launcher,
                custom_launcher_path=custom_path,
            ))
            print(f"[{'SUCCESS' if result else 'ERROR'}] join_vip_server {username}: {'OK' if result else 'FAIL'}")
            on_done(bool(result), result)
        except Exception as exc:
            print(f"[ERROR] join_vip_server {username}: {exc}")
            result = unexpected_result(f"Joining VIP server for {username}", exc)
            on_done(False, result)

    threading.Thread(target=_worker, daemon=True, name=f"vip-{username}").start()


def add_account(manager, cookie: str, on_done: Callable[[bool, str], None] = lambda *_: None) -> None:
    def _worker():
        try:
            result = manager.import_cookie_account_result(cookie)
            if result:
                on_done(True, str(result.data or result.message))
            else:
                on_done(False, result)
        except Exception as exc:
            print(f"[ERROR] add_account: {exc}")
            on_done(False, unexpected_result("Importing cookie", exc))

    threading.Thread(target=_worker, daemon=True, name="add-account-cookie").start()


def _split_cookie_bundle(cookie_blob: str) -> list[str]:
    marker = "_|WARNING:-"
    if not cookie_blob:
        return []

    text = cookie_blob.strip().strip('"').strip("'")
    if marker not in text:
        return [text] if text else []

    parts: list[str] = []
    matches = list(re.finditer(re.escape(marker), text))
    for idx, match in enumerate(matches):
        start = match.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        cookie = text[start:end].strip().strip('"').strip("'")
        if cookie.startswith(marker):
            parts.append(cookie)

    if parts:
        return parts

    return [text]


def remove_account(manager, username: str) -> tuple[bool, str]:
    try:
        ok = manager.delete_account(username)
        if ok:
            return True, ""
        return False, f"Account '{username}' not found"
    except Exception as e:
        return False, str(e)


def get_account_note(manager, username: str) -> str:
    try:
        return manager.get_account_note(username) or ""
    except Exception:
        return ""

def get_note(manager, username: str) -> str:
    return get_account_note(manager, username)

def set_account_note(manager, username: str, note: str) -> None:
    try:
        manager.set_account_note(username, note)
    except Exception:
        pass


def set_note(manager, username: str, note: str) -> None:
    set_account_note(manager, username, note)

# Encryption status badge
def get_encryption_status(manager) -> tuple[str, str]:
    try:
        if manager.encryption_config.is_encryption_enabled():
            method = manager.encryption_config.get_encryption_method()
            if method == "hardware":
                return "[HARDWARE ENCRYPTED]", "#90EE90"
            elif method == "password":
                return "[PASSWORD ENCRYPTED]", "#87CEEB"
        return "[NOT ENCRYPTED]", "#FFB6C1"
    except Exception:
        return "", ""


# Additional launch/join actions
def launch_home(manager, username: str | list[str], on_done: Callable[[bool, str], None] = lambda *_: None) -> None:
    usernames = [username] if isinstance(username, str) else list(username)
    usernames = [u for u in usernames if u]
    if not usernames:
        on_done(False, OperationResult.failure(
            "NO_ACCOUNT_SELECTED",
            "No Account Selected",
            "Select at least one account before launching Roblox Home.",
        ))
        return
    S = load_ui_settings()
    launcher = S.get("roblox_launcher", "default")
    custom_path = S.get("custom_roblox_launcher_path", "")
    launch_delay = get_launch_delay_seconds(S)
    def _worker():
        if len(usernames) == 1:
            account = usernames[0]
            try:
                result = ensure_result(
                    manager.launch_roblox(
                        account,
                        "",
                        "",
                        launcher_preference=launcher,
                        custom_launcher_path=custom_path,
                    ),
                    failure_code="ROBLOX_LAUNCH_FAILED",
                    failure_title="Roblox Could Not Start",
                    failure_message="Roblox could not be launched.",
                )
                on_done(bool(result), result)
            except Exception as exc:
                result = unexpected_result(
                    f"Launching Roblox Home for {account}",
                    exc,
                )
                on_done(False, result)
            return

        success = 0
        failures: list[tuple[str, OperationResult]] = []
        for index, account in enumerate(usernames):
            try:
                result = ensure_result(
                    manager.launch_roblox(
                        account,
                        "",
                        "",
                        launcher_preference=launcher,
                        custom_launcher_path=custom_path,
                    ),
                    failure_code="ROBLOX_LAUNCH_FAILED",
                    failure_title="Roblox Could Not Start",
                    failure_message="Roblox could not be launched.",
                )
                if result:
                    success += 1
                else:
                    failures.append((account, result))
                print(
                    f"[{'SUCCESS' if result else 'ERROR'}] "
                    f"launch_home {account}: {'OK' if result else 'FAIL'}"
                )
            except Exception as exc:
                print(f"[ERROR] launch_home {account}: {exc}")
                failures.append((
                    account,
                    unexpected_result(
                        f"Launching Roblox Home for {account}",
                        exc,
                    ),
                ))
            if index < len(usernames) - 1:
                _wait_between_launches(
                    index,
                    len(usernames),
                    launch_delay,
                    usernames[index + 1],
                )

        result = _batch_launch_result(
            "Launched Roblox Home for",
            len(usernames),
            success,
            failures,
        )
        print(f"[INFO] launch_home done: {result.message}")
        on_done(bool(result), result)
    threading.Thread(target=_worker, daemon=True, name="launch-home").start()
# username joining
def join_user(manager, usernames: list[str] | str, target_username: str, on_done: Callable[[bool, str], None] = lambda *_: None) -> None:
    if isinstance(usernames, str):
        usernames = [usernames]
    print(f"[INFO] join_user: {len(usernames)} accounts -> join {target_username}")

    def _worker():
        try:
            target_user_id = RobloxAPI.get_user_id_from_username(target_username)
            if not target_user_id:
                msg = f"Could not find user ID for '{target_username}'."
                print(f"[WARNING] join_user: {msg}")
                on_done(False, OperationResult.failure(
                    "TARGET_USER_NOT_FOUND",
                    "Roblox User Not Found",
                    msg,
                ))
                return

            first_acc_data = manager.accounts.get(usernames[0], {})
            cookie = first_acc_data.get("cookie", "")
            if not cookie:
                msg = f"No cookie found for account {usernames[0]} to check presence."
                print(f"[WARNING] join_user: {msg}")
                on_done(False, OperationResult.failure(
                    "COOKIE_MISSING",
                    "Account Cookie Missing",
                    msg,
                ))
                return

            presence = RobloxAPI.get_player_presence(target_user_id, cookie)
            if not presence:
                msg = f"Could not fetch presence data for {target_username}."
                print(f"[WARNING] join_user: {msg}")
                on_done(False, OperationResult.failure(
                    "PRESENCE_REQUEST_FAILED",
                    "Presence Could Not Be Checked",
                    msg,
                    retryable=True,
                ))
                return

            if not presence.get("in_game", False):
                msg = f"{target_username} is not in a game."
                print(f"[WARNING] join_user: {msg}")
                on_done(False, OperationResult.failure(
                    "TARGET_NOT_IN_GAME",
                    "User Is Not In Game",
                    msg,
                ))
                return

            place_id = str(presence.get("place_id", "") or "")
            game_id  = str(presence.get("game_id",  "") or "")

            if not place_id:
                msg = f"{target_username} is in a game, but their Place ID is hidden."
                print(f"[WARNING] join_user: {msg}")
                on_done(False, OperationResult.failure(
                    "TARGET_PLACE_HIDDEN",
                    "Place ID Is Hidden",
                    msg,
                ))
                return

            S = load_ui_settings()
            launcher = S.get("roblox_launcher", "default")
            custom_path = S.get("custom_roblox_launcher_path", "")

            success = 0
            failures: list[tuple[str, OperationResult]] = []
            launch_delay = get_launch_delay_seconds(S)
            for index, u in enumerate(usernames):
                try:
                    result = ensure_result(manager.launch_roblox(
                        u, place_id,
                        job_id=game_id,
                        launcher_preference=launcher,
                        custom_launcher_path=custom_path,
                    ))
                    if result:
                        success += 1
                    else:
                        failures.append((u, result))
                    print(f"[{'SUCCESS' if result else 'ERROR'}] join_user {u}: {'OK' if result else 'FAIL'}")
                except Exception as exc:
                    print(f"[ERROR] join_user {u}: {exc}")
                    failures.append((u, unexpected_result(f"Joining user with {u}", exc)))
                if index < len(usernames) - 1:
                    _wait_between_launches(
                        index,
                        len(usernames),
                        launch_delay,
                        usernames[index + 1],
                    )

            result = _batch_launch_result(
                "Joined",
                len(usernames),
                success,
                failures,
            )
            print(f"[INFO] join_user done: {result.message}")
            on_done(bool(result), result)
        except Exception as exc:
            print(f"[ERROR] join_user exception: {exc}")
            result = unexpected_result("Joining Roblox user", exc)
            on_done(False, result)

    threading.Thread(target=_worker, daemon=True, name="joinplayer-all").start()
# jobid joining
def join_job_id(manager, usernames: list[str] | str, place_id: str, job_id: str, on_done: Callable[[bool, str], None] = lambda *_: None) -> None:
    if isinstance(usernames, str):
        usernames = [usernames]

    S = load_ui_settings()
    launcher = S.get("roblox_launcher", "default")
    custom_path = S.get("custom_roblox_launcher_path", "")
    launch_delay = get_launch_delay_seconds(S)
    print(f"[INFO] join_job_id: {len(usernames)} accounts -> place {place_id} job {job_id}")

    def _worker():
        success = 0
        failures: list[tuple[str, OperationResult]] = []
        for index, u in enumerate(usernames):
            try:
                result = ensure_result(manager.launch_roblox(
                    u, place_id,
                    job_id=job_id,
                    launcher_preference=launcher,
                    custom_launcher_path=custom_path,
                ))
                if result:
                    success += 1
                else:
                    failures.append((u, result))
                print(f"[{'SUCCESS' if result else 'ERROR'}] join_job_id {u}: {'OK' if result else 'FAIL'}")
            except Exception as exc:
                print(f"[ERROR] join_job_id {u}: {exc}")
                failures.append((u, unexpected_result(f"Joining Job ID with {u}", exc)))
            if index < len(usernames) - 1:
                _wait_between_launches(
                    index,
                    len(usernames),
                    launch_delay,
                    usernames[index + 1],
                )
        result = _batch_launch_result(
            "Joined",
            len(usernames),
            success,
            failures,
        )
        print(f"[INFO] join_job_id done: {result.message}")
        on_done(bool(result), result)

    threading.Thread(target=_worker, daemon=True, name="jobjoin-all").start()
# small server joining
def join_small_server(manager, usernames: list[str] | str, place_id: str, on_done: Callable[[bool, str], None] = lambda *_: None) -> None:
    if isinstance(usernames, str):
        usernames = [usernames]

    print(f"[INFO] join_small_server: {len(usernames)} accounts -> place {place_id}")

    def _worker():
        try:
            servers_url = (
                f"https://games.roblox.com/v1/games/{place_id}/servers/Public"
                "?sortOrder=Asc&limit=100"
            )
            resp = requests.get(servers_url, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            servers = data.get("data", [])
            joinable = [s for s in servers if s.get("playing", 0) < s.get("maxPlayers", 1)]
            if not joinable:
                print(f"[WARNING] join_small_server: No joinable servers found for place {place_id}")
                on_done(False, OperationResult.failure(
                    "NO_JOINABLE_SERVER",
                    "No Available Server",
                    "No joinable public server was found for this game.",
                    retryable=True,
                ))
                return

            smallest = min(joinable, key=lambda s: s.get("playing", 999))
            job_id = smallest.get("id", "")
            print(f"[INFO] join_small_server: Joining server {job_id} ({smallest.get('playing')}/{smallest.get('maxPlayers')} players)")

            S = load_ui_settings()
            launcher = S.get("roblox_launcher", "default")
            custom_path = S.get("custom_roblox_launcher_path", "")
            launch_delay = get_launch_delay_seconds(S)

            success = 0
            failures: list[tuple[str, OperationResult]] = []
            for index, u in enumerate(usernames):
                try:
                    result = ensure_result(manager.launch_roblox(
                        u, place_id,
                        job_id=job_id,
                        launcher_preference=launcher,
                        custom_launcher_path=custom_path,
                    ))
                    if result:
                        success += 1
                    else:
                        failures.append((u, result))
                    print(f"[{'SUCCESS' if result else 'ERROR'}] join_small_server {u}: {'OK' if result else 'FAIL'}")
                except Exception as exc:
                    print(f"[ERROR] join_small_server {u}: {exc}")
                    failures.append((u, unexpected_result(f"Joining small server with {u}", exc)))
                if index < len(usernames) - 1:
                    _wait_between_launches(
                        index,
                        len(usernames),
                        launch_delay,
                        usernames[index + 1],
                    )

            result = _batch_launch_result(
                "Joined",
                len(usernames),
                success,
                failures,
            )
            print(f"[INFO] join_small_server done: {result.message}")
            on_done(bool(result), result)
        except requests.Timeout as exc:
            result = OperationResult.failure(
                "SERVER_LIST_TIMEOUT",
                "Server List Timed Out",
                "Roblox did not return the server list in time.",
                detail=str(exc),
                retryable=True,
            )
            on_done(False, result)
        except requests.RequestException as exc:
            result = OperationResult.failure(
                "SERVER_LIST_FAILED",
                "Server List Could Not Be Loaded",
                "Roblox could not return the public server list.",
                detail=f"{type(exc).__name__}: {exc}",
                retryable=True,
            )
            on_done(False, result)
        except Exception as exc:
            print(f"[ERROR] join_small_server: {exc}")
            result = unexpected_result("Finding a small server", exc)
            on_done(False, result)

    threading.Thread(target=_worker, daemon=True, name="smalljoin-all").start()

def fetch_game_name_async(place_id: str, on_done: Callable[[str], None] = lambda _: None) -> None:
    def _worker():
        name = fetch_game_name(place_id)
        on_done(name)
    threading.Thread(target=_worker, daemon=True).start()


def import_cookie(manager, cookie: str, on_done: Callable[[bool, str], None] = lambda *_: None) -> None:
    cookies = _split_cookie_bundle(cookie)
    if not cookies:
        on_done(False, "No cookie data provided.")
        return

    if len(cookies) == 1:
        add_account(manager, cookies[0], on_done=on_done)
        return

    def _worker():
        success_count = 0
        imported_users: list[str] = []
        failure_results: list[OperationResult] = []

        for cookie_value in cookies:
            result = manager.import_cookie_account_result(cookie_value, save=False)
            if result:
                success_count += 1
                imported_users.append(str(result.data))
            else:
                failure_results.append(result)

        if success_count:
            manager.save_accounts()

        if success_count:
            summary = f"Imported {success_count}/{len(cookies)} account(s)."
            if imported_users:
                summary += " " + ", ".join(imported_users)
            on_done(True, summary)
        else:
            result = failure_results[0] if failure_results else OperationResult.failure(
                "COOKIE_IMPORT_FAILED",
                "Cookie Import Failed",
                f"Failed to import {len(cookies)} cookie(s).",
            )
            on_done(False, result)

    threading.Thread(target=_worker, daemon=True, name="add-account-cookie-batch").start()


def parse_user_pass_file(path: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line or ":" not in line:
                    continue
                username, password = line.split(":", 1)
                username = username.strip()
                password = password.strip()
                if username and password:
                    pairs.append((username, password))
    except Exception as e:
        print(f"[ERROR] Failed to read User:Pass file: {e}")
    return pairs


def _build_login_script(username: str, password: str) -> str:
    return f"""
    (function() {{
        function setNativeValue(el, value) {{
            var proto = Object.getPrototypeOf(el);
            var setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
            setter.call(el, value);
            el.dispatchEvent(new Event('input', {{ bubbles: true }}));
        }}
        function tryFill(attemptsLeft) {{
            var userEl = document.getElementById('login-username');
            var passEl = document.getElementById('login-password');
            var btn = document.getElementById('login-button');
            if (userEl && passEl && btn) {{
                setNativeValue(userEl, {json.dumps(username)});
                setNativeValue(passEl, {json.dumps(password)});
                setTimeout(function() {{ btn.click(); }}, 300);
                return;
            }}
            if (attemptsLeft > 0) {{
                setTimeout(function() {{ tryFill(attemptsLeft - 1); }}, 250);
            }}
        }}
        tryFill(20);
    }})();
    """

IMPORT_BATCH_MIN = 1
IMPORT_BATCH_MAX = 5
IMPORT_BATCH_SIZE = IMPORT_BATCH_MAX
IMPORT_BATCH_SETTING = "import_browser_count"


def get_import_batch_size(settings: dict | None = None) -> int:
    settings = settings if isinstance(settings, dict) else {}
    try:
        value = int(settings.get(IMPORT_BATCH_SETTING, IMPORT_BATCH_SIZE))
    except (TypeError, ValueError):
        return IMPORT_BATCH_SIZE
    return max(IMPORT_BATCH_MIN, min(IMPORT_BATCH_MAX, value))


def import_user_pass(manager, pairs: list[tuple[str, str]], on_done: Callable[[bool, str], None] = lambda *_: None) -> None:
    if not pairs:
        on_done(False, "No username:password pairs provided.")
        return

    browser_result = get_browser_result()
    if not browser_result:
        on_done(False, browser_result)
        return
    browser = browser_result.data.get("browser")

    def _worker():
        success_count = 0
        imported_users: list[str] = []
        failures: list[OperationResult] = []

        batch_size = get_import_batch_size(load_ui_settings())
        for start in range(0, len(pairs), batch_size):
            batch = pairs[start:start + batch_size]
            existing_before = set(manager.accounts.keys())
            try:
                scripts = [_build_login_script(username, password) for username, password in batch]
                add_result = ensure_result(manager.add_account(
                    amount=len(batch),
                    javascript_list=scripts,
                    browser=browser,
                ))
                new_names = set(manager.accounts.keys()) - existing_before
                if new_names:
                    success_count += len(new_names)
                    imported_users.extend(str(name) for name in new_names)
                else:
                    print(f"[ERROR] import_user_pass: batch at {start} failed for all {len(batch)} account(s)")
                    failures.append(add_result)
            except Exception as exc:
                print(f"[ERROR] import_user_pass: batch at {start}: {exc}")
                failures.append(unexpected_result("Importing User:Pass batch", exc))

        if success_count:
            summary = f"Imported {success_count}/{len(pairs)} account(s)."
            if imported_users:
                summary += " " + ", ".join(imported_users)
            on_done(True, summary)
        else:
            result = failures[0] if failures else OperationResult.failure(
                "USER_PASS_IMPORT_FAILED",
                "User:Pass Import Failed",
                f"Failed to import {len(pairs)} account(s).",
            )
            on_done(False, result)

    threading.Thread(target=_worker, daemon=True, name="import-user-pass").start()


def get_browser_result() -> OperationResult:
    S = load_ui_settings()
    browser_type = S.get("browser_type", "chrome")
    return browsers_mod.resolve_browser(browser_type)


def launch_browser_home(
    manager, username: str, stop_event: threading.Event,
    on_done: Callable[[bool, OperationResult], None],
) -> None:
    def _worker():
        if stop_event.is_set():
            return
        driver = None
        try:
            browser = get_browser_result()
            result = manager.open_browser_home(username, browser.data["browser"], stop_event) if browser else browser
            if result:
                driver = result.data
        except Exception as exc:
            result = OperationResult.failure(
                "BROWSER_HOME_FAILED", "Roblox Home Could Not Be Opened",
                "The selected browser could not open Roblox Home.",
                detail=type(exc).__name__,
            )

        try:
            if not stop_event.is_set():
                if result:
                    print(f"[SUCCESS] Opened Browser Home for {username}")
                    on_done(True, OperationResult.success())
                else:
                    on_done(False, result)
            if driver is not None:
                while not stop_event.wait(0.5):
                    try:
                        if not driver.window_handles:
                            break
                    except Exception:
                        break
        finally:
            if driver is not None:
                manager.close_browser_driver(driver)

    threading.Thread(target=_worker, daemon=False, name="launch-browser-home").start()


def add_account_browser(manager, on_done: Callable[[bool, str], None] = lambda *_: None, javascript: str = "") -> None:
    browser_result = get_browser_result()
    if not browser_result:
        on_done(False, browser_result)
        return
    browser = browser_result.data.get("browser")

    def _worker():
        existing_before = set(manager.accounts.keys())
        try:
            result = ensure_result(manager.add_account(
                javascript=javascript or "",
                browser=browser,
            ))
            if result:
                new_names = set(manager.accounts.keys()) - existing_before
                username = next(iter(new_names)) if new_names else "(unknown)"
                on_done(True, str(username))
            else:
                on_done(False, result)
        except Exception as exc:
            print(f"[ERROR] add_account_browser: {exc}")
            on_done(False, unexpected_result("Adding account through browser", exc))
    threading.Thread(target=_worker, daemon=True, name="add-account-browser").start()

def is_roblox_running() -> bool:
    try:
        return bool(presence_mod.get_roblox_processes(force=True))
    except Exception as e:
        print(f"[ERROR] Error checking if Roblox is running: {e}")
    return False


def kill_roblox() -> OperationResult:
    try:
        processes = presence_mod.get_roblox_processes(force=True)
        pids = sorted(processes)
        if not pids:
            return OperationResult.success(
                "No Roblox processes were found.",
                data={"requested": 0, "closed": 0, "remaining": []},
            )

        failed: dict[int, str] = {}
        for pid in pids:
            error = terminate_process_tree(pid)
            if error:
                failed[pid] = error

        remaining: list[int] = []
        for attempt in range(12):
            remaining = sorted(
                presence_mod.get_roblox_processes(force=True)
            )
            if not remaining:
                break
            if attempt < 11:
                time.sleep(0.25)
        closed = len(pids) - len([pid for pid in remaining if pid in pids])
        if remaining:
            detail_lines = [
                f"Remaining PID: {pid}"
                for pid in remaining
            ]
            for pid, detail in failed.items():
                if detail:
                    detail_lines.append(f"PID {pid}: {detail}")
            return OperationResult.failure(
                "ROBLOX_PROCESS_KILL_FAILED",
                "Some Roblox Processes Could Not Be Closed",
                f"Closed {closed} of {len(pids)} Roblox process(es).",
                detail="\n".join(detail_lines),
                retryable=True,
            )

        return OperationResult.success(
            f"Closed {closed} Roblox process(es).",
            data={"requested": len(pids), "closed": closed, "remaining": []},
        )
    except Exception as e:
        print(f"[ERROR] Error closing Roblox processes: {e}")
        return unexpected_result("Closing Roblox processes", e)
