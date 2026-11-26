"""Send iMessages through the macOS Messages app via AppleScript."""

from __future__ import annotations

import subprocess
import sys

# Message text and target are passed as argv, never interpolated into the script,
# so quotes or special characters in a message can't break or inject AppleScript.
_SEND_TO_PERSON = """
on run argv
    set msg to item 1 of argv
    set target to item 2 of argv
    tell application "Messages"
        set svc to 1st account whose service type = iMessage
        send msg to participant target of svc
    end tell
end run
"""

_SEND_TO_GROUP = """
on run argv
    set msg to item 1 of argv
    set target to item 2 of argv
    tell application "Messages"
        send msg to chat id target
    end tell
end run
"""


class SendError(RuntimeError):
    pass


def send(kind: str, handle: str, body: str, *, dry_run: bool) -> None:
    if dry_run:
        print(f"[dry-run] -> {kind}:{handle}: {body}")
        return
    if sys.platform != "darwin":
        raise SendError("Sending requires macOS with Messages signed in.")
    script = _SEND_TO_GROUP if kind == "group" else _SEND_TO_PERSON
    result = subprocess.run(
        ["osascript", "-", body, handle],
        input=script,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        raise SendError(result.stderr.strip() or "osascript failed")


def list_chats() -> str:
    """Print Messages chat ids + names, to find group ids for your CSV."""
    script = 'tell application "Messages" to get {id, name} of every chat'
    result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    return result.stdout or result.stderr
