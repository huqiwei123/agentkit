from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Resource:
    id: str
    name: str
    type: str
    description: str
    supports: list[str]
    path: Path
    files: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    variables: list[str] = field(default_factory=list)
    templates: dict[str, str] = field(default_factory=dict)
    source: str = ""
    version: str = ""


@dataclass(frozen=True)
class FileAction:
    source: Path | None
    destination: Path
    content: str | None = None


@dataclass(frozen=True)
class InstallPlan:
    agent: str
    target: Path
    actions: list[FileAction]
    missing_variables: list[str] = field(default_factory=list)
