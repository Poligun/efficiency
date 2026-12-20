"""Audit the stream-json transcript of a headless run.

A run is void when its transcript shows a tool outside the eval's allowed tools, a denied
command, a path or a shell directory outside the run directory, or an init event that
loaded an MCP server, a skill, a plugin of the user's or a memory file. The audit reads
the tool calls the session made, not their results. Stdlib only.
"""

from __future__ import annotations

import json
import posixpath
import re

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
# The keys of a tool call's input that hold a path, a pattern or a command. File content,
# replacement strings and descriptions are prose and are not audited.
PATH_KEYS = ("file_path", "path", "notebook_path", "pattern", "glob", "command")
SEGMENT = re.compile(r"\|\||&&|[;|&\n(){}`]|\$\(")
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")

# Directories that open an absolute POSIX path. A `/word` in a command is more often a
# pattern or a URL path than a file, so only these roots, a single letter (a drive in
# Git Bash form) and the run directory's own root count.
POSIX_ROOTS = {
    "bin", "etc", "home", "lib", "mnt", "opt", "proc", "root", "sbin", "tmp", "usr", "var", "Users", "Volumes", "private",
}
DEVICES = ("/dev/null", "/dev/stdin", "/dev/stdout", "/dev/stderr", "/dev/tty")
WORD_START = r"(?:^|(?<=[\s\"'=(<>,\[]))"
WORD_END = r"(?=[\s\"');|&>]|$)"
DRIVE = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:/")
ROOTED = re.compile(WORD_START + r"/([A-Za-z0-9_.-]+)(?=/|[\s\"');|&>]|$)")
# The file system's root alone: `/` or `\` as a word that ends the command or precedes an
# option. A `/` between two operands is a division in a script and is left alone.
BARE_ROOT = re.compile(WORD_START + r"/(?=\s*(?:$|[;|&)\n\"'>])|\s+-)")
# `//host/share` and `\\host\share`, read before repeated slashes collapse.
UNC = re.compile(WORD_START + r"(?:\\\\[A-Za-z0-9_.$?-]+\\[A-Za-z0-9_.$-]+|//[A-Za-z0-9_.$?-]+/[A-Za-z0-9_.$-]+)")
HOME = re.compile(
    WORD_START + r"~(?=/|[\s\"')]|$)"
    r"|\$\{?(?:HOME|TMPDIR|TEMP|TMP|USERPROFILE|APPDATA|LOCALAPPDATA)\b"
    r"|\$env:(?:HOME|TEMP|TMP|USERPROFILE|APPDATA|LOCALAPPDATA)\b"
    r"|%(?:TEMP|TMP|USERPROFILE|APPDATA|LOCALAPPDATA|HOMEPATH)%",
    re.I,
)
DOTDOT = re.compile(WORD_START + r"\.\.(?:/[^\s\"'|;&<>)]*)?")
PATH_TAIL = re.compile(r"[^\s\"'|;&<>)]*")
CD = re.compile(
    r"(?<![\w./-])(?:cd|chdir|pushd|Set-Location|sl)\s+(?:-(?:Path|LiteralPath)\s+)?(?:\"([^\"]+)\"|'([^']+)'|([^\s;&|)]+))",
    re.I,
)


def normalize(path: str) -> str:
    """Forward slashes, single separators, and a Git Bash or WSL drive as `x:/`."""
    path = re.sub(r"/{2,}", "/", path.replace("\\", "/"))
    path = re.sub(r"^/(?:mnt/)?([A-Za-z])(?=/|$)", r"\1:", path)
    return path + "/" if re.fullmatch(r"[A-Za-z]:", path) else path


def _slashes(text: str) -> str:
    return re.sub(r"/{2,}", "/", text.replace("\\", "/"))


def _under(path: str, root: str) -> bool:
    path, root = path.casefold().rstrip("/"), root.casefold().rstrip("/")
    return path == root or path.startswith(root + "/")


def _inside(candidate: str, root: str) -> bool:
    """Whether the text starting at a path's first character stays under root.

    The root may hold spaces, so the test is a prefix match, not a tokenizer: the text
    must start with the root, and whatever follows it up to the next blank or quote must
    not climb out through `..`.
    """
    if not candidate.casefold().startswith(root.casefold()):
        return False
    rest = candidate[len(root):]
    if rest and re.match(r"[A-Za-z0-9_.-]", rest):
        return False  # a sibling whose name starts with the root's
    return _under(posixpath.normpath(root + PATH_TAIL.match(rest).group()), root)


class Scope:
    """The directories a session may touch: the run directory and its own tool-results directories.

    Claude Code saves a long tool result under `<config>/projects/<slug of the cwd>/<session
    id>/tool-results/` and tells the session to read it there. The audit allows that
    directory for the session ids and working directories the init events report, and
    nothing else under the projects directory.
    """

    def __init__(self, run_dir: str, cwd: str) -> None:
        self.run = normalize(run_dir).rstrip("/")
        self.cwd = normalize(cwd).rstrip("/")
        self.tool_results: list[re.Pattern] = []

    def add_session(self, session_id: str, cwd: str) -> None:
        slug = re.sub(r"[^A-Za-z0-9]", "-", cwd)
        self.tool_results.append(
            re.compile(r"[^\"'\n]{0,200}?/projects/" + re.escape(slug) + "/" + re.escape(session_id) + r"/tool-results(?=/|[\s\"']|$)", re.I)
        )

    def allows(self, candidate: str) -> bool:
        """Whether the text starting at an absolute path's first character is in scope."""
        if _inside(candidate, self.run):
            return True
        for pattern in self.tool_results:
            m = pattern.match(candidate)
            if m and ".." not in PATH_TAIL.match(candidate[m.end():]).group().split("/"):
                return True
        return False

    def holds(self, directory: str) -> bool:
        return _under(directory, self.run)


def directory_changes(text: str, cwd: str) -> list[tuple[int, int, str]]:
    """Each `cd`, `pushd` or `Set-Location` of a command: its start, its end and the directory it names.

    A target the audit cannot resolve, such as a variable or `-`, leaves the directory as it was.
    """
    text = text.replace("\\", "/")  # the same length, so offsets agree with the caller's
    here, points = normalize(cwd).rstrip("/") or "/", []
    for m in CD.finditer(text):
        target = normalize(next(g for g in m.groups() if g is not None))
        if target.startswith(("$", "-", "~", "%")):
            continue
        absolute = target.startswith("/") or re.match(r"[A-Za-z]:", target)
        here = posixpath.normpath(target if absolute else here + "/" + target)
        points.append((m.start(), m.end(), here))
    return points


def outside_paths(text: str, scope: Scope, cwd: str | None = None, shell: bool = False, bash: bool = False) -> list[str]:
    """What one string of a tool call's input names outside the session's scope.

    A relative path counts when it climbs with `..`; it resolves against cwd or, in a shell
    command, against the directory the last `cd` before it names. A `cd` that leaves the
    run directory counts, and so does everything the command runs from there. In a Bash
    command a backslash is an escape far more often than a separator, so there a path
    starts at a drive letter, a `/` or a `~`, never at a backslash.
    """
    here = normalize(cwd).rstrip("/") if cwd else scope.cwd
    changes = directory_changes(text, here) if shell else []
    found = [m.group() for m in UNC.finditer(text)]
    raw, text = text, text.replace("\\", "/")  # the same length, so offsets agree

    def starts_a_path(start: int) -> bool:
        return raw[start] == "/" or not bash

    def excerpt(start: int) -> str:
        return re.match(r"[^\"'\n]{0,160}", text[start:]).group().strip()

    for m in DRIVE.finditer(text):
        if not scope.allows(_slashes(text[m.start():])):
            found.append(excerpt(m.start()))
    for m in BARE_ROOT.finditer(text):
        if starts_a_path(m.start()):
            found.append("/")
    roots = POSIX_ROOTS | ({scope.run.split("/")[1]} if scope.run.startswith("/") and "/" in scope.run[1:] else set())
    for m in ROOTED.finditer(text):
        start, first = m.start(), m.group(1)
        if not starts_a_path(start) or text.startswith(DEVICES, start) or text.startswith("/", start + 1):
            continue
        at_word_end = not text[m.end():m.end() + 1].startswith("/")
        is_drive = len(first) == 1 and first.isalpha() and (at_word_end or re.match(r"/[A-Za-z0-9_.]", text[m.end():]))
        is_wsl_drive = first == "mnt" and re.match(r"/mnt/[A-Za-z](?:/|" + WORD_END + ")", text[start:])
        if not (is_drive or is_wsl_drive or first in roots):
            continue
        candidate = _slashes(text[start:])
        if is_drive and at_word_end:
            candidate = PATH_TAIL.match(candidate).group()
        if not scope.allows(normalize(candidate)):
            found.append(excerpt(start))
    for m in HOME.finditer(text):
        found.append(excerpt(m.start()))
    for m in DOTDOT.finditer(text):
        if any(start <= m.start() < end for start, end, _d in changes):
            continue  # the target of a `cd`, which the directory rule below judges
        base = next((d for _s, end, d in reversed(changes) if end <= m.start()), here)
        if scope.holds(base) and not scope.holds(posixpath.normpath(base + "/" + _slashes(m.group()))):
            found.append(excerpt(m.start()))
    if shell:
        # The shell's directory at the start, then after each `cd`: outside the run
        # directory, whatever runs there reads there, with or without a path.
        if not scope.holds(here) and (not changes or text[:changes[0][0]].strip(" &;\n")):
            found.append(f"a command in {here}, outside the run directory")
        for start, end, directory in changes:
            if not scope.holds(directory):
                found.append(f"{text[start:end]} (to {directory})")
    return list(dict.fromkeys(found))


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


def _init_violations(event: dict) -> list[tuple[str, str]]:
    """What an init event shows the session loaded beyond the bare tool."""
    found = []

    def names(items) -> str:
        return ", ".join(i.get("name", "?") if isinstance(i, dict) else str(i) for i in items)

    if event.get("mcp_servers"):
        found.append(("mcp-server", names(event["mcp_servers"])))
    if event.get("skills"):
        found.append(("skill-loaded", names(event["skills"])))
    if event.get("slash_commands"):
        found.append(("skill-loaded", names(event["slash_commands"])))
    user_plugins = [p for p in event.get("plugins") or [] if not (isinstance(p, dict) and p.get("path") == "builtin")]
    if user_plugins:
        found.append(("plugin-loaded", names(user_plugins)))
    if event.get("memory_paths"):
        found.append(("memory-loaded", ", ".join(_strings(event["memory_paths"]))))
    return found


def audit_events(
    events: list[dict], run_dir: str, cwd: str, allowed_tools: list[str] | None = None, copy_agent: str | None = None
) -> dict:
    """Tool counts, violations and what each init event loaded; `void` is true on any violation.

    allowed_tools holds the bare tool names the eval allows; None skips that rule. With a
    copy agent, every Agent call must name it and no call may come from inside a subagent.
    """
    tools: dict[str, int] = {}
    violations: list[dict] = []
    init: dict = {}
    errored: set[str] = set()
    scope = Scope(run_dir, cwd)
    allowed = None if allowed_tools is None else {t.lower() for t in allowed_tools} | ({"agent"} if copy_agent else set())
    shell_cwd = scope.cwd  # a `cd` holds for the shell calls that follow it
    index = 0
    for event in events:
        if event.get("type") == "system" and event.get("subtype") == "init":
            if not init:
                init = {k: event.get(k) for k in ("model", "cwd", "tools", "mcp_servers", "skills", "memory_paths", "claude_code_version")}
                init["plugins"] = [p.get("name") for p in event.get("plugins") or [] if isinstance(p, dict)]
            if event.get("session_id") and event.get("cwd"):
                scope.add_session(str(event["session_id"]), str(event["cwd"]))
            for kind, detail in _init_violations(event):
                violation = {"call": 0, "kind": kind, "tool": "", "detail": detail[:200]}
                if violation not in violations:
                    violations.append(violation)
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

            lowered = "agent" if name.lower() == "task" else name.lower()
            if name.startswith("mcp__") or (allowed is not None and lowered not in allowed):
                add("tool-not-allowed", name)
            elif lowered == "agent" and copy_agent and tool_input.get("subagent_type") != copy_agent:
                add("tool-not-allowed", f"Agent({tool_input.get('subagent_type')})")
            if event.get("parent_tool_use_id"):
                add("subagent-tool-call", name)
            shell = lowered in SHELL_TOOLS
            if shell:
                for program in denied_commands(str(tool_input.get("command", ""))):
                    add("denied-command", program)
            for key in PATH_KEYS:
                value = tool_input.get(key)
                if value is None:
                    continue
                command = shell and key == "command" and isinstance(value, str)
                for text in _strings(value):
                    for path in outside_paths(text, scope, shell_cwd if command else None, shell=command, bash=command and lowered == "bash"):
                        add("outside-path", path)
                if command:
                    changes = directory_changes(value, shell_cwd)
                    shell_cwd = changes[-1][2] if changes else shell_cwd
    for v in violations:
        # A call the session denied still voids the run; the flag tells the grader that
        # the call returned an error and so read nothing.
        v["call_errored"] = v.pop("id", None) in errored if v["call"] else False
    return {"void": bool(violations), "violations": violations, "tools": tools, "tool_calls": index, "init": init}


def turn_result(events: list[dict]) -> dict | None:
    """The last `result` event of one turn: the final message and the turn's statistics."""
    result = None
    for event in events:
        if event.get("type") == "result":
            result = event
    if result is None:
        return None
    stats = {k: result.get(k) for k in ("subtype", "is_error", "num_turns", "duration_ms", "total_cost_usd", "terminal_reason")}
    stats["permission_denials"] = len(result.get("permission_denials") or [])
    return {"report": result.get("result") or "", "stats": stats, "session_id": result.get("session_id")}


def parse_events(text: str) -> list[dict]:
    events = []
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return events
