"""Deterministic scrubbing of assistant output.

Two problems this solves, both visible on a real device:

1. Some free models echo their own tool-call JSON into the visible answer.
   Internal arguments must never reach a conversation.
2. Models like to state which model they are. That claim is unverifiable and
   was wrong in practice ("I am GPT-4" while `openai/gpt-oss-120b` answered), so
   the client must rely on routing metadata instead.

Everything here is pure text processing: no database, no network, no imports
from the rest of the app, which keeps it trivially testable.
"""
from __future__ import annotations

import json
import re

_FENCE = re.compile(r"```(?:json|JSON)?\s*\n?(.*?)```", re.DOTALL)
_JSON_START = re.compile(r"^\s*[\[{]")

# Keys that only ever appear in an internal tool envelope.
_TOOL_KEYS = {"tool_calls", "tool_call_id", "tool", "tool_args", "arguments"}
_RESULT_KEYS = {"ok", "result", "error", "task_id", "objective"}

# "I am GPT-4", "jestem Claude", "as an AI model Gemini" …
_IDENTITY = re.compile(
    r"\b(?:"
    r"jestem|jako\s+model|nazywam\s+si[eę]|"
    r"i\s+am|i'm|as\s+an?\s+(?:ai\s+)?model|my\s+model\s+is"
    r")\s+(?:an?\s+)?(?:ai\s+)?"
    r"(gpt|chatgpt|claude|gemini|llama|mistral|qwen|deepseek|grok|copilot|bard)\b",
    re.IGNORECASE,
)

_UUID = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b",
    re.IGNORECASE,
)

_SUCCESS = re.compile(
    r"\b(utworzono|utworzy[łl]em|doda[łl]em|zaplanowano|zaplanowa[łl]em|"
    r"uruchomiono|uruchomi[łl]em|gotowe|zrobione|wykonano|"
    r"created|scheduled|started|done|success)\b",
    re.IGNORECASE,
)

_JSON_REQUEST = re.compile(r"\bjson\b|```|sformatuj|format\s+json", re.IGNORECASE)


def is_tool_payload(text: str) -> bool:
    """True when `text` is a JSON object that looks like our tool envelope."""
    body = (text or "").strip()
    if not body or not _JSON_START.match(body):
        return False
    try:
        parsed = json.loads(body)
    except Exception:  # noqa: BLE001
        return False
    if not isinstance(parsed, dict):
        return False
    keys = set(parsed)
    if keys & _TOOL_KEYS:
        return True
    # {"ok": false, "error": ...} / {"ok": true, "result": ...} wrappers
    return "ok" in keys and bool(keys & (_RESULT_KEYS - {"ok"}))


def strip_tool_payloads(text: str) -> str:
    """Remove tool-call JSON from visible content, keeping normal prose."""
    if not text:
        return text
    out = text
    for match in _FENCE.finditer(text):
        if is_tool_payload(match.group(1)):
            out = out.replace(match.group(0), "")
    out = out.strip()
    if is_tool_payload(out):
        return ""
    # Collapse the blank lines the removed blocks leave behind.
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


def user_requested_json(user_text: str) -> bool:
    """A user who explicitly asked for JSON keeps whatever the model produced."""
    return bool(_JSON_REQUEST.search(user_text or ""))


def scrub_task_ids(text: str, tasks: list[dict]) -> tuple[str, bool]:
    """Replace created-task UUIDs with their titles.

    Returns (text, changed). Any other UUID is left alone: it may be legitimate
    content the user asked for.
    """
    changed = False
    out = text or ""
    for task in tasks:
        task_id = str(task.get("id") or "")
        title = str(task.get("title") or "").strip()
        if task_id and task_id in out and title:
            out = out.replace(task_id, f"„{title}”")
            changed = True
    return out, changed


def detect_identity_claim(text: str) -> bool:
    """True when the model stated a concrete vendor/model identity."""
    return bool(_IDENTITY.search(text or ""))


def claims_success(text: str) -> bool:
    return bool(_SUCCESS.search(text or ""))


def scrub_uncreated_uuids(text: str, created: list[dict], remove_unknown: bool = False) -> str:
    """Optionally drop leftover UUIDs when a turn was about task creation."""
    if not remove_unknown:
        return text
    keep = {str(t.get("id")) for t in created if t.get("id")}
    def repl(match: re.Match) -> str:
        return match.group(0) if match.group(0) in keep else ""
    return _UUID.sub(repl, text or "")


def failure_notice(failed: list[dict]) -> str:
    """Deterministic, honest line appended when a tool failed."""
    if not failed:
        return ""
    parts = []
    for item in failed:
        name = str(item.get("tool") or "narzędzie")
        err = item.get("error")
        if isinstance(err, dict):
            err = err.get("error") or err.get("detail") or json.dumps(err, ensure_ascii=False)
        parts.append(f"`{name}` — {str(err)[:160]}")
    return "Nie udało się wykonać: " + "; ".join(parts) + "."


def finalize_tool_text(content: str, created: list[dict], failed: list[dict]) -> str:
    """Make the visible answer match what the tools actually did.

    - created task UUIDs become their titles (the UI shows a card, not a hash);
    - if task creation failed, a success claim is replaced with the failure;
    - any other failure is appended as a plain, honest line.
    """
    text = (content or "").strip()
    if not text:
        if created:
            titles = ", ".join(f"„{t.get('title') or 'Zadanie'}”" for t in created)
            return f"Utworzono zadanie: {titles}."
        return failure_notice(failed)

    text, _ = scrub_task_ids(text, created)
    text = scrub_uncreated_uuids(text, created, remove_unknown=bool(created))

    failed_create = [f for f in failed if f.get("tool") == "create_task"]
    if failed_create and claims_success(text):
        return failure_notice(failed_create)
    if failed:
        notice = failure_notice(failed)
        if notice not in text:
            text = text.rstrip() + "\n\n" + notice
    return text.strip()


_METADATA_BLOCK = re.compile(
    r"(?im)^\s*(?:\*\*)?metadata(?:\*\*)?\s*:?\s*\n(?:\s*[-*•].*\n?)+")
_METADATA_LINES = re.compile(
    r"(?im)^\s*(?:\*\*)?(provider|model|alias|routing|zero_cost|tokens?)(?:\*\*)?\s*:.*\n?")
_UNSPECIFIED = re.compile(r"(?i)\b(unspecified|nieokre[sś]lony|unknown model)\b")


def strip_metadata_block(text: str) -> str:
    """Remove provider/model metadata dumps a model may append on its own.

    The verified routing lives in structured fields, never in prose. Only whole
    metadata blocks are removed, so a user who asks for a technical table keeps it.
    """
    if not text:
        return text
    out = _METADATA_BLOCK.sub("", text)
    stripped = out.strip()
    # a bare "provider: ... / model: ..." dump is metadata too
    if any(_UNSPECIFIED.search(line) for line in stripped.splitlines()):
        lines = [line for line in stripped.splitlines()
                 if not _METADATA_LINES.match(line) and not _UNSPECIFIED.search(line)]
        out = "\n".join(lines)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


VOICE_MARKDOWN = re.compile(r"(^|\s)(#{1,6}\s|\*\*|__|`|\[[^\]]*\]\([^)]*\))")
VOICE_BULLETS = re.compile(r"(?m)^\s*[-*•]\s+")


def for_speech_style(text: str) -> str:
    """Flatten markdown-ish formatting for a spoken answer."""
    if not text:
        return text
    out = VOICE_BULLETS.sub("", text)
    out = out.replace("**", "").replace("__", "").replace("`", "")
    out = re.sub(r"^#{1,6}\s*", "", out, flags=re.MULTILINE)
    return re.sub(r"[ \t]+", " ", out).strip()
