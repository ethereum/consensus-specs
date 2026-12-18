"""Add a collapsed diff below each spec code block with a previous version."""

import ast
import difflib
import functools
import io
import pathlib
import tokenize

from pysetup.constants import IZAR, PQ
from pysetup.md_doc_paths import get_fork_directory, PREVIOUS_FORK_OF, sort_key

FORKS_WITH_DIFFS = (IZAR, PQ)

SKIP_COMMENT = "<!-- eth_consensus_specs: skip -->"
SUMMARY_PREFIX = "<summary>Diff from "


def find_code_blocks(lines: list[str]) -> list[tuple[int, int]]:
    """Return the fence lines of each Python block in the executable spec."""
    blocks = []
    i = 0
    while i < len(lines):
        if lines[i] == "```python":
            end = lines.index("```", i + 1)
            previous = i - 1
            while previous >= 0 and lines[previous] == "":
                previous -= 1
            if previous < 0 or lines[previous] != SKIP_COMMENT:
                blocks.append((i, end))
            i = end
        i += 1
    return blocks


def get_definitions(source: str) -> list[tuple[str, str]]:
    """Return the name and source of each definition in a code block."""
    lines = source.split("\n")
    definitions = []
    for element in ast.parse(source).body:
        if not isinstance(element, (ast.FunctionDef, ast.ClassDef)):
            continue
        name = element.name
        if isinstance(element, ast.FunctionDef) and element.args.args:
            first = element.args.args[0]
            if first.arg == "self" and isinstance(first.annotation, ast.Name):
                name = f"{first.annotation.id}.{name}"
        start = (element.decorator_list or [element])[0].lineno - 1
        end = element.end_lineno
        while end < len(lines) and lines[end].startswith(" "):
            end += 1
        definitions.append((name, "\n".join(lines[start:end])))
    return definitions


@functools.cache
def get_fork_definitions(fork: str) -> dict[str, str]:
    """Return the source of each definition in a fork's specifications."""
    definitions = {}
    directory = pathlib.Path(get_fork_directory(fork))
    paths = sorted(directory.rglob("*.md"), key=lambda p: sort_key(str(p)))
    for path in paths:
        lines = path.read_text().split("\n")
        for start, end in find_code_blocks(lines):
            definitions.update(get_definitions("\n".join(lines[start + 1 : end])))
    return definitions


def find_previous_definition(fork: str, name: str) -> tuple[str, str] | None:
    """Return the fork and source of a name's last definition before a fork."""
    previous_fork = PREVIOUS_FORK_OF[fork]
    while previous_fork is not None:
        definitions = get_fork_definitions(previous_fork)
        if name in definitions:
            return previous_fork, definitions[name]
        previous_fork = PREVIOUS_FORK_OF[previous_fork]
    return None


def strip_comments(source: str) -> str:
    """Remove comments, dropping lines that only held a comment."""
    lines = source.split("\n")
    comment_lines = set()
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT:
            row, column = token.start
            code = lines[row - 1][:column].rstrip()
            if code == "":
                comment_lines.add(row - 1)
            lines[row - 1] = code
    return "\n".join(line for i, line in enumerate(lines) if i not in comment_lines)


def make_diff(old: str, new: str) -> list[str]:
    """Return the lines of a diff with full context and without headers."""
    old_lines = old.split("\n")
    new_lines = new.split("\n")
    context = max(len(old_lines), len(new_lines))
    diff = difflib.unified_diff(old_lines, new_lines, n=context, lineterm="")
    # Skip the file and hunk headers
    return [line.rstrip() for line in list(diff)[3:]]


def get_fork_display_name(fork: str) -> str:
    """Return the name of a fork as written in prose."""
    if fork.startswith("eip"):
        return f"EIP-{fork.removeprefix('eip')}"
    return fork.capitalize()


def make_details(fork: str, source: str) -> list[str]:
    """Return a collapsed diff of a code block against its previous version."""
    definitions = get_definitions(source)
    if len(definitions) != 1:
        return []
    name, _ = definitions[0]
    previous = find_previous_definition(fork, name)
    if previous is None:
        return []

    previous_fork, previous_source = previous
    diff = make_diff(strip_comments(previous_source), strip_comments(source))
    if not diff:
        return []

    return [
        "",
        "<details>",
        f"{SUMMARY_PREFIX}{get_fork_display_name(previous_fork)}</summary>",
        "",
        "```diff",
        *diff,
        "```",
        "",
        "</details>",
    ]


def remove_details(lines: list[str]) -> list[str]:
    """Remove previously generated diffs."""
    result = []
    i = 0
    while i < len(lines):
        if (
            lines[i] == "<details>"
            and i + 1 < len(lines)
            and lines[i + 1].startswith(SUMMARY_PREFIX)
        ):
            if result and result[-1] == "":
                result.pop()
            i = lines.index("</details>", i) + 1
            continue
        result.append(lines[i])
        i += 1
    return result


def add_details(fork: str, lines: list[str]) -> list[str]:
    """Add a diff below each code block with a previous version."""
    result = []
    previous_end = 0
    for start, end in find_code_blocks(lines):
        result.extend(lines[previous_end : end + 1])
        result.extend(make_details(fork, "\n".join(lines[start + 1 : end])))
        previous_end = end + 1
    result.extend(lines[previous_end:])
    return result


def main() -> None:
    """Regenerate the diffs in the specifications of each fork."""
    for fork in FORKS_WITH_DIFFS:
        for path in sorted(pathlib.Path(get_fork_directory(fork)).rglob("*.md")):
            original = path.read_text()
            lines = add_details(fork, remove_details(original.split("\n")))
            updated = "\n".join(lines)
            if updated != original:
                path.write_text(updated)


if __name__ == "__main__":
    main()
