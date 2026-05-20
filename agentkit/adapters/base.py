from __future__ import annotations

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
            for file_name in resource.files:
                if resource.type == "skill":
                    destination = self.target / destination_dir / resource.id / file_name
                else:
                    destination = self.target / destination_dir / Path(file_name).name
                actions.append(
                    FileAction(
                        source=resource.path / file_name,
                        destination=destination,
                    )
                )
        return actions


def render_template(template: str, variables: list[str], env: dict[str, str]) -> tuple[str, list[str]]:
    missing = [name for name in variables if not env.get(name)]
    rendered = template
    for name in variables:
        if name in env:
            rendered = rendered.replace("${" + name + "}", env[name])
    return rendered, missing
