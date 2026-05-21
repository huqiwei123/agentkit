import os
import shutil
import subprocess
import sys
import textwrap
import uuid
import unittest
from pathlib import Path
from contextlib import contextmanager
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
TMP_ROOT = ROOT / ".tmp-tests"


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(content).lstrip(), encoding="utf-8")


class AgentKitTests(unittest.TestCase):
    @contextmanager
    def tempdir(self):
        TMP_ROOT.mkdir(exist_ok=True)
        path = TMP_ROOT / uuid.uuid4().hex
        path.mkdir()
        try:
            yield str(path)
        finally:
            shutil.rmtree(path, ignore_errors=True)

    def test_loads_and_validates_resource_manifests(self):
        from agentkit.repository import Repository

        with self.tempdir() as tmp:
            repo = Path(tmp)
            write(
                repo / "resources" / "skills" / "python-reviewer" / "manifest.yaml",
                """
                id: python-reviewer
                name: Python Reviewer
                type: skill
                description: Reviews Python code
                supports:
                  - codex
                  - claude
                tags:
                  - python
                  - review
                files:
                  - SKILL.md
                """,
            )
            write(repo / "resources" / "skills" / "python-reviewer" / "SKILL.md", "# Python Reviewer\n")

            resources = Repository(repo).resources()

            self.assertEqual(["python-reviewer"], [resource.id for resource in resources])
            self.assertEqual("skill", resources[0].type)
            self.assertEqual(["codex", "claude"], resources[0].supports)

    def test_validation_rejects_missing_file_and_duplicate_ids(self):
        from agentkit.repository import Repository

        with self.tempdir() as tmp:
            repo = Path(tmp)
            for resource_type in ("skills", "roles"):
                write(
                    repo / "resources" / resource_type / "shared-id" / "manifest.yaml",
                    """
                    id: shared-id
                    name: Broken
                    type: skill
                    description: Missing file
                    supports:
                      - codex
                    files:
                      - missing.md
                    """,
                )

            errors = Repository(repo).validate()

            self.assertTrue(any("duplicate resource id: shared-id" in error for error in errors))
            self.assertTrue(any("missing file" in error for error in errors))

    def test_profile_expands_to_resources(self):
        from agentkit.repository import Repository

        with self.tempdir() as tmp:
            repo = Path(tmp)
            write(
                repo / "resources" / "skills" / "python-reviewer" / "manifest.yaml",
                """
                id: python-reviewer
                name: Python Reviewer
                type: skill
                description: Reviews Python code
                supports:
                  - codex
                files:
                  - SKILL.md
                """,
            )
            write(repo / "resources" / "skills" / "python-reviewer" / "SKILL.md", "# Python Reviewer\n")
            write(
                repo / "profiles" / "python.yaml",
                """
                id: python
                name: Python
                resources:
                  - python-reviewer
                """,
            )

            resources = Repository(repo).resolve_resources(profile_ids=["python"])

            self.assertEqual(["python-reviewer"], [resource.id for resource in resources])

    def test_codex_install_plan_uses_templates_and_requires_variables(self):
        from agentkit.adapters.codex import CodexAdapter
        from agentkit.repository import Repository

        with self.tempdir() as tmp:
            repo = Path(tmp)
            target = repo / "target-codex"
            write(
                repo / "resources" / "mcp" / "postgres" / "manifest.yaml",
                """
                id: postgres
                name: Postgres MCP
                type: mcp
                description: Postgres MCP server
                supports:
                  - codex
                variables:
                  - DATABASE_URI
                templates:
                  codex_config: codex.toml.tpl
                """,
            )
            write(
                repo / "resources" / "mcp" / "postgres" / "codex.toml.tpl",
                """
                [mcp_servers.postgres]
                command = "postgres-mcp"
                args = ["--access-mode=unrestricted"]

                [mcp_servers.postgres.env]
                DATABASE_URI = "${DATABASE_URI}"
                """,
            )
            resource = Repository(repo).resources()[0]
            adapter = CodexAdapter(target)

            plan = adapter.plan_install([resource], env={})
            self.assertEqual(["DATABASE_URI"], plan.missing_variables)

            plan = adapter.plan_install([resource], env={"DATABASE_URI": "postgres://local"})
            adapter.apply(plan)

            config = (target / "config.d" / "postgres.toml").read_text(encoding="utf-8")
            self.assertIn('DATABASE_URI = "postgres://local"', config)

    def test_claude_install_plan_copies_agent_and_command_files(self):
        from agentkit.adapters.claude import ClaudeAdapter
        from agentkit.repository import Repository

        with self.tempdir() as tmp:
            repo = Path(tmp)
            target = repo / "target-claude"
            write(
                repo / "resources" / "agents" / "reviewer" / "manifest.yaml",
                """
                id: reviewer
                name: Reviewer
                type: agent
                description: Reviews code
                supports:
                  - claude
                files:
                  - reviewer.md
                """,
            )
            write(repo / "resources" / "agents" / "reviewer" / "reviewer.md", "# Reviewer\n")
            write(
                repo / "resources" / "commands" / "sync" / "manifest.yaml",
                """
                id: sync
                name: Sync
                type: command
                description: Sync command
                supports:
                  - claude
                files:
                  - sync.md
                """,
            )
            write(repo / "resources" / "commands" / "sync" / "sync.md", "/sync\n")

            resources = Repository(repo).resources()
            adapter = ClaudeAdapter(target)
            plan = adapter.plan_install(resources, env={})
            adapter.apply(plan)

            self.assertEqual("# Reviewer\n", (target / "agents" / "reviewer" / "reviewer.md").read_text(encoding="utf-8"))
            self.assertEqual("/sync\n", (target / "commands" / "sync" / "sync.md").read_text(encoding="utf-8"))

    def test_install_hook_copies_scripts_and_writes_hook_config(self):
        from agentkit.adapters.codex import CodexAdapter
        from agentkit.repository import Repository

        with self.tempdir() as tmp:
            repo = Path(tmp)
            target = repo / "target-codex"
            write(
                repo / "resources" / "hooks" / "sample-hook" / "manifest.yaml",
                """
                id: sample-hook
                name: Sample Hook
                type: hook
                description: Example hook
                supports:
                  - codex
                files:
                  - sample-hook.py
                """,
            )
            write(repo / "resources" / "hooks" / "sample-hook" / "sample-hook.py", "print('sample')\n")

            resource = Repository(repo).resources()[0]
            adapter = CodexAdapter(target)
            plan = adapter.plan_install([resource], env={})
            adapter.apply(plan)

            self.assertEqual("print('sample')\n", (target / "hooks" / "sample-hook" / "sample-hook.py").read_text(encoding="utf-8"))
            hook_config = (target / "hooks" / "agentkit-hooks.json").read_text(encoding="utf-8")
            self.assertIn('"id": "sample-hook"', hook_config)
            self.assertIn("hooks/sample-hook/sample-hook.py", hook_config)

    def test_claude_install_plan_copies_skill_as_resource_directory(self):
        from agentkit.adapters.claude import ClaudeAdapter
        from agentkit.repository import Repository

        with self.tempdir() as tmp:
            repo = Path(tmp)
            target = repo / "target-claude"
            write(
                repo / "resources" / "skills" / "firecrawl" / "manifest.yaml",
                """
                id: firecrawl
                name: Firecrawl
                type: skill
                description: Web scraping skill
                supports:
                  - claude
                files:
                  - SKILL.md
                  - rules/install.md
                """,
            )
            write(repo / "resources" / "skills" / "firecrawl" / "SKILL.md", "# Firecrawl\n")
            write(repo / "resources" / "skills" / "firecrawl" / "rules" / "install.md", "# Install\n")

            resource = Repository(repo).resources()[0]
            adapter = ClaudeAdapter(target)
            plan = adapter.plan_install([resource], env={})
            adapter.apply(plan)

            self.assertEqual("# Firecrawl\n", (target / "skills" / "firecrawl" / "SKILL.md").read_text(encoding="utf-8"))
            self.assertEqual("# Install\n", (target / "skills" / "firecrawl" / "rules" / "install.md").read_text(encoding="utf-8"))
            self.assertFalse((target / "skills" / "SKILL.md").exists())

    def test_cli_lists_resources(self):
        with self.tempdir() as tmp:
            repo = Path(tmp)
            write(
                repo / "resources" / "skills" / "a" / "manifest.yaml",
                """
                id: a
                name: A
                type: skill
                description: Short description
                supports:
                  - codex
                files:
                  - SKILL.md
                """,
            )
            write(repo / "resources" / "skills" / "a" / "SKILL.md", "# A\n")
            write(
                repo / "resources" / "agents" / "python-reviewer" / "manifest.yaml",
                """
                id: python-reviewer
                name: Python Reviewer
                type: agent
                description: Reviews Python code
                supports:
                  - codex
                  - claude
                files:
                  - reviewer.md
                """,
            )
            write(repo / "resources" / "agents" / "python-reviewer" / "reviewer.md", "# Python Reviewer\n")
            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT)

            result = subprocess.run(
                [sys.executable, "-m", "agentkit", "list"],
                cwd=repo,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual(
                [
                    "a                skill  codex         Short description",
                    "python-reviewer  agent  codex,claude  Reviews Python code",
                ],
                result.stdout.splitlines(),
            )

    def test_cli_add_creates_resource_manifest_and_file(self):
        with self.tempdir() as tmp:
            repo = Path(tmp)
            source = repo / "source.md"
            source.write_text("# Helper\n", encoding="utf-8")
            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT)

            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "agentkit",
                    "add",
                    "--id",
                    "helper",
                    "--name",
                    "Helper",
                    "--type",
                    "skill",
                    "--description",
                    "Reusable helper",
                    "--supports",
                    "codex,claude",
                    "--file",
                    str(source),
                ],
                cwd=repo,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            manifest = repo / "resources" / "skills" / "helper" / "manifest.yaml"
            self.assertTrue(manifest.exists())
            self.assertIn("id: helper", manifest.read_text(encoding="utf-8"))
            self.assertEqual("# Helper\n", (manifest.parent / "source.md").read_text(encoding="utf-8"))

    def test_cli_add_interactive_imports_single_skill_directory(self):
        with self.tempdir() as tmp:
            repo = Path(tmp)
            source = repo / "external-skill"
            write(
                source / "SKILL.md",
                """
                ---
                name: External Skill
                description: Imported from another directory.
                ---

                # External Skill
                """,
            )
            write(source / "references" / "guide.md", "# Guide\n")
            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT)

            result = subprocess.run(
                [sys.executable, "-m", "agentkit", "add"],
                cwd=repo,
                env=env,
                input="\n".join(
                    [
                        "skill",
                        "External Skill",
                        "Imported skill",
                        "codex,claude",
                        str(source),
                    ]
                )
                + "\n",
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            manifest = repo / "resources" / "skills" / "external-skill" / "manifest.yaml"
            self.assertTrue(manifest.exists())
            self.assertIn("files:", manifest.read_text(encoding="utf-8"))
            self.assertEqual(source.joinpath("SKILL.md").read_text(encoding="utf-8"), (manifest.parent / "SKILL.md").read_text(encoding="utf-8"))
            self.assertEqual("# Guide\n", (manifest.parent / "references" / "guide.md").read_text(encoding="utf-8"))

    def test_cli_add_interactive_imports_skill_series_directory(self):
        with self.tempdir() as tmp:
            repo = Path(tmp)
            source = repo / "firecrawl"
            write(
                source / "firecrawl-scrape" / "SKILL.md",
                """
                ---
                name: firecrawl-scrape
                description: Scrape one page.
                ---

                # Scrape
                """,
            )
            write(
                source / "firecrawl-search" / "SKILL.md",
                """
                ---
                name: firecrawl-search
                description: Search the web.
                ---

                # Search
                """,
            )

            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT)
            result = subprocess.run(
                [sys.executable, "-m", "agentkit", "add"],
                cwd=repo,
                env=env,
                input="\n".join(
                    [
                        "skill",
                        "Firecrawl",
                        "Firecrawl skills",
                        "codex",
                        str(source),
                    ]
                )
                + "\n",
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            scrape_manifest = repo / "resources" / "skills" / "firecrawl-scrape" / "manifest.yaml"
            search_manifest = repo / "resources" / "skills" / "firecrawl-search" / "manifest.yaml"
            self.assertTrue(scrape_manifest.exists())
            self.assertTrue(search_manifest.exists())
            self.assertIn("description: Scrape one page.", scrape_manifest.read_text(encoding="utf-8"))
            self.assertIn("description: Search the web.", search_manifest.read_text(encoding="utf-8"))

    def test_cli_add_interactive_auto_generates_resource_id(self):
        with self.tempdir() as tmp:
            repo = Path(tmp)
            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT)

            result = subprocess.run(
                [sys.executable, "-m", "agentkit", "add"],
                cwd=repo,
                env=env,
                input="\n".join(
                    [
                        "skill",
                        "My Helper Skill",
                        "Auto id test",
                        "codex",
                        "",
                    ]
                )
                + "\n",
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            manifest = repo / "resources" / "skills" / "my-helper-skill" / "manifest.yaml"
            self.assertTrue(manifest.exists())
            self.assertIn("id: my-helper-skill", manifest.read_text(encoding="utf-8"))

    def test_cli_add_interactive_mcp_uses_special_flow(self):
        with self.tempdir() as tmp:
            repo = Path(tmp)
            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT)

            result = subprocess.run(
                [sys.executable, "-m", "agentkit", "add"],
                cwd=repo,
                env=env,
                input="\n".join(
                    [
                        "mcp",
                        "Postgres MCP",
                        "Database connector",
                        "codex",
                        "postgres",
                        "postgres-mcp",
                        "--access-mode=unrestricted",
                        "DATABASE_URI",
                    ]
                )
                + "\n",
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            manifest = repo / "resources" / "mcp" / "postgres-mcp" / "manifest.yaml"
            template = repo / "resources" / "mcp" / "postgres-mcp" / "codex.toml.tpl"
            self.assertTrue(manifest.exists())
            self.assertTrue(template.exists())
            self.assertIn("type: mcp", manifest.read_text(encoding="utf-8"))
            self.assertIn("variables:", manifest.read_text(encoding="utf-8"))
            self.assertIn('command = "postgres-mcp"', template.read_text(encoding="utf-8"))

    def test_cli_add_interactive_hook_uses_special_flow(self):
        with self.tempdir() as tmp:
            repo = Path(tmp)
            script = repo / "my-hook.py"
            script.write_text("print('hook')\n", encoding="utf-8")
            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT)

            result = subprocess.run(
                [sys.executable, "-m", "agentkit", "add"],
                cwd=repo,
                env=env,
                input="\n".join(
                    [
                        "hook",
                        "My Hook",
                        "Hook script",
                        "codex,claude",
                        str(script),
                    ]
                )
                + "\n",
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            manifest = repo / "resources" / "hooks" / "my-hook" / "manifest.yaml"
            copied = repo / "resources" / "hooks" / "my-hook" / "my-hook.py"
            self.assertTrue(manifest.exists())
            self.assertTrue(copied.exists())
            self.assertIn("type: hook", manifest.read_text(encoding="utf-8"))

    def test_cli_install_skill_interactive_uses_global_agent_target(self):
        with self.tempdir() as tmp:
            repo = Path(tmp)
            home = repo / "home"
            write(
                repo / "resources" / "skills" / "python-reviewer" / "manifest.yaml",
                """
                id: python-reviewer
                name: Python Reviewer
                type: skill
                description: Reviews Python code
                supports:
                  - codex
                  - claude
                files:
                  - SKILL.md
                """,
            )
            write(repo / "resources" / "skills" / "python-reviewer" / "SKILL.md", "# Python Reviewer\n")

            env = dict(os.environ)
            env["USERPROFILE"] = str(home)
            env["HOME"] = str(home)
            env["PYTHONPATH"] = str(ROOT)
            result = subprocess.run(
                [sys.executable, "-m", "agentkit", "install", "skill"],
                cwd=repo,
                input="1\n1\n1\ny\n",
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual("# Python Reviewer\n", (home / ".codex" / "skills" / "python-reviewer" / "SKILL.md").read_text(encoding="utf-8"))

    def test_cli_install_skill_interactive_project_level_uses_current_project_agent_dir(self):
        with self.tempdir() as tmp:
            repo = Path(tmp)
            project = repo / "project"
            project.mkdir()
            write(
                project / "resources" / "skills" / "python-reviewer" / "manifest.yaml",
                """
                id: python-reviewer
                name: Python Reviewer
                type: skill
                description: Reviews Python code
                supports:
                  - claude
                files:
                  - SKILL.md
                """,
            )
            write(project / "resources" / "skills" / "python-reviewer" / "SKILL.md", "# Python Reviewer\n")

            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT)
            result = subprocess.run(
                [sys.executable, "-m", "agentkit", "install", "skill"],
                cwd=project,
                input="1\n2\n2\ny\n",
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual("# Python Reviewer\n", (project / ".claude" / "skills" / "python-reviewer" / "SKILL.md").read_text(encoding="utf-8"))

    def test_cli_install_non_interactive_global_level_uses_default_home_target(self):
        with self.tempdir() as tmp:
            repo = Path(tmp)
            home = repo / "home"
            write(
                repo / "resources" / "skills" / "python-reviewer" / "manifest.yaml",
                """
                id: python-reviewer
                name: Python Reviewer
                type: skill
                description: Reviews Python code
                supports:
                  - codex
                files:
                  - SKILL.md
                """,
            )
            write(repo / "resources" / "skills" / "python-reviewer" / "SKILL.md", "# Python Reviewer\n")

            env = dict(os.environ)
            env["USERPROFILE"] = str(home)
            env["HOME"] = str(home)
            env["PYTHONPATH"] = str(ROOT)
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "agentkit",
                    "install",
                    "--agent",
                    "codex",
                    "--level",
                    "global",
                    "--resource",
                    "python-reviewer",
                    "--yes",
                ],
                cwd=repo,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual("# Python Reviewer\n", (home / ".codex" / "skills" / "python-reviewer" / "SKILL.md").read_text(encoding="utf-8"))

    def test_cli_install_non_interactive_project_level_uses_current_project_target(self):
        with self.tempdir() as tmp:
            project = Path(tmp)
            write(
                project / "resources" / "skills" / "python-reviewer" / "manifest.yaml",
                """
                id: python-reviewer
                name: Python Reviewer
                type: skill
                description: Reviews Python code
                supports:
                  - claude
                files:
                  - SKILL.md
                """,
            )
            write(project / "resources" / "skills" / "python-reviewer" / "SKILL.md", "# Python Reviewer\n")

            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT)
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "agentkit",
                    "install",
                    "--agent",
                    "claude",
                    "--level",
                    "project",
                    "--resource",
                    "python-reviewer",
                    "--yes",
                ],
                cwd=project,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual("# Python Reviewer\n", (project / ".claude" / "skills" / "python-reviewer" / "SKILL.md").read_text(encoding="utf-8"))

    def test_menu_key_handling_supports_arrow_navigation_and_space_selection(self):
        from agentkit.cli import _apply_menu_key

        index, selected, done = _apply_menu_key(0, set(), "down", 3, multi=True)
        self.assertEqual(1, index)
        self.assertEqual(set(), selected)
        self.assertFalse(done)

        index, selected, done = _apply_menu_key(index, selected, "space", 3, multi=True)
        self.assertEqual(1, index)
        self.assertEqual({1}, selected)
        self.assertFalse(done)

        index, selected, done = _apply_menu_key(index, selected, "down", 3, multi=True)
        index, selected, done = _apply_menu_key(index, selected, "space", 3, multi=True)
        self.assertEqual(2, index)
        self.assertEqual({1, 2}, selected)
        self.assertFalse(done)

        index, selected, done = _apply_menu_key(index, selected, "enter", 3, multi=True)
        self.assertEqual({1, 2}, selected)
        self.assertTrue(done)

    def test_single_select_menu_enter_chooses_highlighted_item(self):
        from agentkit.cli import _apply_menu_key

        index, selected, done = _apply_menu_key(0, set(), "down", 2, multi=False)
        index, selected, done = _apply_menu_key(index, selected, "enter", 2, multi=False)

        self.assertEqual(1, index)
        self.assertEqual({1}, selected)
        self.assertTrue(done)

    def test_add_type_uses_single_select_menu(self):
        from agentkit.cli import _select_resource_type

        with patch("agentkit.cli._select_menu", return_value=[2]):
            self.assertEqual("mcp", _select_resource_type())

    def test_add_supports_uses_multi_select_menu(self):
        from agentkit.cli import _select_supports

        with patch("agentkit.cli._select_menu", return_value=[0, 1]):
            self.assertEqual(["codex", "claude"], _select_supports(None))

    def test_select_skill_source_path_uses_directory_dialog_result(self):
        from agentkit.cli import _select_skill_source_path

        with patch("agentkit.cli._select_directory_dialog", return_value="C:/skills"):
            self.assertEqual("C:/skills", _select_skill_source_path())

    def test_select_skill_source_path_falls_back_to_input(self):
        from agentkit.cli import _select_skill_source_path

        with patch("agentkit.cli._select_directory_dialog", return_value=""):
            with patch("builtins.input", return_value="C:/manual/path"):
                self.assertEqual("C:/manual/path", _select_skill_source_path())

    def test_default_install_target_project_uses_project_cwd_env(self):
        from agentkit.cli import _default_install_target

        with patch.dict(os.environ, {"AGENTKIT_PROJECT_CWD": "C:/tmp/my-app"}):
            target = _default_install_target("claude", "project", Path("C:/repo"))
            self.assertEqual(Path("C:/tmp/my-app/.claude"), target)

    def test_npm_bin_uses_current_working_directory_repository(self):
        if shutil.which("node") is None:
            self.skipTest("node is not available")

        with self.tempdir() as tmp:
            repo = Path(tmp)
            write(
                repo / "resources" / "skills" / "x" / "manifest.yaml",
                """
                id: x
                name: X
                type: skill
                description: From current directory
                supports:
                  - codex
                files:
                  - SKILL.md
                """,
            )
            write(repo / "resources" / "skills" / "x" / "SKILL.md", "# X\n")
            result = subprocess.run(
                ["node", str(ROOT / "bin" / "agentkit.js"), "list"],
                cwd=repo,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            self.assertIn("x", result.stdout)
            self.assertIn("From current directory", result.stdout)

    def test_npm_bin_falls_back_to_packaged_repository_when_cwd_has_no_resources(self):
        if shutil.which("node") is None:
            self.skipTest("node is not available")

        with self.tempdir() as tmp:
            result = subprocess.run(
                ["node", str(ROOT / "bin" / "agentkit.js"), "list"],
                cwd=tmp,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            self.assertIn("firecrawl", result.stdout)

    def test_cli_doctor_reports_repository_health(self):
        result = subprocess.run(
            [sys.executable, "-m", "agentkit", "doctor"],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("Repository:", result.stdout)
        self.assertIn("Resources:", result.stdout)

    def test_cli_sync_status_runs_in_git_repo(self):
        with self.tempdir() as tmp:
            repo = Path(tmp)
            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT)
            subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True, text=True)
            result = subprocess.run(
                [sys.executable, "-m", "agentkit", "sync", "status"],
                cwd=repo,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)

    def test_cli_sync_push_without_remote_fails_with_hint(self):
        with self.tempdir() as tmp:
            repo = Path(tmp)
            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT)
            subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True, text=True)

            result = subprocess.run(
                [sys.executable, "-m", "agentkit", "sync", "push", "--yes"],
                cwd=repo,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(1, result.returncode, result.stderr)
            self.assertIn("Remote not found", result.stdout)


if __name__ == "__main__":
    unittest.main()
