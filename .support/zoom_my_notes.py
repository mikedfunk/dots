#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "playwright>=1.44",
# ]
# ///
"""File new Zoom My Notes AI summaries into Mike's Obsidian vault.

Runs entirely on Mike's Mac (installed at ``~/.support/zoom_my_notes.py``).
Mike establishes a Zoom web session once with ``--login``; the exported
Playwright storage state is replayed into a fresh headless Chromium context
on each scheduled run. The script lists the Owned section of My Notes, opens
notes that have not been seen before, extracts the AI summary, and writes a
templated Markdown note into ``~/Notes``.

Design decisions (approved 2026-12-09):
- Owned notes only; AI summary only (no manual notes, no transcript).
- Daily Scrum is included; this replaces ``zoom_scrum_note.py`` after a
  parallel-validation period. Nothing here disables the old script.
- New notes only: ``--seed-existing`` marks everything currently listed as
  seen without filing it.
- Post-filing edits in Zoom are ignored; Obsidian is the copy of record.
- On an Obsidian filename collision the note is skipped and marked seen.
- Failure alerts go by email (via the local ``gws`` CLI auth) after three
  consecutive failures, at most one alert per failure type per day.

Extraction is clipboard-primary: Zoom's "Copy summary" button
(``data-testid="my-notes-copy-summary-button"``) gives exactly the text Mike
pastes manually, guarded by a clipboard sentinel so a failed copy cannot
return the previous note's summary. DOM / innerText parsing of the note body
is the fallback. The opened note's title/date are verified against the list
row before anything is filed.

Use ``--inspect`` to dump diagnostics (URLs, labels, testids, lengths;
no note body content) so selectors can be tightened if the UI changes.

Usage:
    uv run zoom_my_notes.py --login          # one-time headed Zoom login
    uv run zoom_my_notes.py --seed-existing  # mark current notes seen
    uv run zoom_my_notes.py --dry-run        # report, write nothing
    uv run zoom_my_notes.py                  # normal filing run
    uv run zoom_my_notes.py --inspect        # diagnostics dump only
"""

from __future__ import annotations

import argparse
import base64
import datetime
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
import uuid
from dataclasses import dataclass, field
from email.message import EmailMessage
from enum import Enum
from pathlib import Path
from types import FrameType
from typing import NoReturn, cast
from zoneinfo import ZoneInfo

from playwright.sync_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    sync_playwright,
)
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

# ------------------------------- config ------------------------------------

TIMEZONE = ZoneInfo("America/Los_Angeles")
MY_NOTES_URL = "https://us01mynotes.zoom.us/"

VAULT_DIR = Path.home() / "Notes"
TEMPLATES_DIR = VAULT_DIR / "Templates"
STATE_DIR = (
    Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    / "zoom-my-notes"
)
CONFIG_PATH = (
    Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    / "zoom-my-notes"
    / "config.toml"
)
STATE_PATH = STATE_DIR / "state.json"
INSPECT_PATH = STATE_DIR / "inspect.json"
STORAGE_STATE_PATH = STATE_DIR / "storage-state.json"
LOCK_PATH = STATE_DIR / "run.lock"

FAILURES_BEFORE_ALERT = 3
MINIMUM_SUMMARY_CHARACTERS = 120
MAXIMUM_NOTES_PER_RUN = 25
MAXIMUM_NOTE_ATTEMPTS = 6
RUN_DEADLINE_SECONDS = 600
STALE_LOCK_SECONDS = 900
LIST_PAGE_SIZE = 20

# Zoom list rows render as title / "02:59 PM - 03:27 PM" / "·" /
# "Hosted by me" on separate innerText lines (verified Dec 9, 2026).
LIST_ROW_TIME_PATTERN = re.compile(
    r"^(\d{1,2}:\d{2}\s*[AP]M)\s*-\s*(\d{1,2}:\d{2}\s*[AP]M)(?:\s*[·•]\s*(.+))?$"
)
# Note page date chip looks like: "Wednesday Dec 9, 09:30 - 09:40"
NOTE_DATE_CHIP_PATTERN = re.compile(
    r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\s+"
    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2}),\s+"
    r"(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})"
)
ONE_ON_ONE_TITLE_PATTERN = re.compile(r"^1on1\s*-\s*(.+?)\s+and\s+Mike$", re.IGNORECASE)


# Title substring (lowercase) -> template filename, checked in order.
TITLE_TEMPLATE_RULES: tuple[tuple[str, str], ...] = (
    ("daily scrum", "Daily Scrum Meeting Template.md"),
    ("back-end", "Saatchi Back-end Meeting Template.md"),
    ("front-end", "Saatchi Front-end Meeting Template.md"),
    ("infosec", "Saatchi InfoSec Meeting Template.md"),
    ("retrospective", "Saatchi Sprint Retrospective Meeting Template.md"),
)
GENERIC_MEETING_TEMPLATE = "Meeting Template.md"
GENERIC_ONE_ON_ONE_TEMPLATE = "Saatchi 1on1 Template.md"

# Lines that are UI chrome on the note page, never summary content.
NOTE_PAGE_CHROME_LINES = frozenset(
    {
        "Manual notes",
        "Transcript",
        "Regenerate",
        "Templates",
        "AI can make mistakes. Review for accuracy.",
    }
)


# ------------------------------- domain ------------------------------------


class FailureType(Enum):
    SESSION_EXPIRED = "session_expired"
    BROWSER_FAILED = "browser_failed"
    EXTRACTION_FAILED = "extraction_failed"
    FILING_FAILED = "filing_failed"


REMEDIATION_BY_FAILURE_TYPE: dict[FailureType, str] = {
    FailureType.SESSION_EXPIRED: (
        "The saved Zoom session has expired. Re-login with:\n"
        "  uv run ~/.support/zoom_my_notes.py --login"
    ),
    FailureType.BROWSER_FAILED: (
        "Playwright/Chromium failed to load Zoom My Notes. Check the log at "
        "~/Library/Logs/zoom-my-notes.log, then try a manual run:\n"
        "  uv run ~/.support/zoom_my_notes.py --dry-run"
    ),
    FailureType.EXTRACTION_FAILED: (
        "Zoom's My Notes UI may have changed. Capture diagnostics with:\n"
        "  uv run ~/.support/zoom_my_notes.py --inspect\n"
        f"and review {INSPECT_PATH}."
    ),
    FailureType.FILING_FAILED: (
        "Writing into the Obsidian vault failed. Check ~/Notes exists and is "
        "writable, and review ~/Library/Logs/zoom-my-notes.log."
    ),
}


class ZoomMyNotesError(Exception):
    """A run failure carrying the type used for alert dedupe."""

    def __init__(self, failure_type: FailureType, message: str) -> None:
        super().__init__(message)
        self.failure_type = failure_type


@dataclass(frozen=True)
class PersonalConfig:
    """Personal data kept out of the (public) script, in config.toml."""

    alert_recipient: str
    one_on_one_full_names: dict[str, str]


_cached_config: PersonalConfig | None = None


def load_personal_config() -> PersonalConfig:
    global _cached_config
    if _cached_config is not None:
        return _cached_config
    try:
        with CONFIG_PATH.open("rb") as config_handle:
            parsed_config = tomllib.load(config_handle)
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise ZoomMyNotesError(
            FailureType.FILING_FAILED,
            f"Could not read personal config at {CONFIG_PATH}: {error}. "
            "Expected TOML with alert_recipient and a "
            "[one_on_one_full_names] table.",
        ) from error
    alert_recipient = parsed_config.get("alert_recipient")
    full_names_table = parsed_config.get("one_on_one_full_names")
    if not isinstance(alert_recipient, str) or not isinstance(full_names_table, dict):
        raise ZoomMyNotesError(
            FailureType.FILING_FAILED,
            f"Personal config at {CONFIG_PATH} must define alert_recipient "
            "(string) and [one_on_one_full_names] (table).",
        )
    one_on_one_full_names = {
        name_key.lower(): full_name
        for name_key, full_name in full_names_table.items()
        if isinstance(full_name, str)
    }
    _cached_config = PersonalConfig(
        alert_recipient=alert_recipient,
        one_on_one_full_names=one_on_one_full_names,
    )
    return _cached_config


@dataclass(frozen=True)
class MeetingNoteListing:
    """One row from the Owned section of the My Notes list page."""

    title: str
    owner_name: str
    meeting_date: datetime.date
    start_time_text: str
    occurrence_index: int  # nth row with this exact title, for clicking

    @property
    def note_key(self) -> str:
        normalized_title = re.sub(r"\s+", " ", self.title.strip().lower())
        return (
            f"{self.meeting_date.isoformat()}|{self.start_time_text.upper()}"
            f"|{normalized_title}"
        )


@dataclass(frozen=True)
class ExtractedMeetingNote:
    title: str
    meeting_start: datetime.datetime
    summary_markdown: str
    extraction_source: str


@dataclass(frozen=True)
class TemplateChoice:
    template_filename: str
    filename_title: str


@dataclass
class RunState:
    seen_note_keys: set[str] = field(default_factory=set)
    filed_note_keys: set[str] = field(default_factory=set)
    consecutive_failures: dict[str, int] = field(default_factory=dict)
    total_consecutive_failures: int = 0
    alert_dates_by_failure_type: dict[str, str] = field(default_factory=dict)
    note_attempt_counts: dict[str, int] = field(default_factory=dict)

    @classmethod
    def load(cls) -> RunState:
        if not STATE_PATH.exists():
            return cls()
        try:
            parsed_state = cast(
                object, json.loads(STATE_PATH.read_text(encoding="utf-8"))
            )
        except (OSError, ValueError) as error:
            raise cls._quarantine_corrupt_state(str(error)) from error
        if not isinstance(parsed_state, dict):
            raise cls._quarantine_corrupt_state("state JSON is not an object")
        state_data = cast(dict[str, object], parsed_state)
        total_failures = state_data.get("total_consecutive_failures")
        return cls(
            seen_note_keys=_string_set(state_data.get("seen_note_keys")),
            filed_note_keys=_string_set(state_data.get("filed_note_keys")),
            consecutive_failures=_string_int_dict(
                state_data.get("consecutive_failures")
            ),
            total_consecutive_failures=(
                total_failures
                if isinstance(total_failures, int)
                and not isinstance(total_failures, bool)
                else 0
            ),
            alert_dates_by_failure_type=_string_string_dict(
                state_data.get("alert_dates_by_failure_type")
            ),
            note_attempt_counts=_string_int_dict(state_data.get("note_attempt_counts")),
        )

    @staticmethod
    def _quarantine_corrupt_state(detail: str) -> ZoomMyNotesError:
        timestamp = datetime.datetime.now(TIMEZONE).strftime("%Y%m%d%H%M%S")
        quarantine_path = STATE_PATH.with_name(f"state.json.bad-{timestamp}")
        try:
            STATE_PATH.replace(quarantine_path)
        except OSError:
            quarantine_path = STATE_PATH
        return ZoomMyNotesError(
            FailureType.FILING_FAILED,
            f"Corrupt run state quarantined to {quarantine_path}: {detail}",
        )

    def save(self) -> None:
        ensure_state_directory()
        payload = {
            "seen_note_keys": sorted(self.seen_note_keys),
            "filed_note_keys": sorted(self.filed_note_keys),
            "consecutive_failures": self.consecutive_failures,
            "total_consecutive_failures": self.total_consecutive_failures,
            "alert_dates_by_failure_type": self.alert_dates_by_failure_type,
            "note_attempt_counts": self.note_attempt_counts,
        }
        _atomic_write_text(
            STATE_PATH, json.dumps(payload, indent=2) + "\n", overwrite=True
        )


def _string_set(value: object) -> set[str]:
    if isinstance(value, list):
        return {item for item in value if isinstance(item, str)}
    return set()


def _string_int_dict(value: object) -> dict[str, int]:
    if isinstance(value, dict):
        return {
            key: item
            for key, item in value.items()
            if isinstance(key, str) and isinstance(item, int)
        }
    return {}


def _string_string_dict(value: object) -> dict[str, str]:
    if isinstance(value, dict):
        return {
            key: item
            for key, item in value.items()
            if isinstance(key, str) and isinstance(item, str)
        }
    return {}


def ensure_state_directory() -> None:
    """State holds live Zoom session cookies; keep it owner-only."""
    STATE_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        STATE_DIR.chmod(0o700)
    except OSError:
        pass


# ------------------------------- logging -----------------------------------


def log(message: str) -> None:
    timestamp = datetime.datetime.now(TIMEZONE).strftime("%Y-%m-%d %H:%M:%S %Z")
    print(f"[{timestamp}] {message}", flush=True)


# --------------------------- template mapping ------------------------------


def choose_template(title: str) -> TemplateChoice:
    one_on_one_match = ONE_ON_ONE_TITLE_PATTERN.match(title.strip())
    if one_on_one_match:
        display_name = one_on_one_match.group(1).strip()
        name_parts = display_name.split()
        if name_parts:
            full_name = load_personal_config().one_on_one_full_names.get(
                display_name.lower()
            )
            first_name = name_parts[0].rstrip(".")
            if full_name is not None:
                per_person_template = f"Saatchi 1on1 {full_name} Template.md"
                if (TEMPLATES_DIR / per_person_template).exists():
                    return TemplateChoice(per_person_template, f"{first_name} 1on1")
            return TemplateChoice(GENERIC_ONE_ON_ONE_TEMPLATE, f"{first_name} 1on1")

    lowered_title = title.lower()
    for substring, template_filename in TITLE_TEMPLATE_RULES:
        if substring in lowered_title:
            filename_title = (
                "Daily Scrum" if substring == "daily scrum" else title.strip()
            )
            return TemplateChoice(template_filename, filename_title)

    return TemplateChoice(GENERIC_MEETING_TEMPLATE, title.strip())


def obsidian_filename(meeting_start: datetime.datetime, filename_title: str) -> str:
    hour_12 = meeting_start.hour % 12 or 12
    am_pm = "am" if meeting_start.hour < 12 else "pm"
    safe_title = re.sub(r"[/:\\\[\]#^|]", "-", filename_title).strip()
    filename_prefix = (
        f"{meeting_start.date().isoformat()} "
        f"{hour_12}.{meeting_start.minute:02d}{am_pm} "
    )
    maximum_title_length = max(1, 180 - len(filename_prefix) - len(".md"))
    safe_title = safe_title[:maximum_title_length].strip()
    return f"{filename_prefix}{safe_title}.md"


def render_note_from_template(
    template_filename: str,
    meeting_date: datetime.date,
    summary_markdown: str,
) -> str:
    template_path = TEMPLATES_DIR / template_filename
    if not template_path.exists():
        template_path = TEMPLATES_DIR / GENERIC_MEETING_TEMPLATE
    try:
        template_text = template_path.read_text(encoding="utf-8")
    except OSError as error:
        raise ZoomMyNotesError(
            FailureType.FILING_FAILED,
            f"Could not read template {template_path}: {error}",
        ) from error
    rendered = template_text.replace("{{date}}", meeting_date.isoformat())
    summary = summary_markdown.strip()
    if re.search(r"(?m)^\.\.\.\s*$", rendered):
        rendered = re.sub(r"(?m)^\.\.\.\s*$", lambda _match: summary, rendered, count=1)
    else:
        rendered = rendered.rstrip() + "\n\n" + summary + "\n"
    return rendered


def _atomic_write_text(path: Path, content: str, *, overwrite: bool) -> bool:
    """Write via temp file + rename. Returns False if the target exists and
    overwrite is False (never clobbers an existing Obsidian note)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not overwrite:
        return False
    file_descriptor, temporary_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(file_descriptor, "w", encoding="utf-8") as handle:
            handle.write(content)
        if overwrite:
            os.replace(temporary_name, path)
        else:
            try:
                os.link(temporary_name, path)
            except FileExistsError:
                os.unlink(temporary_name)
                return False
            os.unlink(temporary_name)
    except BaseException:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)
        raise
    return True


# --------------------------- failure alerting ------------------------------


def _resolve_gws_binary() -> str | None:
    """Mirror zoom_scrum_note.py: launchd has a minimal PATH, so add the
    mise shims directory before resolving gws."""
    mise_shims = Path.home() / ".local" / "share" / "mise" / "shims"
    if mise_shims.is_dir() and str(mise_shims) not in os.environ.get("PATH", ""):
        os.environ["PATH"] = str(mise_shims) + os.pathsep + os.environ.get("PATH", "")
    resolved = shutil.which("gws")
    if resolved is not None:
        return resolved
    mise_binary = Path.home() / ".local" / "bin" / "mise"
    if mise_binary.exists():
        try:
            result = subprocess.run(
                [str(mise_binary), "which", "gws"],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        candidate = result.stdout.strip()
        if result.returncode == 0 and candidate and os.access(candidate, os.X_OK):
            return candidate
    return None


def send_failure_alert_email(
    failure_type: FailureType, detail: str, *, is_test: bool = False
) -> bool:
    """Send via the local gws CLI auth. The raw Gmail API form is:

        gws gmail users messages send \
            --params '{"userId": "me"}' --json '{"raw": "<base64url RFC822>"}'

    That flag shape matches the existing script's list/get/modify usage and
    public gws documentation, but has not been verified against Mike's
    install or its OAuth scopes (send may need a scope his auth lacks).
    """
    gws_binary = _resolve_gws_binary()
    if gws_binary is None:
        log("Cannot send failure alert: gws binary not found.")
        return False
    message = EmailMessage()
    message["To"] = load_personal_config().alert_recipient
    if is_test:
        message["Subject"] = "Zoom My Notes automation test alert"
        message.set_content(
            "This is a test alert from the Zoom My Notes -> Obsidian script "
            f"(--test-alert). No failure has occurred.\n\nDetail: {detail}\n"
        )
    else:
        message["Subject"] = f"Zoom My Notes automation failing: {failure_type.value}"
        message.set_content(
            "The Zoom My Notes -> Obsidian script has failed "
            f"{FAILURES_BEFORE_ALERT} times in a row ({failure_type.value}).\n\n"
            f"Latest error: {detail}\n\n"
            f"{REMEDIATION_BY_FAILURE_TYPE[failure_type]}\n"
        )
    raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
    try:
        result = subprocess.run(
            [
                gws_binary,
                "gmail",
                "users",
                "messages",
                "send",
                "--params",
                json.dumps({"userId": "me"}),
                "--json",
                json.dumps({"raw": raw_message}),
                "--format",
                "json",
            ],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        log(f"Failure alert email could not run gws: {error}")
        return False
    if result.returncode != 0:
        log(
            "Failure alert email failed: "
            f"{(result.stderr or result.stdout).strip()[:500]}"
        )
        return False
    log(f"Sent failure alert email for {failure_type.value}.")
    return True


def record_failure(state: RunState, error: ZoomMyNotesError) -> None:
    failure_key = error.failure_type.value
    state.consecutive_failures[failure_key] = (
        state.consecutive_failures.get(failure_key, 0) + 1
    )
    failure_count = state.consecutive_failures[failure_key]
    state.total_consecutive_failures += 1
    log(
        f"Failure ({failure_key}, #{failure_count} of this type, "
        f"#{state.total_consecutive_failures} total in a row): {error}"
    )
    today_iso = datetime.datetime.now(TIMEZONE).date().isoformat()
    already_alerted_today = (
        state.alert_dates_by_failure_type.get(failure_key) == today_iso
    )
    threshold_reached = (
        failure_count >= FAILURES_BEFORE_ALERT
        or state.total_consecutive_failures >= FAILURES_BEFORE_ALERT
    )
    if (
        threshold_reached
        and not already_alerted_today
        and send_failure_alert_email(error.failure_type, str(error))
    ):
        state.alert_dates_by_failure_type[failure_key] = today_iso
    state.save()


def record_success(state: RunState) -> None:
    state.consecutive_failures = {}
    state.total_consecutive_failures = 0
    state.save()


# --------------------------- browser session -------------------------------


@dataclass
class BrowserSession:
    browser: Browser
    context: BrowserContext
    page: Page


def open_browser_session(playwright: Playwright, *, headed: bool) -> BrowserSession:
    ensure_state_directory()
    try:
        # Zoom's auth appears to live in session cookies/storage that a
        # persistent profile alone does not restore headlessly, so the
        # exported storage state from --login is replayed into a fresh
        # context on every launch.
        browser = playwright.chromium.launch(headless=not headed)
        if STORAGE_STATE_PATH.exists():
            context = browser.new_context(
                viewport={"width": 1400, "height": 1000},
                storage_state=str(STORAGE_STATE_PATH),
            )
        else:
            context = browser.new_context(viewport={"width": 1400, "height": 1000})
    except Exception as error:
        raise ZoomMyNotesError(
            FailureType.BROWSER_FAILED, f"Chromium launch failed: {error}"
        ) from error
    try:
        context.grant_permissions(
            ["clipboard-read", "clipboard-write"],
            origin="https://us01mynotes.zoom.us",
        )
    except Exception:  # noqa: BLE001
        log("Clipboard permission grant failed; clipboard extraction may not work.")
    page = context.new_page()
    return BrowserSession(browser=browser, context=context, page=page)


def save_storage_state(session: BrowserSession) -> None:
    ensure_state_directory()
    session.context.storage_state(path=str(STORAGE_STATE_PATH))
    try:
        STORAGE_STATE_PATH.chmod(0o600)
    except OSError:
        pass


def assert_session_is_logged_in(page: Page) -> None:
    current_url = page.url.lower()
    if "signin" in current_url or "/login" in current_url:
        raise ZoomMyNotesError(
            FailureType.SESSION_EXPIRED,
            f"Redirected to Zoom sign-in ({page.url}).",
        )
    body_text = _page_inner_text(page)
    lowered = body_text.lower()
    if "enter email" in lowered and "my notes" not in lowered:
        raise ZoomMyNotesError(
            FailureType.SESSION_EXPIRED,
            "Zoom sign-in form is showing instead of My Notes.",
        )
    visible_lines = {line.strip().lower() for line in body_text.splitlines()}
    if "sign in" in visible_lines and "no notes yet" in visible_lines:
        raise ZoomMyNotesError(
            FailureType.SESSION_EXPIRED,
            "My Notes is showing its signed-out state (Sign in / No notes yet).",
        )


def _page_inner_text(page: Page) -> str:
    try:
        return page.inner_text("body", timeout=10_000)
    except PlaywrightTimeoutError:
        return ""


def navigate_to_my_notes_list(page: Page) -> None:
    try:
        page.goto(MY_NOTES_URL, wait_until="domcontentloaded", timeout=60_000)
        page.wait_for_timeout(3_000)
        try:
            page.get_by_text("Owned by me", exact=True).first.wait_for(timeout=15_000)
        except PlaywrightTimeoutError:
            pass
        page.wait_for_timeout(1_000)
    except PlaywrightTimeoutError as error:
        raise ZoomMyNotesError(
            FailureType.BROWSER_FAILED, f"My Notes page load timed out: {error}"
        ) from error
    assert_session_is_logged_in(page)
    # Make sure the Home tab (which contains the Owned section) is active.
    home_tab = page.get_by_text("Home", exact=True).first
    try:
        if home_tab.count() > 0:
            home_tab.click(timeout=3_000)
            page.wait_for_timeout(1_500)
    except (PlaywrightTimeoutError, PlaywrightError):
        pass


# --------------------------- list extraction -------------------------------


def _resolve_group_date(group_label: str, today: datetime.date) -> datetime.date | None:
    lowered = group_label.strip().lower()
    if lowered == "today":
        return today
    if lowered == "yesterday":
        return today - datetime.timedelta(days=1)
    for date_format in ("%A, %B %d", "%B %d", "%a, %b %d", "%b %d", "%Y-%m-%d"):
        try:
            parsed = datetime.datetime.strptime(group_label.strip(), date_format)
        except ValueError:
            continue
        candidate = parsed.date().replace(year=today.year)
        if candidate > today + datetime.timedelta(days=1):
            candidate = candidate.replace(year=today.year - 1)
        return candidate
    return None


def parse_owned_note_listings(
    list_page_text: str, today: datetime.date
) -> list[MeetingNoteListing]:
    """Parse the Owned section from rendered list text.

    Expected shape (from screenshots): an "Owned" heading, group labels such
    as "Today"/"Yesterday", then per note a title line followed by a
    "HH:MM AM - HH:MM AM · Owner" line.
    """
    lines = [line.strip() for line in list_page_text.splitlines()]
    listings: list[MeetingNoteListing] = []
    title_occurrences: dict[str, int] = {}
    inside_owned_section = False
    current_group_date: datetime.date | None = None

    for index, line in enumerate(lines):
        if line in ("Owned", "Owned by me"):
            inside_owned_section = True
            continue
        if not inside_owned_section or not line:
            continue
        group_date = _resolve_group_date(line, today)
        if group_date is not None and index + 1 < len(lines):
            # Only treat as a group header if a note row follows soon after;
            # otherwise it may be part of a title.
            current_group_date = group_date
            continue
        if index + 1 >= len(lines):
            break
        time_match = LIST_ROW_TIME_PATTERN.match(lines[index + 1])
        if time_match is None or current_group_date is None:
            continue
        title = line
        owner_name = (time_match.group(3) or "").strip()
        if not owner_name:
            for lookahead in lines[index + 2 : index + 5]:
                if lookahead.startswith("Hosted by"):
                    owner_name = lookahead
                    break
        occurrence_index = title_occurrences.get(title, 0)
        title_occurrences[title] = occurrence_index + 1
        listings.append(
            MeetingNoteListing(
                title=title,
                owner_name=owner_name,
                meeting_date=current_group_date,
                start_time_text=time_match.group(1).replace(" ", ""),
                occurrence_index=occurrence_index,
            )
        )
    return listings


def list_owned_notes(session: BrowserSession) -> list[MeetingNoteListing]:
    navigate_to_my_notes_list(session.page)
    today = datetime.datetime.now(TIMEZONE).date()
    listings = parse_owned_note_listings(_page_inner_text(session.page), today)
    if not listings:
        raise ZoomMyNotesError(
            FailureType.EXTRACTION_FAILED,
            "No Owned notes could be parsed from the My Notes list page.",
        )
    return listings


# --------------------------- note extraction -------------------------------


def _looks_like_summary(text: str) -> bool:
    if len(text.strip()) < MINIMUM_SUMMARY_CHARACTERS:
        return False
    lowered = text.lower()
    heading_hints = ("key outcomes", "decisions", "next steps", "action items")
    return any(hint in lowered for hint in heading_hints) or text.count("\n") >= 4


def _clean_summary_text(raw_text: str, title: str) -> str:
    lines = [line.rstrip() for line in raw_text.splitlines()]
    cleaned: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped in NOTE_PAGE_CHROME_LINES:
            continue
        if stripped == title.strip():
            continue
        if NOTE_DATE_CHIP_PATTERN.search(stripped):
            continue
        if stripped.startswith("AI can make mistakes"):
            break
        cleaned.append(line)
    text = "\n".join(cleaned).strip()
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


def _promote_heading_lines(summary_text: str) -> str:
    """Turn standalone known heading lines into Markdown headings."""
    known_headings = {
        "key outcomes",
        "decisions made",
        "next steps",
        "action items",
        "summary",
        "overview",
        "discussion",
        "follow-ups",
        "follow ups",
    }
    promoted: list[str] = []
    for line in summary_text.splitlines():
        stripped = line.strip()
        if stripped.lower() in known_headings and not stripped.startswith("#"):
            promoted.append(f"## {stripped}")
        else:
            promoted.append(line)
    return "\n".join(promoted)


def _extract_summary_from_note_page_text(page_text: str, title: str) -> str:
    cleaned = _clean_summary_text(page_text, title)
    # The summary body starts after the Manual notes / Transcript chips;
    # _clean_summary_text already removed those lines, but navigation text
    # before the title may remain, so drop everything up to the first
    # heading-like or long line.
    lines = cleaned.splitlines()
    start_index = 0
    for index, line in enumerate(lines):
        if len(line.strip()) >= 40 or line.strip().lower() in {
            "key outcomes",
            "summary",
            "overview",
        }:
            start_index = index
            break
    return _promote_heading_lines("\n".join(lines[start_index:]).strip())


def _try_clipboard_extraction(page: Page) -> str | None:
    """Click Zoom's Copy summary button and read the clipboard.

    A unique sentinel is written first so a silently failed copy cannot
    return the previous note's summary still sitting on the clipboard.
    """
    copy_button = page.locator(
        'button[data-testid="my-notes-copy-summary-button"]'
    ).first
    try:
        if copy_button.count() == 0:
            copy_button = page.get_by_role("button", name="Copy summary").first
        if copy_button.count() == 0:
            return None
        sentinel = f"zoom-my-notes-sentinel-{uuid.uuid4().hex}"
        page.evaluate(
            "async (sentinel) => await navigator.clipboard.writeText(sentinel)",
            sentinel,
        )
        copy_button.click(timeout=3_000)
        page.wait_for_timeout(750)
        clipboard_text = cast(
            object,
            page.evaluate("async () => await navigator.clipboard.readText()"),
        )
    except Exception:  # noqa: BLE001
        return None
    if (
        isinstance(clipboard_text, str)
        and clipboard_text.strip()
        and clipboard_text.strip() != sentinel
    ):
        return clipboard_text
    return None


def _parse_meeting_start(
    page_text: str, listing: MeetingNoteListing
) -> datetime.datetime:
    chip_match = NOTE_DATE_CHIP_PATTERN.search(page_text)
    if chip_match is not None:
        # Chip times are 24-hour (verified Dec 9, 2026: "14:59 - 15:27").
        try:
            month = datetime.datetime.strptime(chip_match.group(1), "%b").month
            return datetime.datetime(
                listing.meeting_date.year,
                month,
                int(chip_match.group(2)),
                int(chip_match.group(3)),
                int(chip_match.group(4)),
                tzinfo=TIMEZONE,
            )
        except ValueError:
            pass  # fall back to the list row time below
    start = datetime.datetime.strptime(listing.start_time_text, "%I:%M%p").replace(
        year=listing.meeting_date.year,
        month=listing.meeting_date.month,
        day=listing.meeting_date.day,
        tzinfo=TIMEZONE,
    )
    return start


def _click_note_row(page: Page, listing: MeetingNoteListing) -> bool:
    """Click a note row by aria-label title.

    The Tags sidebar carries the same aria-label and comes first in the DOM
    (verified Dec 9, 2026: clicking it opened the tag page, which is where
    the 358-char extraction came from), so rows are filtered to the main
    pane and to elements containing "Hosted by".
    """
    clicked = cast(
        object,
        page.evaluate(
            """([title, occurrence]) => {
                const rows = [...document.querySelectorAll('[aria-label]')]
                    .filter(el => el.getAttribute('aria-label') === title)
                    .filter(el => el.getBoundingClientRect().x > 250)
                    .filter(el => (el.textContent || '').includes('Hosted by'));
                const row = rows[occurrence];
                if (!row) return false;
                row.scrollIntoView({block: 'center'});
                row.click();
                return true;
            }""",
            [listing.title, listing.occurrence_index],
        ),
    )
    return clicked is True


def _verify_opened_note_identity(page: Page, listing: MeetingNoteListing) -> None:
    """Guard against filing one meeting's summary under another's title."""
    page_text = _page_inner_text(page)
    visible_lines = [line.strip() for line in page_text.splitlines()]
    if listing.title.strip() not in visible_lines:
        raise ZoomMyNotesError(
            FailureType.EXTRACTION_FAILED,
            f"Opened page does not show expected note title {listing.title!r}.",
        )
    chip_match = NOTE_DATE_CHIP_PATTERN.search(page_text)
    if chip_match is not None:
        try:
            chip_month = datetime.datetime.strptime(chip_match.group(1), "%b").month
            chip_day = int(chip_match.group(2))
        except ValueError:
            return
        if (chip_month, chip_day) != (
            listing.meeting_date.month,
            listing.meeting_date.day,
        ):
            raise ZoomMyNotesError(
                FailureType.EXTRACTION_FAILED,
                f"Opened note date {chip_month}/{chip_day} does not match "
                f"listing date {listing.meeting_date.isoformat()} "
                f"for {listing.title!r}.",
            )


def open_and_extract_note(
    session: BrowserSession, listing: MeetingNoteListing
) -> ExtractedMeetingNote | None:
    """Open one note and extract its summary. Returns None when the summary
    is not generated yet (retry next run; not a failure)."""
    page = session.page
    if not _click_note_row(page, listing):
        raise ZoomMyNotesError(
            FailureType.EXTRACTION_FAILED,
            f"Could not open note titled {listing.title!r}: "
            "no row with that aria-label.",
        )
    page.wait_for_timeout(3_000)
    assert_session_is_logged_in(page)
    _verify_opened_note_identity(page, listing)

    # The note editor virtualizes content: innerText only holds the visible
    # slice (385 chars on the first real run). Scroll stepwise and merge.
    collected_lines: list[str] = []
    seen_lines: set[str] = set()
    for _scroll_step in range(16):
        for line in _page_inner_text(page).splitlines():
            if line not in seen_lines:
                seen_lines.add(line)
                collected_lines.append(line)
        page.evaluate("""() => {
                window.scrollBy(0, 800);
                document.querySelectorAll('*').forEach(el => {
                    if (el.scrollHeight > el.clientHeight + 50) {
                        el.scrollTop += 800;
                    }
                });
            }""")
        page.wait_for_timeout(400)
    page_text = "\n".join(collected_lines)
    meeting_start = _parse_meeting_start(page_text, listing)

    candidates: list[tuple[str, str]] = []
    dom_summary = _extract_summary_from_note_page_text(page_text, listing.title)
    if _looks_like_summary(dom_summary):
        candidates.append(("dom", dom_summary))

    clipboard_raw = _try_clipboard_extraction(page)
    if clipboard_raw is not None:
        clipboard_summary = _promote_heading_lines(
            _clean_summary_text(clipboard_raw, listing.title)
        )
        if _looks_like_summary(clipboard_summary):
            candidates.append(("clipboard", clipboard_summary))

    log(
        "Extraction candidates for "
        f"{listing.title!r}: "
        + ", ".join(f"{source}={len(text)} chars" for source, text in candidates)
    )
    if not candidates:
        log(
            f"Summary not ready or not extractable yet for {listing.title!r}; "
            "will retry next run."
        )
        return None

    # Prefer clipboard when it is at least as complete as the alternatives
    # (it is exactly what Mike pastes manually today); otherwise longest.
    clipboard_candidates = [item for item in candidates if item[0] == "clipboard"]
    longest = max(candidates, key=lambda item: len(item[1]))
    if clipboard_candidates and len(clipboard_candidates[0][1]) >= 0.9 * len(
        longest[1]
    ):
        chosen_source, chosen_text = clipboard_candidates[0]
    else:
        chosen_source, chosen_text = longest

    return ExtractedMeetingNote(
        title=listing.title,
        meeting_start=meeting_start,
        summary_markdown=chosen_text,
        extraction_source=chosen_source,
    )


# ------------------------------- filing ------------------------------------


def file_extracted_note(note: ExtractedMeetingNote, *, dry_run: bool) -> bool:
    """Write the Obsidian note. Returns True when filed (or would file)."""
    template_choice = choose_template(note.title)
    filename = obsidian_filename(note.meeting_start, template_choice.filename_title)
    target_path = VAULT_DIR / filename
    if dry_run:
        log(
            f"[dry run] Would file {note.title!r} via "
            f"{template_choice.template_filename} -> {filename} "
            f"({len(note.summary_markdown)} chars, {note.extraction_source})"
        )
        return not target_path.exists()
    rendered = render_note_from_template(
        template_choice.template_filename,
        note.meeting_start.date(),
        note.summary_markdown,
    )
    try:
        written = _atomic_write_text(target_path, rendered, overwrite=False)
    except OSError as error:
        raise ZoomMyNotesError(
            FailureType.FILING_FAILED, f"Could not write {target_path}: {error}"
        ) from error
    if written:
        log(f"Filed {filename} ({note.extraction_source} extraction).")
    else:
        log(f"Skipping {filename}: file already exists (collision).")
    return written


# ------------------------------- inspect -----------------------------------


def run_inspect(session: BrowserSession) -> None:
    """Dump diagnostics without note body content, for selector iteration.

    Never raises on an empty parse: the whole point is to see what the page
    actually contains when extraction fails.
    """
    navigate_to_my_notes_list(session.page)
    page = session.page
    save_storage_state(session)
    today = datetime.datetime.now(TIMEZONE).date()
    listings = parse_owned_note_listings(_page_inner_text(page), today)
    button_labels: list[str] = []
    for button in page.locator("button, [role='button']").all()[:60]:
        try:
            label = (
                button.get_attribute("aria-label")
                or button.get_attribute("title")
                or button.inner_text(timeout=1_000)
            ).strip()
        except PlaywrightTimeoutError:
            continue
        if label:
            button_labels.append(label)
    note_page_diagnostics: dict[str, object] = {}
    if listings:
        first_listing = listings[0]
        _click_note_row(page, first_listing)
        page.wait_for_timeout(5_000)
        test_ids = cast(
            object,
            page.evaluate("""() => [...document.querySelectorAll('[data-testid]')]
                    .map(el => el.getAttribute('data-testid'))"""),
        )
        clipboard_result: object
        try:
            copy_button = page.locator(
                'button[data-testid="my-notes-copy-summary-button"]'
            ).first
            if copy_button.count() > 0:
                copy_button.click(timeout=3_000)
                page.wait_for_timeout(750)
                clipboard_text = cast(
                    object,
                    page.evaluate("async () => await navigator.clipboard.readText()"),
                )
                clipboard_result = (
                    len(clipboard_text)
                    if isinstance(clipboard_text, str)
                    else type(clipboard_text).__name__
                )
            else:
                clipboard_result = "copy button not found"
        except Exception as error:  # noqa: BLE001
            clipboard_result = f"error: {error}"
        note_text = _page_inner_text(page)
        note_page_diagnostics = {
            "url": page.url,
            "inner_text_length": len(note_text),
            "data_testids": test_ids,
            "clipboard_chars_or_error": clipboard_result,
        }
    diagnostics: dict[str, object] = {
        "captured_at": datetime.datetime.now(TIMEZONE).isoformat(),
        "note_page": note_page_diagnostics,
        "final_url": page.url,
        "page_title": page.title(),
        "owned_listings": [
            {
                "title": listing.title,
                "owner_name": listing.owner_name,
                "meeting_date": listing.meeting_date.isoformat(),
                "start_time_text": listing.start_time_text,
                "note_key": listing.note_key,
            }
            for listing in listings
        ],
        "button_and_link_labels": button_labels,
        "visible_text_length": len(_page_inner_text(page)),
    }
    ensure_state_directory()
    _atomic_write_text(
        INSPECT_PATH, json.dumps(diagnostics, indent=2) + "\n", overwrite=True
    )
    try:
        INSPECT_PATH.chmod(0o600)
    except OSError:
        pass
    log(f"Wrote diagnostics to {INSPECT_PATH} ({len(listings)} owned notes seen).")


# ------------------------------- run modes ---------------------------------


def run_login(playwright: Playwright) -> int:
    session = open_browser_session(playwright, headed=True)
    try:
        session.page.goto(MY_NOTES_URL, wait_until="domcontentloaded")
        session.page.wait_for_timeout(3_000)
        sign_in_button = session.page.get_by_text("Sign in", exact=True).first
        try:
            if sign_in_button.count() > 0:
                sign_in_button.click(timeout=3_000)
        except PlaywrightTimeoutError:
            pass
        print(
            "A Chromium window is open. Log into Zoom with your work account "
            "and wait until your actual notes list is visible, then press "
            "Enter here to save the session and close."
        )
        input()
        session.page.goto(MY_NOTES_URL, wait_until="domcontentloaded")
        try:
            session.page.get_by_text("Owned by me", exact=True).first.wait_for(
                timeout=20_000
            )
        except PlaywrightTimeoutError:
            pass
        session.page.wait_for_timeout(2_000)
        assert_session_is_logged_in(session.page)
        save_storage_state(session)
        log("Zoom session saved (storage state). Login looks good.")
        return 0
    finally:
        session.browser.close()


def run_seed_existing(playwright: Playwright, state: RunState) -> int:
    session = open_browser_session(playwright, headed=False)
    try:
        listings = list_owned_notes(session)
        for listing in listings:
            state.seen_note_keys.add(listing.note_key)
        state.save()
        save_storage_state(session)
        log(f"Seeded {len(listings)} existing notes as seen; nothing filed.")
        record_success(state)
        return 0
    finally:
        session.browser.close()


def run_filing(
    playwright: Playwright,
    state: RunState,
    *,
    dry_run: bool,
    limit: int,
) -> int:
    session = open_browser_session(playwright, headed=False)
    try:
        listings = list_owned_notes(session)
        if len(listings) >= LIST_PAGE_SIZE and (
            listings[-1].note_key not in state.seen_note_keys
        ):
            log(
                "Warning: note list is full and the oldest visible note is "
                "unseen; older notes may have fallen off the list window."
            )
        new_listings = [
            listing
            for listing in listings
            if listing.note_key not in state.seen_note_keys
        ][:limit]
        log(
            f"Found {len(listings)} owned notes, "
            f"{len(new_listings)} new to process."
        )
        escalated_error: ZoomMyNotesError | None = None
        for listing in new_listings:
            try:
                # Return to the list before each note so title occurrence
                # indexes stay valid.
                navigate_to_my_notes_list(session.page)
                extracted = open_and_extract_note(session, listing)
                if extracted is None:
                    if not dry_run:
                        attempt_count = _record_note_attempt(state, listing)
                        if attempt_count >= MAXIMUM_NOTE_ATTEMPTS:
                            escalated_error = ZoomMyNotesError(
                                FailureType.EXTRACTION_FAILED,
                                f"Note {listing.title!r} produced no summary "
                                f"after {attempt_count} attempts.",
                            )
                    continue
                filed = file_extracted_note(extracted, dry_run=dry_run)
            except ZoomMyNotesError as error:
                if error.failure_type is FailureType.SESSION_EXPIRED or dry_run:
                    raise
                attempt_count = _record_note_attempt(state, listing)
                log(
                    f"Per-note failure for {listing.title!r} "
                    f"(attempt {attempt_count}): {error}"
                )
                if attempt_count >= MAXIMUM_NOTE_ATTEMPTS:
                    escalated_error = error
                continue
            if dry_run:
                continue
            state.seen_note_keys.add(listing.note_key)
            state.note_attempt_counts.pop(listing.note_key, None)
            if filed:
                state.filed_note_keys.add(listing.note_key)
            state.save()
        if escalated_error is not None:
            raise escalated_error
        if not dry_run:
            save_storage_state(session)
            record_success(state)
        return 0
    finally:
        session.browser.close()


def _record_note_attempt(state: RunState, listing: MeetingNoteListing) -> int:
    attempt_count = state.note_attempt_counts.get(listing.note_key, 0) + 1
    state.note_attempt_counts[listing.note_key] = attempt_count
    state.save()
    return attempt_count


def run_inspect_mode(playwright: Playwright) -> int:
    session = open_browser_session(playwright, headed=False)
    try:
        run_inspect(session)
        return 0
    finally:
        session.browser.close()


# --------------------------------- main ------------------------------------


def parse_arguments(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="File new Zoom My Notes summaries into Obsidian."
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--login",
        action="store_true",
        help="Open a headed browser to establish the Zoom session.",
    )
    mode_group.add_argument(
        "--seed-existing",
        action="store_true",
        help="Mark all currently listed notes as seen without filing.",
    )
    mode_group.add_argument(
        "--inspect",
        action="store_true",
        help="Dump page diagnostics to inspect.json; file nothing.",
    )
    mode_group.add_argument(
        "--test-alert",
        action="store_true",
        help="Send one test failure-alert email and exit.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report what would be filed; write nothing, change no state.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=MAXIMUM_NOTES_PER_RUN,
        help=f"Maximum new notes per run (default {MAXIMUM_NOTES_PER_RUN}).",
    )
    return parser.parse_args(argv)


def _raise_run_deadline(signum: int, frame: FrameType | None) -> NoReturn:
    raise ZoomMyNotesError(
        FailureType.BROWSER_FAILED,
        f"Run exceeded the {RUN_DEADLINE_SECONDS}s deadline; aborting.",
    )


def main(argv: list[str] | None = None) -> int:
    arguments = parse_arguments(sys.argv[1:] if argv is None else argv)
    ensure_state_directory()
    exempt_from_failure_counting = bool(
        arguments.dry_run
        or arguments.inspect
        or arguments.login
        or arguments.seed_existing
        or arguments.test_alert
    )

    def handle_failure(state: RunState, error: ZoomMyNotesError) -> int:
        if exempt_from_failure_counting:
            log(f"Failure ({error.failure_type.value}): {error}")
            log(REMEDIATION_BY_FAILURE_TYPE[error.failure_type])
        else:
            record_failure(state, error)
        return 1

    # Single-instance lock for the whole run (released on process exit).
    lock_age_seconds: float | None = None
    if LOCK_PATH.exists():
        lock_age_seconds = time.time() - LOCK_PATH.stat().st_mtime
    lock_handle = LOCK_PATH.open("a+")
    try:
        fcntl.flock(lock_handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        if lock_age_seconds is not None and lock_age_seconds > STALE_LOCK_SECONDS:
            stale_error = ZoomMyNotesError(
                FailureType.BROWSER_FAILED,
                "Another zoom-my-notes run has held the lock for "
                f"{int(lock_age_seconds)}s; it appears hung.",
            )
            try:
                locked_state = RunState.load()
            except ZoomMyNotesError:
                locked_state = RunState()
            return handle_failure(locked_state, stale_error)
        log("Another zoom-my-notes run is already in progress; exiting.")
        lock_handle.close()
        return 0
    os.utime(LOCK_PATH, None)

    try:
        state = RunState.load()
    except ZoomMyNotesError as error:
        return handle_failure(RunState(), error)
    if arguments.test_alert:
        sent = send_failure_alert_email(
            FailureType.BROWSER_FAILED,
            "Test alert requested with --test-alert.",
            is_test=True,
        )
        lock_handle.close()
        return 0 if sent else 1
    if not arguments.login:
        signal.signal(signal.SIGALRM, _raise_run_deadline)
        signal.alarm(RUN_DEADLINE_SECONDS)
    try:
        with sync_playwright() as playwright:
            if arguments.login:
                return run_login(playwright)
            if arguments.seed_existing:
                return run_seed_existing(playwright, state)
            if arguments.inspect:
                return run_inspect_mode(playwright)
            return run_filing(
                playwright,
                state,
                dry_run=bool(arguments.dry_run),
                limit=max(1, int(arguments.limit)),
            )
    except ZoomMyNotesError as error:
        return handle_failure(state, error)
    except Exception as error:  # noqa: BLE001
        wrapped = ZoomMyNotesError(
            FailureType.BROWSER_FAILED, f"Unexpected error: {error!r}"
        )
        return handle_failure(state, wrapped)
    finally:
        signal.alarm(0)
        lock_handle.close()


if __name__ == "__main__":
    sys.exit(main())
