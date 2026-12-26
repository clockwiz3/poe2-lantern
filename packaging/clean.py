import argparse
import ast
import io
import re
import subprocess
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELF = Path(__file__).resolve()
HASH = {".yml", ".yaml", ".toml", ".ps1"}
SCRIPT = {".ts", ".mjs", ".js", ".cjs"}
TEXT = HASH | SCRIPT | {".py", ".spec", ".vue", ".css", ".html", ".md", ".json", ".svg"}
SKIP = {"launcher/package-lock.json"}
MENTIONS = re.compile(r"claude|anthropic|co-authored-by|generated (?:by|with)", re.I)
OFFICIALESE = re.compile(
    r"\b(?:utili[sz]e[sd]?|leverag(?:e|es|ing)|in order to|facilitate[sd]?|seamless(?:ly)?|aforementioned|"
    r"явля(?:ется|ются)|осуществ\w+|данн(?:ый|ая|ое|ого|ой|ом)|в целях|посредством|"
    r"в рамках|производится|обеспечива\w+|надлежащ\w+|вышеуказанн\w+)\b", re.I)


def python_spans(text):
    starts = [0]
    for line in text.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    spans = []
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type == tokenize.COMMENT:
            begin = starts[token.start[0] - 1] + token.start[1]
            spans.append((begin, begin + len(token.string), ""))
    lines = text.splitlines(keepends=True)

    def offset(line, column):
        return starts[line - 1] + len(lines[line - 1].encode()[:column].decode())

    for node in ast.walk(ast.parse(text)):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if ast.get_docstring(node, clean=False) is None:
            continue
        doc = node.body[0]
        only = len(node.body) == 1 and not isinstance(node, ast.Module)
        spans.append((offset(doc.lineno, doc.col_offset), offset(doc.end_lineno, doc.end_col_offset),
                      "pass" if only else ""))
    return spans


def hash_spans(text):
    spans, position = [], 0
    for line in text.splitlines(keepends=True):
        quote = None
        for i, char in enumerate(line):
            if quote:
                quote = None if char == quote else quote
            elif char in "\"'" and (i == 0 or not line[i - 1].isalnum()):
                quote = char
            elif char == "#" and (i == 0 or line[i - 1].isspace()):
                spans.append((position + i, position + len(line.rstrip("\r\n")), ""))
                break
        position += len(line)
    return spans


def script_spans(text, start=0, end=None):
    end = len(text) if end is None else end
    spans, i, previous, stack = [], start, "", []
    in_template = False
    while i < end:
        if in_template:
            if text[i] == "\\":
                i += 2
            elif text.startswith("${", i):
                stack.append(0)
                in_template, previous = False, "{"
                i += 2
            else:
                in_template = text[i] != "`"
                previous = "`"
                i += 1
            continue
        char = text[i]
        if text.startswith("//", i):
            stop = text.find("\n", i)
            stop = end if stop < 0 else min(stop, end)
            spans.append((i, stop, ""))
            i = stop
        elif text.startswith("/*", i):
            stop = text.index("*/", i) + 2
            spans.append((i, stop, ""))
            i = stop
        elif char in "\"'":
            i += 1
            while text[i] != char:
                i += 2 if text[i] == "\\" else 1
            i += 1
            previous = char
        elif char == "`":
            in_template = True
            i += 1
        elif char == "/" and (not previous or previous in "(,=:[!&|?{};+"):
            i += 1
            group = False
            while text[i] != "/" or group:
                group = text[i] == "[" or (group and text[i] != "]")
                i += 2 if text[i] == "\\" else 1
            i += 1
            previous = "/"
        else:
            if stack:
                if char == "{":
                    stack[-1] += 1
                elif char == "}" and stack[-1] == 0:
                    stack.pop()
                    in_template = True
                    i += 1
                    continue
                elif char == "}":
                    stack[-1] -= 1
            if not char.isspace():
                previous = char
            i += 1
    return spans


def css_spans(text, start=0, end=None):
    end = len(text) if end is None else end
    return [(m.start(), m.end(), "") for m in re.compile(r"/\*.*?\*/", re.S).finditer(text, start, end)]


def markup_spans(text):
    return [(m.start(), m.end(), "") for m in re.finditer(r"<!--.*?-->", text, re.S)]


def vue_spans(text):
    spans = markup_spans(text)
    for tag, scan in (("script", script_spans), ("style", css_spans)):
        for m in re.finditer(rf"^<{tag}\b[^>]*>\n(.*?)^</{tag}>", text, re.S | re.M):
            spans += scan(text, m.start(1), m.end(1))
    return spans


def comment_spans(path, text):
    if path.suffix in (".py", ".spec"):
        return python_spans(text)
    if path.suffix in HASH:
        return hash_spans(text)
    if path.suffix in SCRIPT:
        return script_spans(text)
    if path.suffix == ".css":
        return css_spans(text)
    if path.suffix == ".vue":
        return vue_spans(text)
    if path.suffix in (".html", ".md", ".svg"):
        return markup_spans(text)
    return []


def strip(path, text):
    for begin, end, replacement in sorted(comment_spans(path, text), reverse=True):
        line_start = text.rfind("\n", 0, begin) + 1
        line_end = text.find("\n", end)
        line_end = len(text) if line_end < 0 else line_end
        before, after = text[line_start:begin], text[end:line_end]
        if replacement:
            text = text[:begin] + replacement + text[end:]
        elif not before.strip() and not after.strip():
            text = text[:line_start] + text[line_end + 1:]
        else:
            text = text[:line_start] + (before.rstrip() if not after.strip() else before) + after.strip() + text[line_end:]
    limit = 2 if path.suffix in (".py", ".spec") else 1
    text = re.sub(r"\n{%d,}" % (limit + 2), "\n" * (limit + 1), text)
    text = re.sub(r"((?:^|\n)[^\n]*[{:(\[])\n\n+(?=[ \t]+\S)", r"\1\n", text)
    text = re.sub(r"\n\n\n+(?=[ \t]+\S)", "\n\n", text)
    return text.lstrip("\n")


def tracked():
    names = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    for name in names.splitlines():
        path = ROOT / name
        if path.suffix in TEXT and name not in SKIP and path.exists():
            yield path


def problems(path, text):
    for begin, _, _ in sorted(comment_spans(path, text)):
        yield text.count("\n", 0, begin) + 1, "comment"
    if path == SELF:
        return
    for number, line in enumerate(text.splitlines(), 1):
        if MENTIONS.search(line):
            yield number, "mention of the tools it was written with"
        if OFFICIALESE.search(line):
            yield number, f"officialese: {OFFICIALESE.search(line)[0]}"


def main():
    parser = argparse.ArgumentParser(description="Find comments, officialese and authoring notes before a release.")
    parser.add_argument("--fix", action="store_true", help="remove the comments instead of reporting them")
    args = parser.parse_args()
    count = 0
    for path in tracked():
        text = path.read_text(encoding="utf-8")
        if args.fix and comment_spans(path, text):
            text = strip(path, text)
            path.write_text(text, encoding="utf-8", newline="\n")
        for line, what in problems(path, text):
            print(f"{path.relative_to(ROOT).as_posix()}:{line}: {what}")
            count += 1
    print(f"{count} problems" if count else "clean")
    return 1 if count else 0


if __name__ == "__main__":
    sys.exit(main())
