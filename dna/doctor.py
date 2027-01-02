"""Static diagnostics using the same parser and semantic checks as dna check."""
from dataclasses import asdict, dataclass, replace
from difflib import get_close_matches
import json
import re

from .compiler import CompileError, Function, Module, program_for


def delimiter_issue(lines):
    """Recover the opening location when the parser reports end-of-file."""
    stack = []
    pairs = {"(": ")", "{": "}"}
    for number, line in enumerate(lines, 1):
        quote = None
        escaped = False
        for pos, char in enumerate(line):
            if quote:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == quote:
                    quote = None
            elif char == "#" or line.startswith("//", pos):
                break
            elif char in ('"', "'"):
                quote, start = char, pos
            elif char in pairs:
                stack.append((char, number, pos+1))
            elif char in pairs.values():
                if not stack or pairs[stack[-1][0]] != char:
                    hint = f"Expected '{pairs[stack[-1][0]]}'." if stack else "Remove the extra delimiter."
                    return Issue("error", number, pos+1, f"unexpected '{char}'", hint)
                stack.pop()
        if quote:
            return Issue("error", number, start+1, "unclosed string", f"Close the string with {quote}.")
    if stack:
        char, number, column = stack[-1]
        return Issue("error", number, column, f"unclosed '{char}'", f"Add the matching '{pairs[char]}'.")


@dataclass(frozen=True)
class Issue:
    severity: str
    line: int
    column: int
    message: str
    hint: str = ""
    file: str = ""


def compiler_issue(exc, lines):
    match = re.fullmatch(r"(\d+):(\d+): (.*)", str(exc))
    if match:
        line, column, text = match.groups()
        line, column = int(line), int(column)
    else:
        line, column, text = 1, 1, str(exc)
    if line > len(lines) and lines:
        line = len(lines)
        column = len(lines[-1]) + 1
    hint = ""
    if text.startswith("expected ;"):
        hint = "End the preceding statement with ';'."
        if line > 1 and not lines[line-1][:column-1].strip():
            line -= 1
            column = len(lines[line-1].rstrip()) + 1
    elif "unknown variable" in text:
        hint = "Check the spelling or declare this variable before using it."
    elif "immutable let" in text:
        hint = "Use 'let mut' in the declaration if this value should change."
    elif "expected expression" in text:
        hint = "Supply a value or variable after the operator."
    elif "missing return" in text:
        hint = "Return a value on every path through the function."
    elif "use after move" in text:
        hint = "Use the new owner, or borrow the original instead of moving it."
    elif "borrow" in text:
        hint = "End the active borrow in an inner block before mutating or moving the owner."
    elif "wrong tensor rank" in text or "axis outside" in text:
        hint = "Use one index per dimension. Axis numbering starts at zero."
    elif "expected fn" in text or "program requires" in text:
        hint = "Start with fn main() { ... } or a script assignment or print call."
    elif "EOF in multi-line" in text or "unterminated block" in text:
        hint = "Check for a missing closing parenthesis, brace or quote."
    elif "indentation" in text:
        hint = "Use spaces and align statements in the same block."
    return Issue("error", line, column, text, hint)


class CheckedFunction(Function):
    """Track scalar slots, so shadowed names and assignments stay distinct."""

    def __init__(self, module, function, issues):
        super().__init__(module, *function)
        self.issues = issues
        self.unread = {}
        self.suggestion = ""

    def var(self, t, ty, mut, value):
        super().var(t, ty, mut, value)
        if not t.value.startswith("_") and not any(t is arg for arg, _ in self.args):
            self.unread[self.find(t)[2]] = t

    def lookup(self, t):
        if self.find(t) is None:
            candidates = [name for scope in self.scopes for name in scope]
            close = get_close_matches(t.value, candidates, n=1, cutoff=0.7)
            if close:
                self.suggestion = f"Did you mean '{close[0]}'?"
        return super().lookup(t)

    def expr(self, e):
        kind, t, *args = e
        if kind == "name":
            found = self.find(t)
            if found and isinstance(found[2], str):
                self.unread.pop(found[2], None)
        if kind == "binary" and t.kind in ("/", "%"):
            rhs = args[1]
            if rhs[0] == "lit" and rhs[1].kind == "int" and not rhs[1].value.strip("0"):
                zero = rhs[1]
                self.issues.append(Issue("warning", zero.line, zero.col,
                                         "division or remainder by zero",
                                         "Use a nonzero divisor. This operation traps if reached."))
        return super().expr(e)

    def check(self, lines):
        try:
            self.emit()
        except CompileError as exc:
            issue = compiler_issue(exc, lines)
            if self.suggestion:
                issue = Issue("error", issue.line, issue.column, issue.message, self.suggestion)
            self.issues.append(issue)
            return
        for t in self.unread.values():
            self.issues.append(Issue("warning", t.line, t.col, f"unused variable '{t.value}'",
                                     "Read the value or prefix the name with '_' if intentional."))


def analyze(source, project=None, entry=None):
    from .modules import SourceError
    program=graph=None
    issues=[]
    lines=source.splitlines()
    sources={}
    try:
        program,graph=program_for(source,project,entry)
        if graph:
            sources={str(u.path):u.source.splitlines() for u in graph.units.values()}
        module=Module(program)
        for function in module.funcs:
            file=str(module.origins.get(function[0].value,""))
            local=[]
            CheckedFunction(module,function,local).check(sources.get(file,lines))
            issues.extend(replace(i,file=file) for i in local)
    except SourceError as exc:
        file=str(exc.file)
        issues.append(replace(compiler_issue(exc.detail,[]),file=file))
    except CompileError as exc:
        issues.append(delimiter_issue(lines) or compiler_issue(exc,lines))
    except (RecursionError,ValueError,OSError) as exc:
        issues.append(Issue("error",1,1,str(exc)))
    return sorted(issues,key=lambda i:(i.file,i.line,i.column)),program,graph,sources


def inspect_source(source,project=None):
    return analyze(source,project)[0]


def diagnose(path, *, strict=False, as_json=False, execute=None):
    lines=[]
    graph=program=None
    sources={}
    try:
        source = path.read_text(encoding="utf-8-sig")
        lines = source.splitlines()
        issues,program,graph,sources=analyze(source,path.resolve().parent,path)
    except (OSError, UnicodeError) as exc:
        issues = [Issue("error", 0, 0, str(exc), "Check the file path and UTF-8 encoding.")]
    errors = sum(i.severity == "error" for i in issues)
    warnings = len(issues) - errors
    failed = bool(errors or (strict and warnings))
    nodes=[]
    if graph:
        for name in graph.order:
            unit=graph.units[name]
            nodes.append(dict(name=name,file=str(unit.path),
                              imports={alias:imp.name for alias,imp in unit.program.native.items()},
                              exports=sorted(unit.program.exports),
                              calls={t.value: dict(args=[f"{p.value}: {ty}" for p,ty in args],
                                                  returns=ret,line=t.line,column=t.col)
                                     for t,args,ret,_ in unit.program if t.value in unit.program.exports}))
    if as_json:
        print(json.dumps(dict(file=str(path), lines=len(lines), errors=errors, warnings=warnings,
                              graph=nodes,diagnostics=[asdict(i) for i in issues])))
    else:
        from .terminal import show_report
        run = not failed and execute is not None
        if graph:
            print("Modules: "+", ".join(n["name"] or "<entry>" for n in nodes))
        show_report(path, lines, issues, errors, warnings, strict=strict, run=run,sources=sources)
        if run:
            return execute(Module(program).emit())
    return int(failed)
