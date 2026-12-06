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

"""
Bootstrap: Handles initialization, system integrity checks, and update checks.
"""
import os
import sys
import threading

from tetodl.core.domain import config as cfg
from tetodl.core.domain.config import initialize_config
from tetodl.core.domain.history import load_history
from tetodl.core.dependency import get_ytdlp_version_info
from tetodl.core.domain.env import env


def setup_application(force_recheck=False):
    """Initialize configuration, verify system integrity and env."""
    if force_recheck:
        env.recheck()
    initialize_config()
    load_history()

    if force_recheck or not cfg.verified_dependencies:
        from tetodl.ui.tui.verifier import verify_dependencies

        header_title = "System Integrity Check" if force_recheck else None
        if not verify_dependencies(header_title):
            sys.exit(1)


def needs_dep_check():
    return not cfg.verified_dependencies


def start_update_checker(app_instance) -> threading.Thread:
    thread = threading.Thread(target=_update_checker_worker, args=(app_instance,), daemon=True)
    thread.start()
    return thread


def _update_checker_worker(app_instance):
    try:
        is_outdated, current, latest = get_ytdlp_version_info()
        if is_outdated:
            app_instance.update_status = (current, latest)
    except Exception:
        pass


def prompt_cli_ytdlp_update(update_status: tuple[str, str]) -> None:
    """Show an interactive CLI prompt when a newer yt-dlp release is available."""
    if not sys.stdin.isatty() or os.environ.get("TETODL_CI"):
        return

    from tetodl.utils.console import console
    from tetodl.utils.formatters import color, menu_style
    from tetodl.utils.i18n_keys import Keys

    current, latest = update_status
    print()
    console.warn(Keys.ui.dependency_update_available)
    print(f"      {color('Current:', 'y')} {current}")
    print(f"      {color('Latest :', 'g')} {latest}")
    print()

    should_update = False
    if not env.get("is_termux"):
        try:
            import questionary
            from questionary import Choice

            choice = questionary.select(
                "Update yt-dlp now?",
                choices=[
                    Choice(title="Yes, update now", value="yes"),
                    Choice(title="Remind me later", value="later"),
                ],
                qmark=" ",
                pointer=">",
                use_indicator=False,
                instruction=" ",
                style=menu_style(),
            ).ask()
            should_update = choice == "yes"
        except KeyboardInterrupt:
            return
    else:
        try:
            res = input(f"{color('Update yt-dlp now? (y/N) > ', 'c')}").strip().lower()
            should_update = res in ("y", "yes")
        except KeyboardInterrupt:
            return

    if should_update:
        from tetodl.core.maintenance import update_ytdlp

        print()
        update_ytdlp()
        print()