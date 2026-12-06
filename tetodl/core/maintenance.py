# Copyright 2026 rannd1nt
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from ..core.domain.config import reset_config
from ..core.domain.env import env
from ..core.domain.history import reset_history
from ..core.domain.registry import registry
from ..utils.console import console
from ..utils.files import TempManager
from ..utils.formatters import color
from ..utils.i18n_keys import Keys


def get_project_root() -> Path:
    return Path(__file__).resolve().parent.parent.parent

def perform_update() -> bool:
    """Update the application — git pull (source) or binary self-destructive update."""

    if env.get("is_binary"):
        return _perform_binary_update()

    # ── Source mode (git clone / git pull) ──
    try:
        root_dir = get_project_root()
        console.proc(Keys.cli.checking_for_updates)
        result = subprocess.run(
            ["git", "pull"], cwd=root_dir, capture_output=True, text=True
        )
        if result.returncode == 0:
            console.ok(Keys.maint.update_successful)
            # Re-install dependencies if venv exists
            pip_exe = str(root_dir / ".venv" / "bin" / "pip")
            if os.path.exists(pip_exe):
                console.proc(Keys.maint.updating_dependencies)
                subprocess.run(
                    [pip_exe, "install", "-r", str(root_dir / "requirements.txt")],
                    cwd=root_dir, capture_output=True
                )
            return True
        else:
            console.err(Keys.maint.update_failed(error=result.stderr))
            return False
    except Exception as e:
        console.err(Keys.maint.update_failed(error=e))
        return False


def _perform_binary_update() -> bool:
    """Self-destructive binary update: download → rename → spawn updater."""
    import tempfile

    from ..constants import APP_VERSION as _app_version
    repo = "rannd1nt/tetodl"
    current_exe = sys.executable

    try:
        console.proc(Keys.cli.checking_for_updates)
        url = f"https://api.github.com/repos/{repo}/releases/latest"
        with urllib.request.urlopen(url, timeout=10) as resp:
            release = json.loads(resp.read())

        tag = release["tag_name"]
        latest_ver = tag.lstrip("v")
        if latest_ver == _app_version:
            console.ok(Keys.maint.already_up_to_date)
            return True

        asset_name = _binary_asset_name()
        asset_url = None
        for a in release["assets"]:
            if a["name"] == asset_name:
                asset_url = a["browser_download_url"]
                break

        if not asset_url:
            console.err(Keys.maint.no_binary_found(asset_name=asset_name))
            return False

        console.proc(Keys.maint.downloading_binary(tag=tag))
        tmp_dir = Path(tempfile.mkdtemp())
        tmp_bin = tmp_dir / asset_name

        urllib.request.urlretrieve(asset_url, tmp_bin)
        os.chmod(tmp_bin, 0o755)

        console.ok(Keys.maint.update_successful)
        _spawn_updater(current_exe, str(tmp_bin))
        return True

    except Exception as e:
        console.err(Keys.maint.update_failed(error=e))
        return False


def _binary_asset_name() -> str:
    import platform
    system = platform.system().lower()
    if system == "windows":
        return "tetodl.exe"
    return "tetodl-linux"


def _spawn_updater(old_exe: str, new_exe: str) -> None:
    """Replace old binary with new binary using platform-appropriate script."""
    import platform

    if platform.system() == "Windows":
        bat_path = Path(old_exe).with_suffix(".update.bat")
        new_dir = str(Path(new_exe).parent)
        # Use ping instead of timeout (timeout fails without a console/stdin under
        # CREATE_NO_WINDOW), and retry move until PyInstaller releases the exe lock.
        bat_content = f"""@echo off
setlocal
for /L %%i in (1,1,15) do (
    ping -n 2 127.0.0.1 >nul
    move /y "{new_exe}" "{old_exe}" >nul 2>&1
    if not errorlevel 1 goto updated
)
goto cleanup
:updated
rmdir /q "{new_dir}" >nul 2>&1
:cleanup
del "%~f0" >nul 2>&1
"""
        bat_path.write_text(bat_content, encoding="utf-8")
        subprocess.Popen(
            ["cmd.exe", "/c", str(bat_path)],
            shell=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    else:
        updater_script = f"""#!/bin/sh
sleep 1
mv -f "{new_exe}" "{old_exe}"
chmod +x "{old_exe}"
exec "{old_exe}" --version
"""
        import tempfile
        script = Path(tempfile.mktemp(suffix=".sh"))
        script.write_text(updater_script)
        os.chmod(script, 0o755)
        subprocess.Popen([str(script)], shell=False)

    sys.exit(0)

def perform_uninstall():
    """Trigger the uninstaller — bash script (source) or self-destruct (binary)."""
    is_binary = getattr(sys, "frozen", False) or env.get("is_binary")
    root_dir = get_project_root()
    script_path = root_dir / "uninstall.sh"

    if not is_binary and not script_path.exists():
        console.err(Keys.maint.uninstaller_script_not_found(path=script_path))
        return

    # Warning Header
    console.warn(Keys.maint.uninstall_warning)
    console.warn(Keys.maint.uninstall_details)
    print()

    try:
        # Opsi Cleanup Data User
        print(f"{color('Do you want to delete configuration & data files?', 'y')}")
        print(f"  {color('[1]', 'y')} No, keep everything (Safe for reinstall)")
        print(f"  {color('[2]', 'y')} Delete Config & Cache ONLY (Keep Registry/Stats)")
        print(f"  {color('[3]', 'r')} Delete EVERYTHING (Full Wipe inc. Registry)")
        print()

        choice = input(f"{color('Choice (1/2/3) > ', 'y')}").strip()

        wipe_mode = "none"
        if choice == '2':
            wipe_mode = "partial"
        elif choice == '3':
            wipe_mode = "full"
        elif choice != '1':
            console.neutral(Keys.maint.invalid_choice_aborting)
            return

        print()
        if wipe_mode == "full":
            console.warn(Keys.maint.alert_permanent_delete)

        confirm = input(f"{color('Are you sure you want to proceed? (y/N) > ', 'y')}").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return

    if confirm != 'y':
        console.neutral(Keys.maint.uninstall_cancelled)
        return

    # --- STOP BACKGROUND DAEMON FIRST ---
    # An orphaned daemon keeps the port bound; stop it so a fresh install
    # (and any new setup) can bind again cleanly.
    try:
        from ..ui.daemon.service import get_service_manager
        console.warn(Keys.maint.stopping_daemon)
        get_service_manager().remove()
    except Exception:
        pass

    # --- EXECUTE CLEANUP DATA ---
    if wipe_mode != "none":
        _cache_dir = Path(env.get("cache_dir"))
        _config_dir = Path(env.get("config_dir"))
        _data_dir = Path(env.get("data_dir"))

        console.warn(Keys.maint.cleaning_user_data)
        try:
            if _cache_dir.exists():
                shutil.rmtree(_cache_dir)
                console.ok(Keys.maint.cache_dir_removed)
            if _config_dir.exists():
                shutil.rmtree(_config_dir)
                console.ok(Keys.maint.config_dir_removed)
            if _data_dir.exists():
                if wipe_mode == "full":
                    shutil.rmtree(_data_dir)
                    console.ok(Keys.maint.data_dir_removed)
                else:
                    history_file = _data_dir / "history.json"
                    if history_file.exists():
                        os.remove(history_file)
                        console.ok(Keys.maint.history_file_removed)
                    console.warn(Keys.maint.registry_kept_safe)
        except Exception as e:
            console.err(Keys.maint.failed_clean_data(error=e))

    # --- FINAL STEP: binary self-destruct or bash uninstaller ---
    if is_binary:
        _spawn_self_destruct()
    else:
        console.warn(Keys.maint.launching_uninstaller)
        try:
            subprocess.run(["chmod", "+x", str(script_path)], check=False)
            sys.stdout.flush()
            subprocess.call(["bash", str(script_path)])
            sys.exit(0)
        except Exception as e:
            console.err(Keys.maint.error_executing_uninstaller(error=e))


def _spawn_self_destruct():
    """Delete the running binary via a temp script, then exit."""
    current_exe = sys.executable
    import platform
    import tempfile

    if platform.system() == "Windows":
        parent_dir = Path(current_exe).parent
        # Clean up User PATH from Windows Registry if installed there
        try:
            import winreg  # type: ignore[import-not-found]
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_ALL_ACCESS) as key:  # type: ignore[attr-defined]
                current_path, ptype = winreg.QueryValueEx(key, "PATH")  # type: ignore[attr-defined]
                parent_str = str(parent_dir)
                paths = [p for p in current_path.split(";") if p and os.path.normpath(p).lower() != os.path.normpath(parent_str).lower()]
                new_path = ";".join(paths)
                winreg.SetValueEx(key, "PATH", 0, ptype, new_path)  # type: ignore[attr-defined]
        except Exception:
            pass

        bat = Path(tempfile.mktemp(suffix=".uninstall.bat"))
        bat.write_text(
            f"""@echo off
timeout /t 1 /nobreak >nul
del /f /q "{current_exe}" >nul 2>nul
rmdir "{parent_dir}" >nul 2>nul
del "%~f0"
"""
        )
        subprocess.Popen(["cmd.exe", "/c", str(bat)],
                         shell=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    else:
        script = Path(tempfile.mktemp(suffix=".uninstall.sh"))
        script.write_text(
            f"""#!/bin/sh
sleep 1
rm -f "{current_exe}"
rm -f "$0"
"""
        )
        os.chmod(script, 0o755)
        subprocess.Popen([str(script)], shell=False)

    sys.exit(0)

def reset_data(targets: list[str]):
    """
    Reset application data based on targets list with smart feedback.
    """
    # 1. Expand 'all' shortcut
    if 'all' in targets:
        targets = ['history', 'cache', 'config', 'registry']

    # 2. Handle CACHE first
    if 'cache' in targets:
        from ..core.domain.cache import reset_cache as _reset_cache

        _cache_dir = env.get("cache_dir")
        _cache_path = env.get("cache_path")
        _temp_dir = env.get("temp_dir")

        has_garbage = False
        cache_root = Path(_cache_dir) / "cache"

        if cache_root.is_dir():
            has_garbage = True

        if not has_garbage and os.path.exists(_cache_path):
            has_garbage = True

        if not has_garbage and os.path.exists(_temp_dir):
            try:
                if len(os.listdir(_temp_dir)) > 0:
                    has_garbage = True
            except OSError:
                pass

        if not has_garbage:
            console.warn(Keys.maint.cache_nothing_to_clean)
        else:
            _reset_cache()
            TempManager.cleanup()

            if cache_root.is_dir():
                try:
                    shutil.rmtree(cache_root)
                except OSError:
                    pass

            if os.path.exists(_cache_path):
                try:
                    os.remove(_cache_path)
                except OSError:
                    pass

            console.ok(Keys.maint.cache_cleared)

        if len(targets) == 1:
            return

    # 3. Identify Dangerous Targets
    danger_targets = [t for t in targets if t in ['history', 'config', 'registry']]
    if not danger_targets:
        return

    _history_path = env.get("history_path")
    _config_path = env.get("config_path")
    _registry_path = env.get("registry_path")

    files_to_check = {
        'history': _history_path,
        'config': _config_path,
        'registry': _registry_path
    }
    
    valid_targets = []
    nothing_to_clean = []
    
    for t in danger_targets:
        path = files_to_check.get(t)
        if path and os.path.exists(path):
            valid_targets.append(t)
        else:
            nothing_to_clean.append(t)

    for t in nothing_to_clean:
        console.warn(Keys.maint.nothing_to_clean(target=t.capitalize()))

    if not valid_targets:
        return

    if 'registry' in valid_targets:
        print()
        console.warn(Keys.maint.wipe_registry_warning(warning=color('Warning:', 'y')))
        console.warn(Keys.maint.will_lose_track)

        other_valid = [t for t in valid_targets if t != 'registry']
        if other_valid:
            console.warn(Keys.maint.will_also_reset(items=', '.join([t.upper() for t in other_valid])))
        
        print()
        
        try:
            confirm = input(f"{color('Are you sure? This cannot be undone. (y/N) > ', 'y')}").strip().lower()
        except KeyboardInterrupt:
            print("\nOperation cancelled.")
            return

        if confirm not in ['y', 'yes']:
            console.warn(Keys.maint.reset_cancelled)
            return

        try:
            for i in range(5, 0, -1):
                msg = f"[!] Nuking Data In {color(str(i), 'r')}... (Press Ctrl+C to CANCEL)"
                sys.stdout.write(f"\r{color(msg, 'y')}")
                sys.stdout.flush()
                time.sleep(1)
            
            sys.stdout.write("\r" + " " * 60 + "\r")
            
            if 'history' in valid_targets:
                reset_history()
                console.ok(Keys.maint.download_history_cleared)

            if 'config' in valid_targets:
                reset_config()
                console.ok(Keys.maint.config_reset_to_defaults)

            if 'registry' in valid_targets:
                registry.reset()
                console.ok(Keys.maint.registry_nuked)
            
        except KeyboardInterrupt:
            sys.stdout.write("\r" + " " * 60 + "\r")
            print(color("\n[!] Reset ABORTED by user.", "g", True))
            return

    else:
        console.warn(Keys.maint.about_to_reset(items=', '.join([t.upper() for t in valid_targets])))
        
        try:
            confirm = input(f"{color('Are you sure? (y/N) > ', 'y')}").strip().lower()
        except KeyboardInterrupt:
            print("\nOperation cancelled.")
            return

        if confirm not in ['y', 'yes']:
            console.warn(Keys.maint.reset_cancelled)
            return

        if 'history' in valid_targets:
            reset_history()
            console.ok(Keys.maint.download_history_cleared)

        if 'config' in valid_targets:
            reset_config()
            console.ok(Keys.maint.config_reset_to_defaults)


def update_ytdlp() -> bool:
    """Check for yt-dlp updates and upgrade either via pip (source) or wheel override (binary)."""
    from .dependency import get_ytdlp_version_info, _update_ytdlp_binary_mode

    try:
        console.proc(Keys.cli.checking_for_updates)
        is_outdated, current, latest = get_ytdlp_version_info()
        if latest == "unknown":
            console.err("Failed to retrieve latest yt-dlp version from PyPI.")
            return False

        if not is_outdated:
            console.ok(f"yt-dlp is already up to date ({current}).")
            return True

        console.proc(f"Updating yt-dlp: {current} -> {latest}...")
        if env.get("is_binary"):
            return _update_ytdlp_binary_mode(latest)

        # Source mode: run pip install -U yt-dlp
        root_dir = get_project_root()
        pip_candidates = [
            str(root_dir / ".venv" / "bin" / "pip"),
            str(root_dir / ".venv" / "Scripts" / "pip.exe"),
            sys.executable,
        ]
        pip_cmd = None
        for cand in pip_candidates:
            if os.path.exists(cand):
                pip_cmd = cand
                break

        if pip_cmd == sys.executable:
            cmd = [pip_cmd, "-m", "pip", "install", "-U", "yt-dlp"]
        elif pip_cmd:
            cmd = [pip_cmd, "install", "-U", "yt-dlp"]
        else:
            cmd = [sys.executable, "-m", "pip", "install", "-U", "yt-dlp"]

        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            console.ok(f"yt-dlp successfully updated to {latest}.")
            return True
        else:
            console.err(f"yt-dlp update failed: {res.stderr.strip()}")
            return False
    except Exception as e:
        console.err(Keys.maint.update_failed(error=e))
        return False