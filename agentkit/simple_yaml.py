from __future__ import annotations

from pathlib import Path


def load_yaml(path: Path) -> dict:
    """Load the small YAML subset used by this repository.

    Supported shapes are top-level scalar keys, top-level lists, and one-level
    string maps. This intentionally avoids a PyYAML dependency for bootstrap use.
    """
    result: dict[str, object] = {}
    current_key: str | None = None
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if line.startswith("  - "):
            if current_key is None:
                raise ValueError(f"list item without key in {path}")
            value = _parse_scalar(stripped[2:])
            result.setdefault(current_key, [])
            if not isinstance(result[current_key], list):
                raise ValueError(f"mixed scalar/list key {current_key} in {path}")
            result[current_key].append(value)
            continue
        if line.startswith("  "):
            if current_key is None:
                raise ValueError(f"nested value without key in {path}")
            if not isinstance(result.get(current_key), dict):
                result[current_key] = {}
            key, value = _split_key_value(stripped, path)
            result[current_key][key] = _parse_scalar(value)
            continue

        key, value = _split_key_value(stripped, path)
        current_key = key
        if value == "":
            result[key] = []
        else:
            result[key] = _parse_scalar(value)
    return result


def _split_key_value(line: str, path: Path) -> tuple[str, str]:
    if ":" not in line:
        raise ValueError(f"expected key: value in {path}: {line}")
    key, value = line.split(":", 1)
    return key.strip(), value.strip()


def _parse_scalar(value: str) -> str | bool | int | list[str]:
    if value in ("true", "false"):
        return value == "true"
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [_strip_quotes(part.strip()) for part in inner.split(",")]
    if value.isdigit():
        return int(value)
    return _strip_quotes(value)


def _strip_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value
