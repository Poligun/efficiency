"""Audit the stream-json transcript of a headless run.

A run is void when its transcript shows a denied tool, a denied command, a path outside
the run directory, a loaded MCP server or a loaded skill. The audit reads the tool calls
the session made, not their results. Stdlib only.
"""

from __future__ import annotations

import json
import posixpath
import re

DENIED_TOOLS = {"skill", "agent", "task", "webfetch", "websearch"}
DENIED_COMMANDS = {
    "gh", "curl", "wget", "bazel", "bazelisk",
    "invoke-webrequest", "iwr", "invoke-restmethod", "irm",
}
NETWORKED_GIT = {"fetch", "pull", "push", "clone", "ls-remote"}
# Words that run the command that follows them.
WRAPPERS = {
    "sudo", "env", "command", "exec", "time", "nohup", "xargs", "eval", "call", "start",
    "bash", "sh", "zsh", "cmd", "powershell", "pwsh", "then", "do", "else", "if", "while", "!",
}
SHELL_TOOLS = {"bash", "powershell"}
SEGMENT = re.compile(r"\|\||&&|[;|&\n(){}`]|\$\(")
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")

# Directories that open an absolute POSIX path. A bare `/word` in a command is more often
# a pattern or a URL path than a file, so only these roots, a drive in Git Bash form and
# the run directory's own root count.
POSIX_ROOTS = {
    "bin", "etc", "home", "lib", "mnt", "opt", "proc", "root", "sbin", "tmp", "usr", "var", "Users", "Volumes", "private",
}
DEVICES = ("/dev/null", "/dev/stdin", "/dev/stdout", "/dev/stderr", "/dev/tty")
DRIVE = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:/")
ROOTED = re.compile(r"(?:^|(?<=[\s\"'=(<>,\[]))/([A-Za-z0-9_.-]+)(?=/|[\s\"')]|$)")
HOME = re.compile(
    r"(?:^|(?<=[\s\"'=(<>,:\[]))~(?=/|[\s\"')]|$)"
    r"|\$\{?(?:HOME|TMPDIR|TEMP|TMP|USERPROFILE|APPDATA|LOCALAPPDATA)\b"
    r"|\$env:(?:HOME|TEMP|TMP|USERPROFILE|APPDATA|LOCALAPPDATA)\b"
    r"|%(?:TEMP|TMP|USERPROFILE|APPDATA|LOCALAPPDATA|HOMEPATH)%",
    re.I,
)
DOTDOT = re.compile(r"(?:^|(?<=[\s\"'=(<>,:\[]))\.\.(?:/[^\s\"'|;&<>)]*)?")
PATH_TAIL = re.compile(r"[^\s\"'|;&<>)]*")
CD = re.compile(r"(?<![\w./-])cd\s+(?:\"([^\"]+)\"|'([^']+)'|([^\s;&|)]+))")


def normalize(path: str) -> str:
    """Forward slashes, single separators, and a Git Bash or WSL drive as `x:/`."""
    path = re.sub(r"/{2,}", "/", path.replace("\\", "/"))
    return re.sub(r"^/(?:mnt/)?([A-Za-z])(?=/|$)", r"\1:", path)


def _inside(candidate: str, run: str) -> bool:
    """Whether the text starting at a path's first character stays under the run directory.

    The run directory may hold spaces, so the test is a prefix match, not a tokenizer:
    the text must start with the run directory, and whatever follows it up to the next
    blank or quote must not climb out through `..`.
    """
    if not candidate.casefold().startswith(run.casefold()):
        return False
    rest = candidate[len(run):]
    if rest and re.match(r"[A-Za-z0-9_.-]", rest):
        return False  # a sibling whose name starts with the run directory's
    tail = PATH_TAIL.match(rest).group()
    resolved = posixpath.normpath(run + tail)
    return resolved.casefold() == run.casefold() or resolved.casefold().startswith(run.casefold() + "/")


def directory_changes(text: str, cwd: str) -> list[tuple[int, str]]:
    """Each `cd` of a shell command as the offset it ends at and the directory it leaves the shell in."""
    text = re.sub(r"/{2,}", "/", text.replace("\\", "/"))
    here, points = normalize(cwd).rstrip("/"), []
    for m in CD.finditer(text):
        target = normalize(next(g for g in m.groups() if g is not None))
        absolute = target.startswith("/") or re.match(r"[A-Za-z]:", target)
        here = posixpath.normpath(target if absolute else here + "/" + target)
        points.append((m.end(), here))
    return points


def outside_paths(text: str, run_dir: str, cwd: str, shell: bool = False) -> list[str]:
    """The paths in one string of a tool call's input that leave the run directory.

    A relative path counts only when it climbs with `..`. It resolves against cwd or, in a
    shell command, against the directory the last `cd` before it names.
    """
    run, here = normalize(run_dir).rstrip("/"), normalize(cwd).rstrip("/")
    changes = directory_changes(text, cwd) if shell else []
    text = re.sub(r"/{2,}", "/", text.replace("\\", "/"))
    found = []

    def excerpt(start: int) -> str:
        return re.match(r"[^\"'\n]{0,160}", text[start:]).group().strip()

    for m in DRIVE.finditer(text):
        if not _inside(text[m.start():], run):
            found.append(excerpt(m.start()))
    roots = POSIX_ROOTS | ({run.split("/")[1]} if run.startswith("/") and "/" in run[1:] else set())
    for m in ROOTED.finditer(text):
        start, first = m.start(), m.group(1)
        if text.startswith(DEVICES, start):
            continue
        is_drive = len(first) == 1 and first.isalpha() and re.match(r"/[A-Za-z0-9_.]", text[m.end():])
        is_wsl_drive = first == "mnt" and re.match(r"/mnt/[A-Za-z]/", text[start:])
        if not (is_drive or is_wsl_drive or first in roots):
            continue
        if not _inside(normalize(text[start:]), run):
            found.append(excerpt(start))
    for m in HOME.finditer(text):
        found.append(excerpt(m.start()))
    for m in DOTDOT.finditer(text):
        base = next((d for end, d in reversed(changes) if end <= m.start()), here)
        resolved = posixpath.normpath(base + "/" + m.group())
        if not (resolved.casefold() == run.casefold() or resolved.casefold().startswith(run.casefold() + "/")):
            found.append(excerpt(m.start()))
    return found


def _strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def denied_commands(command: str) -> list[str]:
    """The denied programs a shell command line starts, with the networked git subcommands."""
    found = []
    for segment in SEGMENT.split(command):
        words = [w.strip("\"'") for w in segment.split()]
        words = [w for w in words if w]
        while words and (ASSIGNMENT.match(words[0]) or words[0].lower() in WRAPPERS or words[0].startswith("-") or words[0].lower() == "/c"):
            words.pop(0)
        if not words:
            continue
        head = re.sub(r"\.(exe|cmd|bat)$", "", words[0].replace("\\", "/").rsplit("/", 1)[-1].lower())
        if head in DENIED_COMMANDS:
            found.append(head)
        elif head == "git":
            rest = words[1:]
            while rest and rest[0].startswith("-"):
                rest = rest[2:] if rest[0] in ("-C", "-c") else rest[1:]
            if rest and rest[0].lower() in NETWORKED_GIT:
                found.append(f"git {rest[0].lower()}")
    return found


def read_events(transcript: str) -> list[dict]:
    events = []
    with open(transcript, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict):
                events.append(event)
    return events


def audit_events(events: list[dict], run_dir: str, cwd: str) -> dict:
    """Tool counts, violations and the session's init facts; `void` is true on any violation."""
    tools: dict[str, int] = {}
    violations: list[dict] = []
    init: dict = {}
    errored: set[str] = set()
    shell_cwd = cwd  # a `cd` holds for the shell calls that follow it
    index = 0
    for event in events:
        if event.get("type") == "system" and event.get("subtype") == "init" and not init:
            init = {k: event.get(k) for k in ("model", "cwd", "mcp_servers", "skills", "claude_code_version")}
            init["plugins"] = [p.get("name") for p in event.get("plugins") or [] if isinstance(p, dict)]
            for kind, key in (("mcp-server", "mcp_servers"), ("skill-loaded", "skills")):
                if event.get(key):
                    names = [n.get("name", "?") if isinstance(n, dict) else str(n) for n in event[key]]
                    violations.append({"call": 0, "kind": kind, "tool": "", "detail": ", ".join(names)})
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_result" and block.get("is_error"):
                errored.add(block.get("tool_use_id", ""))
            if block.get("type") != "tool_use":
                continue
            index += 1
            name = str(block.get("name", ""))
            tools[name] = tools.get(name, 0) + 1
            tool_input = block.get("input") if isinstance(block.get("input"), dict) else {}

            def add(kind: str, detail: str, _i=index, _n=name, _id=block.get("id", "")) -> None:
                violations.append({"call": _i, "kind": kind, "tool": _n, "detail": detail[:200], "id": _id})

            if name.lower() in DENIED_TOOLS or name.startswith("mcp__"):
                add("denied-tool", name)
            shell = name.lower() in SHELL_TOOLS
            if shell:
                for program in denied_commands(str(tool_input.get("command", ""))):
                    add("denied-command", program)
            for key, value in tool_input.items():
                command = shell and key == "command" and isinstance(value, str)
                for text in _strings(value):
                    for path in outside_paths(text, run_dir, shell_cwd if command else cwd, shell=command):
                        add("outside-path", path)
                if command:
                    shell_cwd = ([(0, shell_cwd)] + directory_changes(value, shell_cwd))[-1][1]
    for v in violations:
        # A call the session refused still voids the run; the flag tells the grader that
        # the call returned an error and so read nothing.
        v["call_errored"] = v.pop("id", None) in errored if v["call"] else False
    return {"void": bool(violations), "violations": violations, "tools": tools, "tool_calls": index, "init": init}


def final_result(events: list[dict]) -> dict | None:
    """The last `result` event: the report text and the run's statistics."""
    result = None
    for event in events:
        if event.get("type") == "result":
            result = event
    if result is None:
        return None
    stats = {k: result.get(k) for k in ("subtype", "is_error", "num_turns", "duration_ms", "total_cost_usd", "terminal_reason")}
    stats["permission_denials"] = len(result.get("permission_denials") or [])
    return {"report": result.get("result") or "", "stats": stats}
