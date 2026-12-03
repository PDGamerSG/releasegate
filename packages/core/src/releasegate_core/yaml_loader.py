"""Load YAML files into Pydantic models, with errors that name the file and line.

The loader keeps a line index (dotted path to 1-based line number) so that a policy value
can later be cited as ``policies/alpha.yaml:23 window.site_buffer_days``.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode


class YamlLoadError(ValueError):
    """Raised when a YAML file cannot be parsed or does not match its model."""


type PathKey = tuple[str | int, ...]


class LineIndex:
    """Maps a path inside a YAML document to the line where its value starts."""

    def __init__(self, lines: dict[PathKey, int]) -> None:
        self._lines = lines

    def line_for(self, loc: Sequence[str | int]) -> int | None:
        """Line of the deepest known ancestor of ``loc`` (pydantic error locations
        may point inside values the YAML does not spell out)."""
        path: PathKey = tuple(loc)
        while path:
            if path in self._lines:
                return self._lines[path]
            path = path[:-1]
        return self._lines.get((), None)

    def dotted(self) -> dict[str, int]:
        return {".".join(str(p) for p in path): line for path, line in self._lines.items()}


def _index(node: Node, path: PathKey, out: dict[PathKey, int]) -> None:
    # A key's own line wins over the line where its value starts.
    out.setdefault(path, node.start_mark.line + 1)
    if isinstance(node, MappingNode):
        pairs: list[tuple[Node, Node]] = node.value
        for key_node, value_node in pairs:
            if isinstance(key_node, ScalarNode):
                key: str = key_node.value
                out[(*path, key)] = key_node.start_mark.line + 1
                _index(value_node, (*path, key), out)
    elif isinstance(node, SequenceNode):
        items: list[Node] = node.value
        for position, item in enumerate(items):
            _index(item, (*path, position), out)


def load_yaml(path: Path) -> tuple[Any, LineIndex]:
    """Parse a YAML file and index the line of every mapping key and list item."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise YamlLoadError(f"{path}: cannot read file ({exc.strerror})") from exc
    try:
        root = yaml.compose(text, Loader=yaml.SafeLoader)
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f"{path}:{mark.line + 1}" if mark is not None else str(path)
        raise YamlLoadError(f"{where}: invalid YAML: {exc}") from exc
    lines: dict[PathKey, int] = {}
    if root is not None:
        _index(root, (), lines)
    return data, LineIndex(lines)


def describe_validation_error(path: Path, exc: ValidationError, index: LineIndex) -> str:
    problems: list[str] = []
    for error in exc.errors():
        loc = error["loc"]
        line = index.line_for(loc)
        where = f"{path}:{line}" if line is not None else str(path)
        dotted = ".".join(str(p) for p in loc) or "<root>"
        problems.append(f"{where}: {dotted}: {error['msg']}")
    return "\n".join(problems)


def load_yaml_model[M: BaseModel](path: Path, model: type[M]) -> M:
    model_instance, _ = load_yaml_model_with_lines(path, model)
    return model_instance


def load_yaml_model_with_lines[M: BaseModel](path: Path, model: type[M]) -> tuple[M, LineIndex]:
    data, index = load_yaml(path)
    try:
        return model.model_validate(data), index
    except ValidationError as exc:
        raise YamlLoadError(describe_validation_error(path, exc, index)) from exc
