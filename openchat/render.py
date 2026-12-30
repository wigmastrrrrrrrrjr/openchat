"""Terminal rendering: theme, logo, splash, banner, markdown, tool lines."""

import html as html_lib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

ACCENT = "38;5;45"
ACCENT_ALT = "38;5;81"
MUTED = "38;5;245"
RULE = "38;5;238"
OK = "38;5;42"
WARN = "38;5;214"
ERR = "38;5;203"
CODE = "38;5;252"

THEMES = {
    "cyan": {
        "accent": "38;5;45",
        "alt": "38;5;81",
        "logo": ["1;38;5;51", "1;38;5;45", "1;38;5;45", "1;38;5;39", "1;38;5;33"],
    },
    "violet": {
        "accent": "38;5;135",
        "alt": "38;5;177",
        "logo": ["1;38;5;201", "1;38;5;165", "1;38;5;135", "1;38;5;99", "1;38;5;63"],
    },
    "amber": {
        "accent": "38;5;214",
        "alt": "38;5;220",
        "logo": ["1;38;5;226", "1;38;5;220", "1;38;5;214", "1;38;5;208", "1;38;5;202"],
    },
    "blue": {
        "accent": "38;5;33",
        "alt": "38;5;39",
        "logo": ["1;38;5;51", "1;38;5;45", "1;38;5;39", "1;38;5;33", "1;38;5;27"],
    },
    "mono": {
        "accent": "38;5;252",
        "alt": "38;5;250",
        "logo": ["1;38;5;255", "1;38;5;253", "1;38;5;251", "1;38;5;249", "1;38;5;247"],
    },
}


THEME_NAMES = list(THEMES.keys())


def set_theme(name):
    """Switch accent + logo colors. Returns the applied theme name."""
    global ACCENT, ACCENT_ALT, LOGO_GRADIENT
    key = (name or "cyan").lower()
    if key not in THEMES:
        key = "cyan"
    theme = THEMES[key]
    ACCENT = theme["accent"]
    ACCENT_ALT = theme["alt"]
    LOGO_GRADIENT = list(theme["logo"])
    return key


def git_summary(cwd):
    """(branch, changed-count) for a git checkout, else None."""
    try:
        branch = subprocess.run(
            ["git", "-C", str(cwd), "branch", "--show-current"],
            capture_output=True, text=True, timeout=1,
        )
        if branch.returncode != 0:
            return None
        name = branch.stdout.strip() or "detached"
        status = subprocess.run(
            ["git", "-C", str(cwd), "status", "--porcelain"],
            capture_output=True, text=True, timeout=1,
        )
        if status.returncode != 0:
            return name, None
        changed = len([l for l in status.stdout.splitlines() if l.strip()])
        return name, changed
    except Exception:
        return None


def color(text, code):
    if not sys.stdout.isatty() or os.environ.get("NO_COLOR"):
        return text
    return f"\x1b[{code}m{text}\x1b[0m"


def accent(text):
    return color(text, ACCENT)


def accent_alt(text):
    return color(text, ACCENT_ALT)


def muted(text):
    return color(text, MUTED)


def ok(text):
    return color(text, OK)


def warn(text):
    return color(text, WARN)


def err(text):
    return color(text, ERR)


def dim(text):
    return color(text, "2")


def bold(text):
    return color(text, "1")


def red(text):
    return color(text, ERR)


def chip(text):
    if not sys.stdout.isatty() or os.environ.get("NO_COLOR"):
        return text
    return f"\x1b[{CODE};48;5;236m {text} \x1b[0m"


def width_of(text):
    """Visible width of a string that may contain ANSI color codes."""
    return len(re.sub(r"\x1b\[[0-9;]*m", "", text))


def styled_word(word="openchat"):
    """Gradient-colored wordmark."""
    if not sys.stdout.isatty() or os.environ.get("NO_COLOR"):
        return word
    count = max(1, len(word) - 1)
    out = []
    for index, letter in enumerate(word):
        slot = min(len(LOGO_GRADIENT) - 1, round(index * (len(LOGO_GRADIENT) - 1) / count))
        out.append(color(letter, LOGO_GRADIENT[slot]))
    return "".join(out)


def short_path(value):
    value = str(value)
    home = os.path.expanduser("~")
    if home and value.startswith(home):
        value = "~" + value[len(home):]
    return value


class Spinner:
    """Tiny braille spinner shown while waiting for the first token."""

    FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"

    def __init__(self, label="thinking"):
        self.label = label
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        if not sys.stdout.isatty():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        index = 0
        started = time.time()
        while not self._stop.is_set():
            elapsed = time.time() - started
            label = self.label
            if elapsed > 8:
                label = "still thinking"
            frame = self.FRAMES[index % len(self.FRAMES)]
            suffix = f" {int(elapsed)}s" if elapsed >= 3 else ""
            prefix = "" if index == 0 else "\r\x1b[2K"
            sys.stdout.write(f"{prefix}  {accent(frame)} {muted(label + '…' + suffix)}")
            sys.stdout.flush()
            index += 1
            self._stop.wait(0.09)

    def stop(self):
        if not self._thread:
            return
        self._stop.set()
        self._thread.join(timeout=1)
        self._thread = None
        sys.stdout.write("\r\x1b[2K")
        sys.stdout.flush()


class ThinkingPrinter:
    """Streams the model's reasoning in dim text, capped so it can't flood."""

    LIMIT = 4000

    def __init__(self, enabled):
        self.enabled = enabled
        self.shown = 0
        self.open = False

    def feed(self, text):
        if not self.enabled or self.shown >= self.LIMIT:
            return
        if not self.open:
            sys.stdout.write(dim("  ┆ ") + accent("thinking") + "\n")
            self.open = True
        chunk = text
        room = self.LIMIT - self.shown
        if len(chunk) > room:
            chunk = chunk[:room] + " …"
        self.shown += len(chunk)
        sys.stdout.write(dim(chunk))
        sys.stdout.flush()

    def close(self):
        if not self.open:
            return
        if self.shown >= self.LIMIT:
            sys.stdout.write(dim("\n  ┆ (reasoning truncated)"))
        sys.stdout.write("\n")
        sys.stdout.flush()
        self.open = False


class MarkdownPrinter:
    """Line-buffered markdown + inline HTML renderer for streamed replies."""

    def __init__(self, enabled=True):
        self.enabled = enabled
        self.buf = ""
        self.fence = None
        self.table = []
        self.started = False

    def feed(self, text):
        self.buf += text
        while "\n" in self.buf:
            line, self.buf = self.buf.split("\n", 1)
            self.emit(line)

    def flush(self):
        if self.buf:
            self.emit(self.buf)
            self.buf = ""
        if self.table:
            self.flush_table()

    def emit(self, line):
        if not self.enabled:
            sys.stdout.write(line + "\n")
            sys.stdout.flush()
            return
        stripped = line.strip()
        if not self.fence and stripped.startswith("|") and stripped.count("|") >= 2:
            self.table.append(line)
            return
        if self.table:
            self.flush_table()
        self._render_line(line)

    def flush_table(self):
        rows, self.table = self.table, []

        def cells(line):
            text = line.strip()
            if text.startswith("|"):
                text = text[1:]
            if text.endswith("|"):
                text = text[:-1]
            return [cell.strip() for cell in text.split("|")]

        def is_sep(line):
            return "-" in line and bool(re.match(r"^\|?[\s:|-]+\|?$", line.strip()))

        if len(rows) >= 2 and is_sep(rows[1]):
            header = cells(rows[0])
            aligns = cells(rows[1])
            data = [cells(row) for row in rows[2:] if not is_sep(row)]
            cols = max([len(header)] + [len(row) for row in data])
            header += [""] * (cols - len(header))
            data = [row + [""] * (cols - len(row)) for row in data]
            widths = []
            for index in range(cols):
                width = max([len(header[index])] + [len(row[index]) for row in data])
                widths.append(min(max(width, 3), 28))

            def render(row, heading=False):
                out = []
                for index, cell in enumerate(row[:cols]):
                    cell = cell[: widths[index]]
                    align = aligns[index] if index < len(aligns) else ""
                    if align.startswith(":") and align.endswith(":"):
                        cell = cell.center(widths[index])
                    elif align.endswith(":"):
                        cell = cell.rjust(widths[index])
                    else:
                        cell = cell.ljust(widths[index])
                    text = inline_md(cell)
                    out.append(bold(text) if heading else text)
                sys.stdout.write("  " + muted("│ ") + muted(" │ ").join(out) + muted(" │") + "\n")

            render(header, heading=True)
            rule = "  " + muted("─" * (sum(widths) + 3 * (cols - 1) + 6))
            sys.stdout.write(rule + "\n")
            for row in data:
                render(row)
            return
        for row in rows:
            self._render_line(row)

    def _render_line(self, line):
        stripped = line.strip()
        if self.fence:
            if stripped == self.fence or stripped.startswith(self.fence):
                self.fence = None
                sys.stdout.write(muted("  ╰─") + "\n")
            else:
                sys.stdout.write(muted("  │ ") + color(line, CODE) + "\n")
            return
        fence = re.match(r"^(```|~~~)\s*([\w+-]*)\s*$", stripped)
        if fence:
            self.fence = fence.group(1)
            lang = fence.group(2)
            sys.stdout.write(muted("  ╭─ ") + accent_alt(lang or "code") + "\n")
            return
        if not stripped:
            sys.stdout.write("\n")
            return
        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", stripped):
            cols = min(shutil.get_terminal_size((80, 24)).columns - 8, 44)
            sys.stdout.write("  " + color("─" * max(cols, 12), RULE) + "\n")
            return
        heading = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if heading:
            text = inline_md(heading.group(2))
            level = len(heading.group(1))
            bar = accent("▌ ") if level == 1 else accent_alt("▌ ")
            sys.stdout.write("  " + bar + bold(text) + "\n")
            return
        if stripped.startswith(">"):
            sys.stdout.write("  " + accent("▏ ") + muted(inline_md(stripped.lstrip("> ").strip())) + "\n")
            return
        task = re.match(r"^(\s*)[-*+]\s+\[([ xX])\]\s+(.*)$", line)
        if task:
            indent, mark, text = task.groups()
            box = ok("[x] ") if mark.lower() == "x" else muted("[ ] ")
            sys.stdout.write("  " + indent + box + inline_md(text) + "\n")
            return
        numbered = re.match(r"^(\s*)(\d+)[.)]\s+(.*)$", line)
        if numbered:
            indent, number, text = numbered.groups()
            sys.stdout.write("  " + indent + accent(f"{number}. ") + inline_md(text) + "\n")
            return
        item = re.match(r"^(\s*)([-*+])\s+(.*)$", line)
        if item:
            indent, _, text = item.groups()
            sys.stdout.write("  " + indent + accent("• ") + inline_md(text) + "\n")
            return
        sys.stdout.write("  " + inline_md(line) + "\n")

def strip_html(text):
    text = re.sub(r"<((?:https?|mailto):[^>\s]+)>", r"\1", text)
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", "", text)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|li|tr|h[1-6]|pre|blockquote)>", "\n", text)
    text = re.sub(r"(?s)</?[a-zA-Z][^>]*>", "", text)
    return html_lib.unescape(text)


def inline_md(text):
    parts = re.split(r"(`[^`\n]+`)", text)
    out = []
    for part in parts:
        if part.startswith("`") and part.endswith("`") and len(part) > 2:
            out.append(chip(part[1:-1]))
            continue
        s = strip_html(part)
        s = re.sub(r"\*\*(.+?)\*\*", lambda m: bold(m.group(1)), s)
        s = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", lambda m: color(m.group(1), "3"), s)
        s = re.sub(
            r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
            lambda m: accent(m.group(1)) + " " + muted(m.group(2)),
            s,
        )
        out.append(s)
    return "".join(out)


def tool_label(name, args):
    label = args.get("path") or args.get("command") or args.get("pattern") or ""
    if name == "bash":
        label = label.splitlines()[0] if label else ""
    if name == "fetch":
        label = str(args.get("url", ""))
    if name == "move":
        label = f"{args.get('path', '')} → {args.get('to', '')}"
    if len(label) > 96:
        label = label[:95] + "…"
    return label


def print_tool_call(name, args):
    label = tool_label(name, args)
    line = "  " + muted("╭─ ") + accent_alt(name)
    if label:
        line += "  " + muted(short_path(label))
    print(line.rstrip())


def print_diff(args):
    old = args.get("old", "")
    new = args.get("new", "")
    for line in old.splitlines()[:10]:
        print("  " + muted("│ ") + err("- " + line))
    for line in new.splitlines()[:10]:
        print("  " + muted("│ ") + ok("+ " + line))
    if len(old.splitlines()) > 10 or len(new.splitlines()) > 10:
        print("  " + muted("│ ") + muted("…"))


def tool_summary(name, result):
    text = result if isinstance(result, str) else str(result)
    first = text.strip().splitlines()
    if name == "bash":
        head = first[0] if first else ""
        extra = len(first) - 1
        tail = f" · {extra} more line{'s' if extra != 1 else ''}" if extra > 0 else ""
        return head[:100] + tail
    if name in ("read", "grep", "glob", "ls", "tree"):
        count = len([line for line in first if line.strip()])
        unit = "lines" if name in ("read", "tree") else "results"
        return f"{count} {unit}"
    if name == "write":
        return first[0][:100] if first else "written"
    return first[0][:100] if first else ""


def print_tool_result(name, args, result, elapsed=None):
    if name == "edit":
        print_diff(args)
        removed = len(args.get("old", "").splitlines())
        added = len(args.get("new", "").splitlines())
        line = "  " + muted("╰─ ") + err(f"-{removed}") + muted("  ") + ok(f"+{added}")
    else:
        summary = tool_summary(name, result) or "done"
        failed = str(result).strip().lower().startswith(("error", "failed"))
        line = "  " + muted("╰─ ") + (err(summary) if failed else muted(summary))
    if elapsed and elapsed >= 0.4:
        line += muted(f"  ·  {elapsed:.1f}s")
    print(line)


def context_estimate(messages):
    total = sum(len(json.dumps(m)) for m in messages if m.get("role") != "system")
    return max(1, int(total / 4))


LOGO_GRADIENT = [
    "1;38;5;123",
    "1;38;5;87",
    "1;38;5;51",
    "1;38;5;45",
    "1;38;5;45",
    "1;38;5;39",
    "1;38;5;38",
    "1;38;5;33",
]


def clear_screen():
    if not sys.stdout.isatty():
        return
    sys.stdout.write("\x1b[2J\x1b[3J\x1b[H")
    sys.stdout.flush()


def splash(cfg, session):
    """Welcome screen with status and a single input. Returns what was typed."""
    if not (sys.stdout.isatty() and sys.stdin.isatty()):
        return ""
    if os.environ.get("OPENCHAT_SKIP_SPLASH"):
        return ""
    from .config import version
    from . import account

    if cfg.get("clear", True):
        clear_screen()
    cols = shutil.get_terminal_size((80, 24)).columns
    width = min(max(cols - 6, 36), 66)
    narrow = cols < 60
    m = "  "
    signed = account.username()
    print()
    print(m + accent("◆") + "  " + styled_word() + "  " + muted(version()))
    print(m + muted("a coding agent for your terminal"))
    print()
    print(m + muted(f"{'model':<9}") + bold(cfg.get("model", "?")))
    print(m + muted(f"{'account':<9}") + (accent("@" + signed) if signed else muted("not signed in · run openchat login")))
    cwd = short_path(session.get("cwd", "?"))
    git = git_summary(session.get("cwd", ""))
    folder = cwd
    if git:
        branch, changed = git
        folder += muted("  ·  ") + accent_alt(branch)
        if not narrow:
            folder += muted(f"  ·  {changed} changed" if changed else "  ·  clean")
    print(m + muted(f"{'folder':<9}") + folder)
    print()
    print(m + muted("─" * width))
    print(m + accent("❯ ") + "ask anything, or describe what to build")
    print(m + muted("/help commands") + muted("  ·  ") + muted("esc esc interrupts") + muted("  ·  ") + muted("/exit quits"))
    try:
        return input("\n" + m + bold(accent("❯ "))).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit(0)


def boxed_banner(cfg, session):
    from .config import version
    from . import account

    cols = shutil.get_terminal_size((80, 24)).columns
    width = min(max(cols - 6, 36), 72)
    narrow = cols < 60
    m = "  "
    signed = account.username()
    status = accent("@" + signed) if signed else muted("signed out")
    head = m + accent("◆") + "  " + styled_word() + "  " + muted(version())
    gap = width + 2 - width_of(head) - width_of(status)
    print()
    if gap >= 2:
        print(head + " " * gap + status)
    else:
        print(head)
        print(m + status)

    cwd = short_path(session.get("cwd", "?"))
    model = bold(cfg.get("model", "?"))
    line = m + muted("model ") + model + muted("  ·  ") + muted(cwd)
    git = git_summary(session.get("cwd", ""))
    if git and not narrow:
        branch, changed = git
        line += muted("  ·  ") + accent_alt(branch)
        line += muted(f"  ·  {changed} changed" if changed else "  ·  clean")
    print(line)

    detail = [f"{len(session.get('messages', []))} messages"]
    if not narrow:
        detail.append(f"session {session.get('id', '?')}")
    todos = session.get("todos") or []
    if todos:
        open_count = len([task for task in todos if not task.get("done")])
        detail.append(f"{open_count}/{len(todos)} todos")
    pins = session.get("pins") or []
    if pins and not narrow:
        detail.append(f"{len(pins)} pinned")
    if not narrow and (Path(session.get("cwd", "")) / "OPENCHAT.md").is_file():
        detail.append("memory")
    if session.get("plan"):
        detail.append("plan mode")
    print(m + muted("  ·  ".join(detail)))
    print(m + muted("─" * width))
    print(m + muted("/help") + muted(" commands  ·  ") + muted("esc esc") + muted(" interrupts  ·  ") + muted("/exit") + muted(" quits"))


def print_footer(provider=None, model=None, elapsed=None, tools=0, ctx=None):
    parts = []
    if provider:
        parts.append(accent(f"{provider}/{model or '?'}"))
    if elapsed is not None:
        parts.append(bold(f"{elapsed}s"))
    if tools:
        parts.append(f"{tools} tool{'s' if tools != 1 else ''}")
    if ctx:
        parts.append(f"≈ {ctx:,} tok")
    if not parts:
        return
    print("  " + ok("✓") + "  " + muted(" · ").join(parts))


def print_help():
    groups = [
        ("chat", [
            ("/new", "start a fresh session"),
            ("/retry", "run the last message again"),
            ("/undo", "revert the last file change"),
            ("/compact", "summarize history to free up context"),
            ("/think", "toggle showing the model's reasoning"),
            ("/plan", "switch to plan-only mode"),
            ("/export [f]", "save a markdown transcript"),
            ("/clear", "clear the screen"),
        ]),
        ("sessions", [
            ("/sessions", "list recent sessions"),
            ("/resume id", "switch to a saved session"),
            ("/search", "search past sessions"),
        ]),
        ("files & context", [
            ("/cwd", "show the working directory"),
            ("/paths", "show cwd, project and scratch folders"),
            ("/pin [file]", "keep files in context"),
            ("/snapshot", "zip the project for safe experiments"),
            ("/restore", "roll files back to the last snapshot"),
            ("/changes", "files changed this session"),
            ("/diff", "show the working tree diff"),
            ("/status", "git status at a glance"),
            ("/context", "what is being sent to the model"),
            ("/init", "create OPENCHAT.md project memory"),
        ]),
        ("account", [
            ("/login", "sign in to your openchat account"),
            ("/signup", "create an account"),
            ("/whoami", "show the signed-in account"),
            ("/logout", "sign out on this device"),
        ]),
        ("setup", [
            ("/model [m]", "show or change the model"),
            ("/config", "view or set config values"),
            ("/env", "environment variables openchat sees"),
            ("/theme [t]", "switch color theme"),
            ("/prompt", "saved prompt snippets"),
            ("/edit", "compose this prompt in $EDITOR"),
            ("/doctor", "check config and connectivity"),
            ("/update", "reinstall the latest release"),
            ("/version", "print the version"),
            ("/stats", "session counters and context size"),
            ("/todo", "session task list (add/done/rm)"),
            ("/exit", "quit"),
        ]),
    ]
    print()
    print("  " + bold(accent("commands")))
    for name, rows in groups:
        print()
        print("  " + muted(name.upper()))
        for command, description in rows:
            print("    " + accent(f"{command:<13}") + muted(description))
    print()
    print("  " + accent("esc esc") + muted("  interrupt the current response"))
    print("  " + accent("approvals") + muted("  shell + outside paths ask first"))
    print()
    print("  " + muted("serve mode  ") + accent_alt("openchat serve --port 8787"))


def render_history(session):
    """Replay every stored message so a resumed session looks continuous."""
    messages = session.get("messages", [])
    if not messages:
        return
    names = {}
    for message in messages:
        if message.get("role") == "system":
            continue
        if message.get("role") == "user":
            print()
            body = str(message.get("content", ""))
            lines = body.splitlines() or [""]
            print("  " + bold(accent("❯ ")) + lines[0])
            for line in lines[1:]:
                print("    " + line)
        elif message.get("role") == "assistant":
            for call in message.get("tool_calls") or []:
                fn = call.get("function") or {}
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except Exception:
                    args = {}
                names[call.get("id")] = (fn.get("name", "?"), args)
            content = message.get("content") or ""
            if content:
                printer = MarkdownPrinter(enabled=sys.stdout.isatty())
                printer.feed(content)
                printer.flush()
        elif message.get("role") == "tool":
            name, args = names.get(message.get("tool_call_id"), ("tool", {}))
            label = tool_label(name, args)
            line = "  " + muted("╭─ ") + accent_alt(name)
            if label:
                line += "  " + muted(short_path(label))
            print(line.rstrip())
            if name == "edit":
                print_diff(args)
                removed = len(args.get("old", "").splitlines())
                added = len(args.get("new", "").splitlines())
                print("  " + muted("╰─ ") + err(f"-{removed}") + muted("  ") + ok(f"+{added}"))
            else:
                summary = tool_summary(name, message.get("content", "")) or "done"
                print("  " + muted("╰─ ") + muted(summary))
