"""Terminal presentation for DNA Doctor. JSON reports bypass this module."""
import os
import re
import shutil
import sys
import unicodedata


def supports_color(stream):
    if not stream.isatty() or os.getenv("NO_COLOR") or os.getenv("TERM") == "dumb":
        return False
    if os.name != "nt":
        return True
    # Classic Windows consoles need virtual terminal processing enabled.
    import ctypes
    import msvcrt
    handle = ctypes.c_void_p(msvcrt.get_osfhandle(stream.fileno()))
    mode = ctypes.c_ulong()
    kernel = ctypes.windll.kernel32
    if not kernel.GetConsoleMode(handle, ctypes.byref(mode)):
        return False
    return bool(mode.value & 4 or kernel.SetConsoleMode(handle, mode.value | 4))


def clean(text):
    # Source snippets and paths must not inject terminal control sequences.
    return "".join(c if c.isprintable() else "?" for c in text)


def width(text):
    return sum(0 if unicodedata.category(c) in ("Mn", "Me") else
               2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in text)


def count(n, noun):
    return f"{n} {noun}" + ("" if n == 1 else "s")


def render(path, lines, issues, errors, warnings, *, strict, color, unicode, columns, run=False, sources=None):
    def style(text, code):
        return f"\033[{code}m{text}\033[0m" if color else text

    cyan, green, red, yellow, muted = "1;96", "1;92", "1;91", "1;93", "90"
    bar, dash, arrow, corner = ("│", "─", "›", "╰─") if unicode else ("|", "-", ">", "+-")
    rule = style(dash * max(1, min(68, columns-4)), muted)
    file = clean(str(path))
    brand = "🧬 DNA Doctor" if unicode else "DNA Doctor"
    title = style(f" {brand} ", "1;30;106") if color else brand
    result = ["", f"  {title}  {style('SOURCE CHECK', muted)}  {style(bar, muted)}  {count(len(lines), 'line')}",
              "  " + rule]
    if not issues:
        result.append(f"  {style('PASS', green)}  {file}  {style('No issues found', green)}")
    entry_lines=lines
    for issue in issues:
        file=clean(issue.file or str(path))
        lines=(sources or {}).get(issue.file,[]) if issue.file else entry_lines
        accent = red if issue.severity == "error" else yellow
        location = f"{file}:{issue.line}:{issue.column}" if issue.line else file
        message = clean(issue.message)
        if color:
            badge = style(f" {issue.severity.upper()} ", "1;97;41" if issue.severity == "error" else "1;30;103")
            result.extend([f"  {badge}  {style(message, '1')}", "  " + style(location, cyan)])
        else:
            result.append(f"  {location}: {issue.severity}: {message}")
        if 1 <= issue.line <= len(lines):
            line = lines[issue.line-1]
            digits = len(str(issue.line))
            gutter = " " * (digits+5)
            result.append(gutter + style(bar, muted))
            if issue.line > 1 and lines[issue.line-2].strip():
                prev = clean(lines[issue.line-2].expandtabs(4))
                result.append(style(f"    {issue.line-1:>{digits}} {bar} {prev}", muted))
            code = clean(line.expandtabs(4))
            before = clean(line[:issue.column-1].expandtabs(4))
            start = len(before)
            name = re.match(r"[A-Za-z_]\w*", code[start:])
            size = len(name[0]) if name else 1
            focus = code[start:start+size]
            snippet = code[:start] + style(focus, accent) + code[start+size:]
            result.append(style(f"  {arrow} {issue.line} ", accent) + style(bar, muted) + " " + snippet)
            marker = "^" + "~" * (size-1)
            result.append(gutter + style(bar, muted) + " " * (1+width(before)) + style(marker, accent))
        if issue.hint:
            result.append("    " + style(corner + " help", cyan) + "  " + clean(issue.hint))
        result.append("")
    result.append("  " + rule)
    summary = style(count(errors, "error"), red if errors else green)
    summary += "  " + style(count(warnings, "warning"), yellow if warnings else muted)
    status = "Strict mode failed" if strict and warnings and not errors else "Program not run"
    if run:
        result.extend([f"  {summary}", "", "  " + style(arrow + " PROGRAM OUTPUT", cyan), "  " + rule])
    else:
        result.append(f"  {summary}  {style(bar, muted)}  {style(status, muted)}\n")
    return "\n".join(result)


def show_report(path, lines, issues, errors, warnings, strict, *, run=False, sources=None):
    stream = sys.stdout
    encoding = stream.encoding or "utf-8"
    try:
        "🧬│─›╰".encode(encoding)
        unicode = stream.isatty() and os.getenv("TERM") != "dumb"
    except UnicodeEncodeError:
        unicode = False
    report = render(path, lines, issues, errors, warnings, strict=strict,
                    color=supports_color(stream), unicode=unicode,
                    columns=shutil.get_terminal_size().columns, run=run,sources=sources)
    print(report.encode(encoding, "replace").decode(encoding), flush=True)
