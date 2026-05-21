from __future__ import annotations

from collections import Counter
from pathlib import Path

from .models import Resource
from .simple_yaml import load_yaml


RESOURCE_DIRS = {
    "skills": "skill",
    "agents": "agent",
    "mcp": "mcp",
    "commands": "command",
    "hooks": "hook",
    "roles": "role",
}


class Repository:
    def __init__(self, root: Path | str, resource_roots: list[Path] | None = None):
        self.root = Path(root)
        self.resource_roots = [Path(item) for item in (resource_roots or [])]

    def resources(self) -> list[Resource]:
        resources: list[Resource] = []
        for directory, default_type in RESOURCE_DIRS.items():
            for resource_base in self._resource_bases():
                base = resource_base / directory
                if not base.exists():
                    continue
                for manifest in sorted(base.glob("*/manifest.yaml")):
                    data = load_yaml(manifest)
                    resources.append(_resource_from_manifest(data, manifest.parent, default_type))
        return resources

    def profiles(self) -> dict[str, dict]:
        base = self.root / "profiles"
        if not base.exists():
            return {}
        profiles = {}
        for path in sorted(base.glob("*.yaml")):
            data = load_yaml(path)
            profiles[str(data["id"])] = data
        return profiles

    def resolve_resources(
        self,
        resource_ids: list[str] | None = None,
        profile_ids: list[str] | None = None,
    ) -> list[Resource]:
        selected_ids = list(resource_ids or [])
        profiles = self.profiles()
        for profile_id in profile_ids or []:
            if profile_id not in profiles:
                raise ValueError(f"unknown profile: {profile_id}")
            selected_ids.extend(str(item) for item in profiles[profile_id].get("resources", []))

        resources = {resource.id: resource for resource in self.resources()}
        if not selected_ids:
            return list(resources.values())

        missing = [resource_id for resource_id in selected_ids if resource_id not in resources]
        if missing:
            raise ValueError(f"unknown resources: {', '.join(missing)}")
        ordered_unique = list(dict.fromkeys(selected_ids))
        return [resources[resource_id] for resource_id in ordered_unique]

    def validate(self) -> list[str]:
        errors: list[str] = []
        resources = self.resources()
        counts = Counter(resource.id for resource in resources)
        for resource_id, count in counts.items():
            if count > 1:
                errors.append(f"duplicate resource id: {resource_id}")

        for resource in resources:
            for name in resource.files:
                if not (resource.path / name).exists():
                    errors.append(f"{resource.id}: missing file {name}")
            for name in resource.templates.values():
                if not (resource.path / name).exists():
                    errors.append(f"{resource.id}: missing template {name}")
        return errors

    def _resource_bases(self) -> list[Path]:
        bases = [self.root / "resources"]
        bases.extend(self.resource_roots)
        return bases


def _resource_from_manifest(data: dict, path: Path, default_type: str) -> Resource:
    required = ("id", "name", "description", "supports")
    missing = [key for key in required if key not in data]
    if missing:
        raise ValueError(f"{path / 'manifest.yaml'} missing keys: {', '.join(missing)}")
    return Resource(
        id=str(data["id"]),
        name=str(data["name"]),
        type=str(data.get("type", default_type)),
        description=str(data["description"]),
        supports=[str(item) for item in _as_list(data.get("supports", []))],
        path=path,
        files=[str(item) for item in _as_list(data.get("files", []))],
        tags=[str(item) for item in _as_list(data.get("tags", []))],
        variables=[str(item) for item in _as_list(data.get("variables", []))],
        templates={str(key): str(value) for key, value in dict(data.get("templates", {})).items()},
        source=str(data.get("source", "")),
        version=str(data.get("version", "")),
    )


def _as_list(value: object) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]
