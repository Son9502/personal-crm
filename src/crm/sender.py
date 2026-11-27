"""Send iMessages through the macOS Messages app via AppleScript."""

from __future__ import annotations

import subprocess
import sys

# Message text and target are passed as argv, never interpolated into the script,
# so quotes or special characters in a message can't break or inject AppleScript.
# {service} is filled from a fixed allow-list below, never from user input.
_SEND_TO_PERSON = """
on run argv
    set msg to item 1 of argv
    set target to item 2 of argv
    tell application "Messages"
        set svc to 1st account whose service type = {service}
        send msg to participant target of svc
    end tell
end run
"""
_SERVICE_TYPES = {"imessage": "iMessage", "sms": "SMS"}
SERVICES = tuple(_SERVICE_TYPES)
TIMEOUT_SECONDS = 30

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


class SendTimeout(SendError):
    """Messages didn't answer in time. The message may or may not have been sent."""


def send(kind: str, handle: str, body: str, *, dry_run: bool, service: str = "imessage") -> None:
    """Send one message. `service` ("imessage" or "sms") applies to people; a group chat
    id already says which service it uses. SMS needs Text Message Forwarding turned on
    on your iPhone for this Mac."""
    if dry_run:
        via = "" if kind == "group" else f" via {service}"
        print(f"[dry-run] -> {kind}:{handle}{via}: {body}")
        return
    if sys.platform != "darwin":
        raise SendError("Sending requires macOS with Messages signed in.")
    if kind == "group":
        script = _SEND_TO_GROUP
    else:
        if service not in _SERVICE_TYPES:
            raise SendError(
                f"Can't send via {service!r}. Set the contact's service to imessage or sms "
                "(crm contact edit <id> --service sms)."
            )
        script = _SEND_TO_PERSON.replace("{service}", _SERVICE_TYPES[service])
    try:
        result = subprocess.run(
            ["osascript", "-", body, handle],
            input=script,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        raise SendTimeout(
            f"Messages didn't respond within {TIMEOUT_SECONDS}s; it may still have sent"
        ) from None
    if result.returncode != 0:
        raise SendError(result.stderr.strip() or "osascript failed")


def list_chats() -> str:
    """Print Messages chat ids + names, to find group ids for your CSV."""
    script = 'tell application "Messages" to get {id, name} of every chat'
    result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    return result.stdout or result.stderr
