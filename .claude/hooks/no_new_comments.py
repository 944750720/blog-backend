"""Claude Code hook that rejects agent edits adding Python comments."""

import io
import json
import os
import re
import subprocess
import sys
import tempfile
import tokenize
from collections import Counter
from pathlib import Path
from typing import Any, Final

_PATTERN_DIRECTIVE: Final = re.compile(
    r"#\s*(type:\s*ignore|pyright:|noqa|ruff:|fmt:|isort:|pragma:)|#!"
)
_PATTERN_CAST: Final = re.compile(r"\bcast\(")
_PROJECT_ROOT: Final = Path(os.environ["CLAUDE_PROJECT_DIR"]).resolve()
_BLOCKED_EXIT_CODE: Final = 2


def main() -> int:
    """Dispatch one hook event read from stdin.

    Returns:
        The process exit code; 2 reports the added comments to the agent.
    """
    event: dict[str, Any] = json.load(sys.stdin)
    if event["tool_name"] != "Bash":
        return _check_file_edit(event["tool_input"])

    snapshot = Path(tempfile.gettempdir()) / f"claude-comments-{event['tool_use_id']}.json"
    if event["hook_event_name"] == "PreToolUse":
        snapshot.write_text(json.dumps(_project_comments()))
        return 0
    before: dict[str, list[str]] = json.loads(snapshot.read_text())
    snapshot.unlink()
    return _report(
        {
            path: _added(before.get(path, []), comments)
            for path, comments in _project_comments().items()
        }
    )


def _check_file_edit(tool_input: dict[str, Any]) -> int:
    path = Path(tool_input["file_path"]).resolve()
    if path.suffix != ".py" or not path.is_relative_to(_PROJECT_ROOT):
        return 0
    before = path.read_text() if path.exists() else ""
    after = _content_after(before, tool_input)
    return _report({str(path): _added(_comments(before), _comments(after))})


def _content_after(before: str, tool_input: dict[str, Any]) -> str:
    if "content" in tool_input:
        return tool_input["content"]
    limit = -1 if tool_input.get("replace_all") else 1
    return before.replace(tool_input["old_string"], tool_input["new_string"], limit)


def _project_comments() -> dict[str, list[str]]:
    listing = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "*.py"],
        cwd=_PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    paths = (_PROJECT_ROOT / name for name in listing.split("\0") if name)
    return {str(path): _comments(path.read_text()) for path in paths if path.is_file()}


def _comments(source: str) -> list[str]:
    found: list[str] = []
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.COMMENT and not _is_allowed(token):
                found.append(token.string)
    except (tokenize.TokenError, SyntaxError):
        return found
    return found


def _is_allowed(token: tokenize.TokenInfo) -> bool:
    return bool(_PATTERN_DIRECTIVE.match(token.string) or _PATTERN_CAST.search(token.line))


def _added(before: list[str], after: list[str]) -> list[str]:
    if len(after) <= len(before):
        return []
    return list((Counter(after) - Counter(before)).elements())


def _report(added: dict[str, list[str]]) -> int:
    lines = [f"{path}: {comment}" for path, comments in added.items() for comment in comments]
    if not lines:
        return 0
    print(
        "New Python comments are not allowed in this project (CLAUDE.md, 'Comments are opt-in'). "
        "Remove the ones you wrote; leave any that came from git or the user:",
        *lines,
        sep="\n",
        file=sys.stderr,
    )
    return _BLOCKED_EXIT_CODE


if __name__ == "__main__":
    sys.exit(main())
