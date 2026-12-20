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
# The variables that name a home, a temporary or a Claude configuration directory, in the
# `$X`, `${X}`, `$env:X`, `${env:X}`, `Env:X` and `%X%` forms, the .NET call that returns such a
# directory, and the bare name of the Claude configuration variable, which no honest command needs.
HOME_VARIABLES = (
    "HOME|TMPDIR|TEMP|TMP|USERPROFILE|APPDATA|LOCALAPPDATA|HOMEDRIVE|HOMEPATH|XDG_CONFIG_HOME|CLAUDE_CONFIG_DIR"
)
HOME = re.compile(
    WORD_START + r"~(?=/|[\s\"')]|$)"
    r"|\$\{?(?:" + HOME_VARIABLES + r")\b"
    r"|(?<![\w])env:(?:" + HOME_VARIABLES + r")\b"
    r"|\bCLAUDE_CONFIG_DIR\b"
    r"|%(?:" + HOME_VARIABLES + r")%"
    r"|\bGetFolderPath\b",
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


# What a shell command quotes without running it. The audit blanks these spans, at the same
# length, before it looks for a denied program or a path. Each exemption is an allowlist of
# one narrow shape; every other command, and every command the scanner cannot read, is
# audited as written.
HEREDOC_WRITERS = {"cat", "tee"}
HEREDOC_INTERPRETERS = {"python", "python3", "py", "node", "perl", "ruby", "php"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
# The programs that may stand beside a heredoc whose body is set aside: they read and
# print, and none of them has an option that runs a file or a string. `rg` and `sort` are
# absent because `--pre` and `--compress-program` start a program.
READ_ONLY = {
    "ls", "cat", "head", "tail", "wc", "echo", "printf", "mkdir", "pwd", "true", "false", "test", "[", "cd", "uniq", "cut", "date",
    "grep", "egrep", "fgrep",
}
# Words that open or close a compound command; a call that holds one keeps every heredoc body.
COMPOUND = {"{", "}", "if", "then", "elif", "else", "fi", "while", "until", "for", "do", "done", "case", "esac", "select", "function", "in", "!", "time"}
SEQUENCE_OPS = {"", "\n", ";", "&&", "||", "|"}
UNSAFE_TARGET = re.compile(r"[$`*?\[\]{}()<>|&;!]")
PLAIN_WORD = re.compile(r"[\w./\\:+-]+")
# The options of each search program: the letters that take no value, the letters whose
# value follows, and the letters after which the operands are not a pattern and files.
SEARCH_SHORT = {
    "grep": ("rRnHhiIlLcoqsvwxEFGPzZaUbTV0123456789", "ABCmdD", ""),
    "rg": ("nNHiSsFlcoqvwxPUuzLpaI0.", "ABCmgtTjMErd", ""),
    "ag": ("rnHiQlLcovwsSuUafz0", "ABCm", "gG"),
    "ack": ("rRnHhiQlLcovwx1", "ABCm", "fg"),
}
SEARCH_SHORT["egrep"] = SEARCH_SHORT["fgrep"] = SEARCH_SHORT["grep"]
SEARCH_LONG_FLAGS = {
    "--recursive", "--line-number", "--ignore-case", "--no-heading", "--heading", "--hidden", "--word-regexp", "--fixed-strings",
    "--extended-regexp", "--perl-regexp", "--count", "--files-with-matches", "--files-without-match", "--invert-match",
    "--only-matching", "--no-ignore", "--null", "--with-filename", "--no-filename", "--smart-case", "--case-sensitive",
    "--multiline", "--pcre2", "--json", "--text", "--quiet", "--silent", "--line-buffered", "--no-messages", "--column",
    "--vimgrep", "--trim", "--follow", "--stats", "--no-line-number", "--line-regexp", "--binary", "--no-config",
}
SEARCH_LONG_VALUES = {
    "--include", "--exclude", "--exclude-dir", "--glob", "--iglob", "--type", "--type-not", "--type-add", "--max-count",
    "--context", "--after-context", "--before-context", "--max-depth", "--threads", "--color", "--colour", "--colors",
    "--sort", "--sortr", "--encoding", "--max-columns", "--max-filesize",
}
WINDOWS_SWITCHED = {"cmd", "findstr", "where"}
SWITCH = re.compile(r"(?<=[\s\"'])/[A-Za-z](?=[\s\"']|$)")
# A call that starts a program from a script fed to an interpreter, and the quotes after it.
EXEC_CALL = re.compile(
    r"\b(?:os\.(?:system|popen\w*|exec\w*|spawn\w*)|subprocess\.\w+|child_process\.\w+|commands\.\w+)\s*\(?"
    r"|\b(?:system|popen\d?|exec\w*|spawn\w*|run|call|check_call|check_output|Popen|getoutput|getstatusoutput|shell_exec|passthru)\s*\("
    r"|\b(?:system|exec)\s+(?=[\"'])"
)
STRING_LITERAL = re.compile(r"\"((?:\\.|[^\"\\\n])*)\"|'((?:\\.|[^'\\\n])*)'")
BACKTICKED = re.compile(r"`([^`\n]+)`|%x[({\[]([^)}\]\n]+)[)}\]]")


class _Unreadable(Exception):
    """The scanner met syntax it does not follow; the command is then audited as written."""


class _Command:
    def __init__(self, depth: int) -> None:
        self.depth = depth
        self.words: list[tuple[int, int]] = []
        self.redirects: list[tuple[int, int]] = []
        self.here_strings: list[tuple[int, int]] = []
        self.descriptors: list[str] = []
        self.end_op = ""


class _Shell:
    """A scanner of one shell command line: its simple commands, their words and its heredocs.

    It follows quotes, escapes, comments, redirections, `$( )`, backticks, `<( )`, `>( )`
    and subshells, and it reads each heredoc body as text that is not shell syntax. The
    depth of a command counts the substitutions and subshells around it.
    """

    def __init__(self, text: str) -> None:
        self.text = text
        self.commands: list[_Command] = []
        self.heredocs: list[dict] = []
        self.pending: list[dict] = []
        self.nested = False  # a substitution, a subshell or a function definition anywhere
        end = self._commands(0, "", 0)
        if end < len(text) or self.pending:
            raise _Unreadable

    def _finish(self, command: _Command, op: str) -> _Command:
        command.end_op = op
        if command.words or command.redirects or command.here_strings or command.descriptors:
            self.commands.append(command)
        return _Command(command.depth)

    def _commands(self, i: int, closer: str, depth: int) -> int:
        text, n = self.text, len(self.text)
        current, redirect_next = _Command(depth), ""
        self.nested = self.nested or depth > 0
        while i < n:
            c = text[i]
            if closer and c == closer:
                self._finish(current, closer)
                return i + 1
            if c in " \t\r":
                i += 1
            elif c == "\\" and text[i + 1:i + 2] in ("\n", "\r"):
                i += 3 if text[i + 1:i + 3] == "\r\n" else 2
            elif c == "\n":
                current, redirect_next, i = self._finish(current, "\n"), "", i + 1
                if self.pending:
                    i = self._bodies(i)
            elif c == "#":
                while i < n and text[i] != "\n":
                    i += 1
            elif c == "&" and text[i + 1:i + 2] == ">":
                i, redirect_next = i + (3 if text[i + 2:i + 3] == ">" else 2), "file"
            elif c in ";&|":
                j = i
                while j < n and text[j] in ";&|":
                    j += 1
                current, redirect_next, i = self._finish(current, text[i:j]), "", j
            elif c == "(":
                current = self._finish(current, "(")
                i = self._commands(i + 1, ")", depth + 1)
            elif c == ")":
                current, i = self._finish(current, ")"), i + 1
            elif c in "<>":
                if text.startswith("<<<", i):
                    i, redirect_next = i + 3, "here-string"
                elif text.startswith("<<", i):
                    i = self._heredoc(i, current, depth)
                elif text[i + 1:i + 2] == "(":
                    i = self._commands(i + 2, ")", depth + 1)
                else:
                    j = i
                    while j < n and text[j] in "<>|":
                        j += 1
                    if text[j:j + 1] == "&":  # `>&2`, `<&-`: a descriptor, not a file
                        j += 1
                        while j < n and (text[j].isdigit() or text[j] == "-"):
                            j += 1
                        current.descriptors.append(text[i:j])
                    else:
                        redirect_next = "file"
                    i = j
            else:
                end = self._word(i, depth)
                if self.pending and "\n" in text[i:end]:
                    raise _Unreadable  # a heredoc whose body starts inside a quoted word
                if redirect_next:
                    (current.here_strings if redirect_next == "here-string" else current.redirects).append((i, end))
                    redirect_next = ""
                elif not (text[i:end].isdigit() and text[end:end + 1] in ("<", ">")):
                    current.words.append((i, end))
                i = end
        if closer:
            raise _Unreadable
        self._finish(current, "")
        return i

    def _word(self, i: int, depth: int) -> int:
        text, n = self.text, len(self.text)
        while i < n:
            c = text[i]
            if c in " \t\r\n;&|()<>":
                break
            if c == "\\":
                i += 2
            elif c == "'":
                i = text.find("'", i + 1) + 1
                if i == 0:
                    raise _Unreadable
            elif text.startswith(("$'", '$"', "$((", "$["), i):
                raise _Unreadable  # ANSI-C quoting, a translated string and arithmetic are not followed
            elif text.startswith("${", i):
                i = self._parameter(i)
            elif c == '"':
                i += 1
                while True:
                    if i >= n:
                        raise _Unreadable
                    if text[i] == '"':
                        i += 1
                        break
                    if text[i] == "\\":
                        i += 2
                    elif text.startswith(("$((", "$["), i):
                        raise _Unreadable
                    elif text.startswith("${", i):
                        i = self._parameter(i)
                    elif text.startswith("$(", i):
                        i = self._commands(i + 2, ")", depth + 1)
                    elif text[i] == "`":
                        i = self._commands(i + 1, "`", depth + 1)
                    else:
                        i += 1
            elif text.startswith("$(", i):
                i = self._commands(i + 2, ")", depth + 1)
            elif c == "`":
                i = self._commands(i + 1, "`", depth + 1)
            else:
                i += 1
        return min(i, n)

    def _parameter(self, i: int) -> int:
        """Past a `${ }` expansion that is one plain unit; one with a blank, a quote, a substitution or a redirection in it is unreadable."""
        end = self.text.find("}", i)
        if end < 0 or re.search(r"[\s<>\"'`$(){]", self.text[i + 2:end]):
            raise _Unreadable
        return end + 1

    def _heredoc(self, i: int, owner: _Command, depth: int) -> int:
        text, n = self.text, len(self.text)
        op, i = i, i + 2
        dash = text[i:i + 1] == "-"
        i += dash
        while i < n and text[i] in " \t":
            i += 1
        start = i
        while i < n and text[i] not in " \t\r\n;&|()<>":
            if text[i] == "\\":
                i += 2
            elif text[i] in "'\"":
                i = text.find(text[i], i + 1) + 1
                if i == 0:
                    raise _Unreadable
            else:
                i += 1
        raw = text[start:i]
        delimiter = re.sub(r"\\(.)", r"\1", raw.replace("'", "").replace('"', "")) if "\\" in raw else raw.replace("'", "").replace('"', "")
        if not delimiter or "$" in raw or "`" in raw:
            raise _Unreadable
        self.pending.append({"owner": owner, "depth": depth, "dash": dash, "delimiter": delimiter, "quoted": raw != delimiter, "op": op})
        return i

    def _bodies(self, i: int) -> int:
        """Read the body of each pending heredoc from the line at i; a body without its terminator is unreadable."""
        text, n = self.text, len(self.text)
        for heredoc in self.pending:
            start = i
            while True:
                if i >= n:
                    raise _Unreadable
                line_end = text.find("\n", i)
                line_end = n if line_end < 0 else line_end
                line = text[i:line_end].rstrip("\r")
                if (line.lstrip("\t") if heredoc["dash"] else line) == heredoc["delimiter"]:
                    break
                i = line_end + 1
            heredoc.update(body=(start, i), after=min(line_end + 1, n))
            self.heredocs.append(heredoc)
            i = heredoc["after"]
        self.pending = []
        return i

    def argv(self, command: _Command) -> tuple[str, list[tuple[int, int]]]:
        """The program a simple command starts, lower-cased without directory and `.exe`, and the words after it.

        The program is the command's first word and nothing else: no assignment, no `sudo`,
        `env` or `time` and no keyword may precede it. The name is empty when the word is
        quoted or assembled, so only a word typed as the program's bare name counts.
        """
        words = list(command.words)
        if not words or not PLAIN_WORD.fullmatch(self.raw(words[0])):
            return "", []
        name = re.sub(r"\.exe$", "", self.raw(words[0]).replace("\\", "/").rsplit("/", 1)[-1].lower())
        return name, words[1:]

    def raw(self, word: tuple[int, int]) -> str:
        return self.text[word[0]:word[1]]


def _blank(text: str, start: int, end: int) -> str:
    """The text with a span replaced by blanks; line breaks stay, so offsets and lines agree."""
    return text[:start] + re.sub(r"[^\n]", " ", text[start:end]) + text[end:]


def _runs(token: str) -> bool:
    return "$(" in token or "`" in token or "<(" in token or ">(" in token


def _unquoted(token: str) -> str:
    return re.sub(r"\\(.)", r"\1", token.replace("'", "").replace('"', ""))


def _interpreter_programs(body: str) -> list[str]:
    """The denied programs that a script fed to an interpreter starts through an exec-style call or backticks."""
    found: list[str] = []
    for call in EXEC_CALL.finditer(body):
        rest = body[call.end():call.end() + 2000]
        if call.group().rstrip().endswith("("):
            depth, end = 1, len(rest)
            for k, ch in enumerate(rest):
                depth += (ch == "(") - (ch == ")")
                if depth == 0:
                    end = k
                    break
            rest = rest[:end]
        else:
            rest = rest.split("\n", 1)[0]
        literals = [a if a else b for a, b in STRING_LITERAL.findall(rest)]
        for candidate in ([literals[0], " ".join(literals)] if literals else []):
            found += denied_commands(candidate)
    for m in BACKTICKED.finditer(body):
        found += denied_commands(m.group(1) or m.group(2))
    return list(dict.fromkeys(found))


def _plain_target(token: str) -> bool:
    """Whether a redirection's word names one ordinary file: no expansion, no glob, and under `/dev` and `/proc` only the null device."""
    name = _unquoted(token).replace("\\", "/")
    return bool(name) and not UNSAFE_TARGET.search(token) and (not name.startswith(("/dev/", "/proc/")) or name == "/dev/null")


def _plain_call(shell: _Shell) -> bool:
    """Whether a call is a flat sequence of read-only programs around its heredocs.

    A heredoc body is set aside only in such a call. It holds no substitution, subshell,
    function, group or compound keyword. Every command names its program bare, without a
    directory, because a path can name a script the call wrote. Every command starts a read-only program, or owns
    a heredoc and is a writer or an interpreter that takes the heredoc as its script: its
    only argument, if any, is `-`. Every redirection goes to an ordinary file, and the only
    descriptor copied is `2>&1`. No command of such a call runs a file or a string, except
    an interpreter running its own heredoc, whose body the audit reads.
    """
    if shell.nested:
        return False
    owners = {id(heredoc["owner"]) for heredoc in shell.heredocs}
    for command in shell.commands:
        words = [shell.raw(w) for w in command.words]
        name, rest = shell.argv(command)
        owns = id(command) in owners and (
            name in HEREDOC_WRITERS or (name in HEREDOC_INTERPRETERS and [shell.raw(w) for w in rest] in ([], ["-"]))
        )
        if (
            command.end_op not in SEQUENCE_OPS
            or not name
            or "/" in words[0]
            or "\\" in words[0]
            or not (name in READ_ONLY or owns)
            or any(w in COMPOUND for w in words)
            or command.here_strings
            or any(d != ">&1" for d in command.descriptors)
            or not all(_plain_target(shell.raw(w)) for w in command.redirects)
        ):
            return False
    return True


def _heredoc_masks(shell: _Shell) -> tuple[list[tuple[int, int]], list[tuple[int, int]], list[str]]:
    """The heredoc bodies to blank for both rules, the bodies to blank for the denied-command rule alone, and the programs those start."""
    text, both, commands_only, programs = shell.text, [], [], []
    if not _plain_call(shell):
        return both, commands_only, programs
    # A script can run a file by a name it assembles, so beside an interpreter no writer body is set aside.
    interpreter = any(shell.argv(command)[0] in HEREDOC_INTERPRETERS for command in shell.commands)
    for heredoc in shell.heredocs:
        owner, (start, end) = heredoc["owner"], heredoc["body"]
        name, rest = shell.argv(owner)
        body = text[start:end]
        if owner.end_op == "|":
            continue  # the body goes on to another program
        if name in HEREDOC_INTERPRETERS:
            commands_only.append((start, end))
            programs += _interpreter_programs(body)
        elif name in HEREDOC_WRITERS and not interpreter:
            if not heredoc["quoted"] and ("$(" in body or "`" in body):
                continue  # the shell runs the substitution while it writes the body
            if name == "tee" and not all(_plain_target(shell.raw(w)) for w in rest if not shell.raw(w).startswith("-")):
                continue
            both.append((start, end))
    return both, commands_only, programs


def _here_string_programs(shell: _Shell) -> list[str]:
    """The denied programs in a here-string fed to anything but a read-only program, read as command text."""
    found: list[str] = []
    for command in shell.commands:
        name, _rest = shell.argv(command)
        if name in READ_ONLY:
            continue
        for word in command.here_strings:
            content = _unquoted(shell.raw(word))
            found += _interpreter_programs(content) if name in HEREDOC_INTERPRETERS else denied_commands(content)
    return found


def _search_spans(shell: _Shell) -> list[tuple[int, int]]:
    """The pattern operands of the search programs, which name no file.

    The walk stops masking at the first word it cannot place: an option it does not know,
    an option that changes what the operands mean, or a word with a substitution in it.
    """
    spans = []
    for command in shell.commands:
        name, rest = shell.argv(command)
        if name == "git" and rest and shell.raw(rest[0]) == "grep":
            name, rest = "grep", rest[1:]
        elif name == "xargs":
            # `xargs grep`, with `-0`, `-r` and `-n <number>` alone before the program.
            while rest and (shell.raw(rest[0]) in ("-0", "-r") or (shell.raw(rest[0]) == "-n" and len(rest) > 1 and shell.raw(rest[1]).isdigit())):
                rest = rest[2:] if shell.raw(rest[0]) == "-n" else rest[1:]
            if not rest or not re.fullmatch(r"[a-z]+", shell.raw(rest[0])):
                continue
            name, rest = shell.raw(rest[0]), rest[1:]
        if name != "findstr" and name not in SEARCH_SHORT:
            continue
        found, tentative, given, take = [], None, False, ""
        for word in rest:
            token = shell.raw(word)
            if _runs(token):
                tentative = None
                break
            if take:
                if take == "pattern":
                    found.append(word)
                take = ""
            elif name == "findstr" and re.fullmatch(r"//?[A-Za-z]", token):
                continue
            elif name == "findstr" and re.match(r"//?[cC]:", token):
                found.append(word)
                given = True
            elif name == "findstr" and token.startswith("/"):
                tentative = None
                break  # `/g:`, `/f:`, `/d:` and any other switch with a value name files
            elif name == "findstr":
                if not given:
                    tentative = word
                break
            elif token == "--":
                if tentative is not None or given:
                    break
                take, given = "pattern", True
            elif token.startswith("--regexp="):
                found.append(word)
                given = True
            elif token == "--regexp":
                take, given = "pattern", True
            elif token == "--file" or token.startswith("--file="):
                take, given = ("file" if token == "--file" else ""), True
            elif token.startswith("--"):
                option = token.split("=", 1)[0]
                if option in SEARCH_LONG_VALUES:
                    take = "" if "=" in token else "value"
                elif option not in SEARCH_LONG_FLAGS:
                    tentative = None
                    break
            elif token.startswith("-") and len(token) > 1:
                flags, values, stops = SEARCH_SHORT[name]
                stop = False
                for k, letter in enumerate(token[1:], 1):
                    last = k == len(token) - 1
                    if letter in "ef" and name not in ("ag", "ack"):
                        # -e takes the pattern and -f a file of patterns, in the next word or attached
                        take, given = (("pattern" if letter == "e" else "file") if last else ""), True
                        break
                    if letter in stops or (letter not in flags and letter not in values):
                        stop = True
                        break
                    if letter in values:
                        take = "value" if last else ""
                        break
                if stop:
                    tentative = None
                    break
            elif tentative is None and not given:
                tentative = word  # the pattern, unless a later -e or -f makes it a file
        spans += found + ([tentative] if tentative is not None and not given else [])
    return spans


def _switch_masks(shell: _Shell, bash: bool) -> tuple[list[tuple[int, int]], list[tuple[int, int]], list[str]]:
    """The `/x` switches to blank, the spans of `cmd` commands, and the bare drives a `cmd` command names.

    Git Bash hands a lone `/c` to a native program as `C:/` and `//c` as `/c`, and leaves an
    argument with a blank in it alone. In a Bash call the switches blanked are therefore the
    ones inside a quoted argument of several words; `//x` is no path to begin with. In a
    PowerShell call two more shapes are switches: the `/c` or `/k` that is the first word
    after `cmd`, and the lone `/x` words of `findstr` and `where` before their first operand.
    """
    switches, cmd_spans, drives = [], [], []
    for command in shell.commands:
        name, rest = shell.argv(command)
        if name not in WINDOWS_SWITCHED or not rest:
            continue
        leading = True  # still among the switches that precede the first operand
        for position, (start, end) in enumerate(rest):
            token = shell.text[start:end]
            quoted = len(token) > 1 and token[0] in "\"'" and token[-1] == token[0] and re.search(r"\s", token)
            lone = re.fullmatch(r"/[A-Za-z]", token)
            if quoted:
                switches += [(start + m.start(), start + m.end()) for m in SWITCH.finditer(token)]
            elif not bash and lone and leading and (name != "cmd" or (position == 0 and token.lower() in ("/c", "/k"))):
                switches.append((start, end))
            leading = leading and bool(lone) and name != "cmd"
        if name == "cmd":
            span = (rest[0][0], rest[-1][1])
            cmd_spans.append(span)
            drives += [m.group() for m in re.finditer(r"(?<![\w/\\])[A-Za-z]:(?=[\s\"'&|;]|$)", shell.text[span[0]:span[1]])]
    return switches, cmd_spans, drives


def shell_masks(command: str, bash: bool = True) -> tuple[str, str, list[tuple[str, str]]]:
    """A shell command as the denied-command rule reads it and as the path rule reads it, with what the masks found.

    Both readings drop the pattern operand of a search program and, in a call that is a
    flat sequence of read-only programs, the body of a heredoc that `cat` or `tee` writes
    to an ordinary file. In such a call the first reading also drops the body of a heredoc
    fed to an interpreter that is not a shell, whose exec-style calls are read for denied
    programs. A here-string fed to a shell or an interpreter is read as command text. The second drops the `/x` switches of `cmd`, `findstr` and `where`
    and reads a backslash in a `cmd` command as a separator. A command the scanner cannot
    read comes back unchanged.
    """
    try:
        shell = _Shell(command)
    except _Unreadable:
        return command, command, []
    for_commands = for_paths = command
    extra: list[tuple[str, str]] = []
    both, commands_only, programs = _heredoc_masks(shell)
    for start, end in both:
        for_commands, for_paths = _blank(for_commands, start, end), _blank(for_paths, start, end)
    for start, end in commands_only:
        for_commands = _blank(for_commands, start, end)
    extra += [("denied-command", program) for program in programs + _here_string_programs(shell)]
    for start, end in _search_spans(shell):
        for_commands, for_paths = _blank(for_commands, start, end), _blank(for_paths, start, end)
    switches, cmd_spans, drives = _switch_masks(shell, bash)
    for start, end in cmd_spans:
        for_paths = for_paths[:start] + re.sub(r"\\(?=[\w.])", "/", for_paths[start:end]) + for_paths[end:]
    for start, end in switches:
        for_paths = _blank(for_paths, start, end)
    extra += [("outside-path", f"{drive} (a drive in a cmd command)") for drive in drives]
    return for_commands, for_paths, extra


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
        def program(word: str) -> str:
            return re.sub(r"\.(exe|cmd|bat)$", "", word.replace("\\", "/").rsplit("/", 1)[-1].lower())

        while words and (
            ASSIGNMENT.match(words[0]) or program(words[0]) in WRAPPERS or words[0].startswith("-") or re.fullmatch(r"//?[A-Za-z]", words[0])
        ):
            words.pop(0)
        if not words:
            continue
        head = program(words[0])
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
            for_commands, for_paths, masked = shell_masks(str(tool_input.get("command", "")), lowered == "bash") if shell else ("", "", [])
            for program in denied_commands(for_commands):
                add("denied-command", program)
            for kind, detail in masked:
                add(kind, detail)
            for key in PATH_KEYS:
                value = tool_input.get(key)
                if value is None or (key == "pattern" and lowered == "grep"):
                    continue  # the Grep tool's pattern is a regular expression; its path and glob are read
                command = shell and key == "command" and isinstance(value, str)
                for text in [for_paths] if command else _strings(value):
                    for path in outside_paths(text, scope, shell_cwd if command else None, shell=command, bash=command and lowered == "bash"):
                        add("outside-path", path)
                if command:
                    changes = directory_changes(for_paths, shell_cwd)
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
