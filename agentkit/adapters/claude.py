from __future__ import annotations

from agentkit.models import FileAction
from agentkit.models import InstallPlan, Resource

from .base import BaseAdapter, render_template


class ClaudeAdapter(BaseAdapter):
    agent = "claude"

    def plan_install(self, resources: list[Resource], env: dict[str, str]) -> InstallPlan:
        actions = self._copy_actions(
            resources,
            {
                "skill": "skills",
                "agent": "agents",
                "command": "commands",
                "hook": "hooks",
                "role": "roles",
            },
        )
        actions.extend(self._hook_config_actions(resources))
        missing: list[str] = []
        for resource in resources:
            if not self.supported(resource):
                continue
            template_name = resource.templates.get("claude_config")
            if template_name:
                template = (resource.path / template_name).read_text(encoding="utf-8")
                rendered, template_missing = render_template(template, resource.variables, env)
                missing.extend(template_missing)
                actions.append(
                    FileAction(
                        source=None,
                        destination=self.target / "config.d" / f"{resource.id}.toml",
                        content=rendered,
                    )
                )
        return InstallPlan(self.agent, self.target, actions, sorted(set(missing)))
