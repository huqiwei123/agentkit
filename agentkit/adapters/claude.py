from __future__ import annotations

from agentkit.models import InstallPlan, Resource

from .base import BaseAdapter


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
        return InstallPlan(self.agent, self.target, actions, [])
