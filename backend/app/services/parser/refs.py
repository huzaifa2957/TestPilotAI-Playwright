"""Local ``$ref`` checking and resolution (FR17.1). External refs are not supported."""

from typing import Any

from app.services.parser.issues import ValidationIssue, json_path

#: A recursive ref is left as ``{"$ref": ...}`` once it is nested deeper than this.
MAX_REF_DEPTH = 3

_MISSING = object()


def _unescape(token: str) -> str:
    return token.replace("~1", "/").replace("~0", "~")


def lookup(root: Any, ref: str) -> Any:
    """Return the node a local ``#/...`` pointer refers to, or ``_MISSING``."""
    if ref == "#":
        return root
    if not ref.startswith("#/"):
        return _MISSING
    node = root
    for raw in ref[2:].split("/"):
        token = _unescape(raw)
        if isinstance(node, dict) and token in node:
            node = node[token]
        elif isinstance(node, list) and token.isdigit() and int(token) < len(node):
            node = node[int(token)]
        else:
            return _MISSING
    return node


def check_refs(doc: Any) -> list[ValidationIssue]:
    """Report every external or unresolvable ``$ref`` with its JSON-path location."""
    issues: list[ValidationIssue] = []

    def walk(node: Any, path: list[str | int]) -> None:
        if isinstance(node, dict):
            ref = node.get("$ref")
            if isinstance(ref, str):
                loc = json_path([*path, "$ref"])
                if not ref.startswith("#"):
                    issues.append(ValidationIssue(f"External $ref not supported: {ref}", loc))
                elif lookup(doc, ref) is _MISSING:
                    issues.append(ValidationIssue(f"Unresolvable $ref: {ref}", loc))
            for key, value in node.items():
                walk(value, [*path, key])
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, [*path, index])

    walk(doc, [])
    return issues


def resolve(node: Any, root: Any, stack: tuple[str, ...] = ()) -> Any:
    """Return a copy of ``node`` with local ``$ref``s inlined.

    ``stack`` holds the refs being expanded on the current branch. A ref that already
    appears more than ``MAX_REF_DEPTH`` times on it (recursion) is kept as ``{"$ref": ...}``.
    Sibling keys next to a ``$ref`` are merged over the resolved target.
    """
    if isinstance(node, list):
        return [resolve(item, root, stack) for item in node]
    if not isinstance(node, dict):
        return node
    ref = node.get("$ref")
    if isinstance(ref, str):
        target = lookup(root, ref)
        if target is _MISSING or stack.count(ref) >= MAX_REF_DEPTH:
            return {"$ref": ref}
        resolved = resolve(target, root, (*stack, ref))
        siblings = {k: resolve(v, root, stack) for k, v in node.items() if k != "$ref"}
        if siblings and isinstance(resolved, dict):
            return {**resolved, **siblings}
        return resolved
    return {key: resolve(value, root, stack) for key, value in node.items()}
