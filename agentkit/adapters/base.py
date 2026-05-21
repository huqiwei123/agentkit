from __future__ import annotations

import json
import shutil
from pathlib import Path

from agentkit.models import FileAction, InstallPlan, Resource


class BaseAdapter:
    agent = ""

    def __init__(self, target: Path | str):
        self.target = Path(target)

    def supported(self, resource: Resource) -> bool:
        return self.agent in resource.supports

    def apply(self, plan: InstallPlan) -> None:
        if plan.missing_variables:
            raise ValueError(f"missing variables: {', '.join(plan.missing_variables)}")
        for action in plan.actions:
            action.destination.parent.mkdir(parents=True, exist_ok=True)
            if action.content is not None:
                action.destination.write_text(action.content, encoding="utf-8")
            elif action.source is not None:
                shutil.copy2(action.source, action.destination)

    def _copy_actions(self, resources: list[Resource], mapping: dict[str, str]) -> list[FileAction]:
        actions: list[FileAction] = []
        for resource in resources:
            if not self.supported(resource):
                continue
            destination_dir = mapping.get(resource.type)
            if destination_dir is None:
                continue
            files = list(item for item in resource.path.rglob("*") if item.is_file())
            for source in files:
                relative = source.relative_to(resource.path)
                if relative.as_posix() == "manifest.yaml":
                    continue
                destination = self.target / destination_dir / resource.id / relative.as_posix()
                actions.append(
                    FileAction(
                        source=source,
                        destination=destination,
                    )
                )
        return actions

    def _hook_config_actions(self, resources: list[Resource]) -> list[FileAction]:
        hooks = []
        for resource in resources:
            if not self.supported(resource) or resource.type != "hook":
                continue
            scripts = [Path(file_name).as_posix() for file_name in resource.files]
            if not scripts:
                scripts = [
                    path.relative_to(resource.path).as_posix()
                    for path in resource.path.rglob("*")
                    if path.is_file() and path.name != "manifest.yaml"
                ]
            hooks.append(
                {
                    "id": resource.id,
                    "name": resource.name,
                    "scripts": [f"hooks/{resource.id}/{item}" for item in scripts],
                }
            )
        if not hooks:
            return []
        content = json.dumps({"hooks": hooks}, ensure_ascii=True, indent=2) + "\n"
        return [
            FileAction(
                source=None,
                destination=self.target / "hooks" / "agentkit-hooks.json",
                content=content,
            )
        ]


def render_template(template: str, variables: list[str], env: dict[str, str]) -> tuple[str, list[str]]:
    missing = [name for name in variables if not env.get(name)]
    rendered = template
    for name in variables:
        if name in env:
            rendered = rendered.replace("${" + name + "}", env[name])
    return rendered, missing
