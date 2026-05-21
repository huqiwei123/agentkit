from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .adapters import ADAPTERS
from .models import Resource
from .repository import RESOURCE_DIRS
from .repository import Repository


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agent-kit")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list", help="List resources")
    subparsers.add_parser("validate", help="Validate repository manifests")
    subparsers.add_parser("doctor", help="Show repository health")
    sync = subparsers.add_parser("sync", help="Sync repository with remote git")
    sync.add_argument("action", nargs="?", choices=["status", "pull", "push"], default="status")
    sync.add_argument("--remote", help="Remote name (default: origin)")
    sync.add_argument("--branch", help="Branch name (default: current branch)")
    sync.add_argument("--set-remote", help="Set remote URL for the repository")
    sync.add_argument("--message", help="Commit message for push")
    sync.add_argument("--yes", action="store_true", help="Skip confirmation prompts")

    add = subparsers.add_parser("add", help="Add a resource")
    add.add_argument("--id")
    add.add_argument("--name")
    add.add_argument("--type", choices=["skill", "agent", "mcp", "command", "hook", "role"])
    add.add_argument("--description")
    add.add_argument("--supports", help="Comma-separated adapter list")
    add.add_argument("--file", action="append", default=[])
    add.add_argument("--source", help="Skill file or directory to import")

    install = subparsers.add_parser("install", help="Install resources")
    install.add_argument("kind", nargs="?", choices=sorted(set(RESOURCE_DIRS.values())), help="Resource type to install interactively")
    install.add_argument("--agent", choices=sorted(ADAPTERS))
    install.add_argument("--target")
    install.add_argument("--level", choices=["global", "project"], help="Install target level")
    install.add_argument("--resource", action="append", default=[])
    install.add_argument("--profile", action="append", default=[])
    install.add_argument("--yes", action="store_true", help="Apply without prompting")

    args = parser.parse_args(argv)
    repo_root = Path(os.environ.get("AGENTKIT_REPO_ROOT", "."))
    repo = Repository(repo_root)

    if args.command == "list":
        for row in _format_resource_rows(repo.resources()):
            print(row)
        return 0

    if args.command == "validate":
        errors = repo.validate()
        if errors:
            for error in errors:
                print(f"ERROR: {error}")
            return 1
        print("OK")
        return 0

    if args.command == "doctor":
        errors = repo.validate()
        print(f"Repository: {repo_root.resolve()}")
        print(f"Resources: {len(repo.resources())}")
        print(f"Profiles: {len(repo.profiles())}")
        print(f"Adapters: {', '.join(sorted(ADAPTERS))}")
        print(f"Git: {'available' if shutil.which('git') else 'missing'}")
        if errors:
            print(f"Validation: {len(errors)} error(s)")
            for error in errors:
                print(f"ERROR: {error}")
            return 1
        print("Validation: OK")
        return 0

    if args.command == "add":
        return _add_resource(repo, args)

    if args.command == "install":
        return _install_resources(repo, args)
    if args.command == "sync":
        return _sync_repository(repo, args)

    return 1


def _add_resource(repo: Repository, args: argparse.Namespace) -> int:
    prompted = not all([args.type, args.name, args.description, args.supports])
    resource_type = args.type or _select_resource_type()
    name = args.name or input("Name: ").strip()
    description = args.description or input("Description: ").strip()
    supports = _select_supports(args.supports)
    source_raw = args.source
    if resource_type == "skill" and source_raw is None and not args.file and prompted:
        source_raw = _select_skill_source_path()

    directory = _directory_for_type(resource_type)
    if directory is None:
        print(f"Unsupported resource type: {resource_type}")
        return 1
    resource_id = args.id or _auto_resource_id(repo, directory, name)

    if resource_type == "mcp":
        return _add_mcp_resource(repo, resource_id, name, description, supports)
    if resource_type == "hook":
        return _add_hook_resource(repo, resource_id, name, description, supports, args.file)

    if source_raw:
        if resource_type != "skill":
            print("--source is only supported for skill resources")
            return 1
        source = Path(source_raw).expanduser()
        if not source.exists():
            print(f"Missing source: {source}")
            return 1
        imports = _skill_imports(source)
        if not imports:
            print(f"No skill files found in {source}")
            return 1
        if len(imports) > 1:
            return _add_skill_series(repo, imports, supports)
        skill_import = imports[0]
        if source.is_file():
            skill_import["id"] = resource_id
            skill_import["name"] = name
            skill_import["description"] = description
        else:
            skill_import["id"] = resource_id
            skill_import["name"] = name
            skill_import["description"] = description
        return _add_imported_skill(repo, skill_import, supports)

    destination = repo.root / "resources" / directory / resource_id
    if destination.exists():
        print(f"Resource already exists: {resource_id}")
        return 1
    destination.mkdir(parents=True)

    copied_files = []
    for file_arg in args.file:
        source = Path(file_arg)
        if not source.exists() or not source.is_file():
            print(f"Missing file: {source}")
            return 1
        target = destination / source.name
        shutil.copy2(source, target)
        copied_files.append(source.name)

    manifest = _manifest_text(resource_id, name, resource_type, description, supports, copied_files)
    (destination / "manifest.yaml").write_text(manifest, encoding="utf-8")
    print(f"Added {resource_id} at {destination}")
    return 0


def _add_mcp_resource(
    repo: Repository,
    resource_id: str,
    name: str,
    description: str,
    supports: list[str],
) -> int:
    destination = repo.root / "resources" / "mcp" / resource_id
    if destination.exists():
        print(f"Resource already exists: {resource_id}")
        return 1
    destination.mkdir(parents=True)

    server_name = input("MCP server name (e.g. postgres): ").strip()
    command = input("MCP command (e.g. postgres-mcp): ").strip()
    args_raw = input("MCP args (comma-separated, optional): ").strip()
    variables_raw = input("Required env vars (comma-separated, optional): ").strip()

    args_list = [item.strip() for item in args_raw.split(",") if item.strip()]
    variable_list = [item.strip() for item in variables_raw.split(",") if item.strip()]

    template_name = "codex.toml.tpl"
    template_lines = [
        f"[mcp_servers.{server_name}]",
        f'command = "{command}"',
    ]
    if args_list:
        args_text = ", ".join(f'"{item}"' for item in args_list)
        template_lines.append(f"args = [{args_text}]")
    template_lines.append("enabled = true")
    if variable_list:
        template_lines.append("")
        template_lines.append(f"[mcp_servers.{server_name}.env]")
        for variable in variable_list:
            template_lines.append(f'{variable} = "${{{variable}}}"')
    (destination / template_name).write_text("\n".join(template_lines) + "\n", encoding="utf-8")

    manifest = _manifest_text(resource_id, name, "mcp", description, supports, files=[])
    manifest += "templates:\n  codex_config: codex.toml.tpl\n"
    if variable_list:
        manifest += "variables:\n"
        for variable in variable_list:
            manifest += f"  - {variable}\n"
    (destination / "manifest.yaml").write_text(manifest, encoding="utf-8")
    print(f"Added {resource_id} at {destination}")
    return 0


def _add_hook_resource(
    repo: Repository,
    resource_id: str,
    name: str,
    description: str,
    supports: list[str],
    file_args: list[str],
) -> int:
    destination = repo.root / "resources" / "hooks" / resource_id
    if destination.exists():
        print(f"Resource already exists: {resource_id}")
        return 1
    destination.mkdir(parents=True)

    sources = list(file_args)
    if not sources:
        source = input("Hook script file path: ").strip()
        if source:
            sources.append(source)
    if not sources:
        print("Hook requires at least one script file")
        return 1

    copied_files = []
    for file_arg in sources:
        source = Path(file_arg)
        if not source.exists() or not source.is_file():
            print(f"Missing file: {source}")
            return 1
        target = destination / source.name
        shutil.copy2(source, target)
        copied_files.append(source.name)

    manifest = _manifest_text(resource_id, name, "hook", description, supports, copied_files)
    (destination / "manifest.yaml").write_text(manifest, encoding="utf-8")
    print(f"Added {resource_id} at {destination}")
    return 0


def _add_skill_series(repo: Repository, imports: list[dict], supports: list[str]) -> int:
    for skill_import in imports:
        destination = repo.root / "resources" / "skills" / str(skill_import["id"])
        if destination.exists():
            print(f"Resource already exists: {skill_import['id']}")
            return 1
    for skill_import in imports:
        _write_imported_skill(repo, skill_import, supports)
    print(f"Imported {len(imports)} skill(s)")
    return 0


def _add_imported_skill(repo: Repository, skill_import: dict, supports: list[str]) -> int:
    destination = repo.root / "resources" / "skills" / str(skill_import["id"])
    if destination.exists():
        print(f"Resource already exists: {skill_import['id']}")
        return 1
    _write_imported_skill(repo, skill_import, supports)
    print(f"Added {skill_import['id']} at {destination}")
    return 0


def _write_imported_skill(repo: Repository, skill_import: dict, supports: list[str]) -> None:
    destination = repo.root / "resources" / "skills" / str(skill_import["id"])
    destination.mkdir(parents=True)
    files = []
    for source, relative_name in skill_import["files"]:
        target = destination / relative_name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        files.append(relative_name)
    manifest = _manifest_text(
        str(skill_import["id"]),
        str(skill_import["name"]),
        "skill",
        str(skill_import["description"]),
        supports,
        files,
    )
    (destination / "manifest.yaml").write_text(manifest, encoding="utf-8")


def _skill_imports(source: Path) -> list[dict]:
    if source.is_file():
        metadata = _skill_metadata(source)
        return [
            {
                "id": _default_skill_id(source),
                "name": metadata.get("name", source.stem),
                "description": metadata.get("description", ""),
                "files": [(source, source.name)],
            }
        ]

    if (source / "SKILL.md").exists():
        return [_skill_import_from_directory(source)]

    skill_dirs = [path for path in sorted(source.iterdir()) if path.is_dir() and (path / "SKILL.md").exists()]
    return [_skill_import_from_directory(path) for path in skill_dirs]


def _skill_import_from_directory(source: Path) -> dict:
    skill_file = source / "SKILL.md"
    metadata = _skill_metadata(skill_file)
    files = []
    for path in sorted(item for item in source.rglob("*") if item.is_file()):
        relative_name = path.relative_to(source).as_posix()
        if relative_name == "manifest.yaml":
            continue
        files.append((path, relative_name))
    return {
        "id": metadata.get("name", source.name),
        "name": metadata.get("name", source.name),
        "description": metadata.get("description", ""),
        "files": files,
    }


def _skill_metadata(path: Path) -> dict[str, str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    metadata: dict[str, str] = {}
    for line in lines[1:]:
        stripped = line.strip()
        if stripped == "---":
            break
        if ":" not in stripped:
            continue
        key, value = stripped.split(":", 1)
        metadata[key.strip()] = value.strip().strip("'\"")
    return metadata


def _default_skill_id(source: Path) -> str:
    if source.name == "SKILL.md":
        return source.parent.name
    return source.stem


def _select_resource_type() -> str:
    options = ["skill", "agent", "mcp", "command", "hook", "role"]
    indexes = _select_menu("Select type", options, multi=False)
    if indexes is not None:
        return options[indexes[0]]
    answer = input("Type (skill/agent/mcp/command/hook/role): ").strip()
    return answer


def _select_supports(value: str | None) -> list[str]:
    if value is not None:
        return [item.strip() for item in value.split(",") if item.strip()]
    options = _agent_options()
    indexes = _select_menu("Select supports", options, multi=True)
    if indexes is not None:
        return [options[index] for index in indexes]
    answer = input("Supports (comma-separated, e.g. codex,claude): ").strip()
    return [item.strip() for item in answer.split(",") if item.strip()]


def _select_skill_source_path() -> str:
    selected = _select_directory_dialog()
    if selected:
        return selected
    return input("Skill path to import (file or directory, optional): ").strip()


def _select_directory_dialog() -> str:
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        return ""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception:
        return ""

    try:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        selected = filedialog.askdirectory(title="Select Skill Directory")
        root.destroy()
        return str(selected or "").strip()
    except Exception:
        return ""


def _auto_resource_id(repo: Repository, directory: str, name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not base:
        base = directory[:-1] if directory.endswith("s") else directory
    candidate = base
    suffix = 2
    while (repo.root / "resources" / directory / candidate).exists():
        candidate = f"{base}-{suffix}"
        suffix += 1
    return candidate


def _directory_for_type(resource_type: str) -> str | None:
    for directory, candidate_type in RESOURCE_DIRS.items():
        if candidate_type == resource_type:
            return directory
    return None


def _format_resource_rows(resources: list[Resource]) -> list[str]:
    rows = [
        (resource.id, resource.type, ",".join(resource.supports), resource.description)
        for resource in resources
    ]
    if not rows:
        return []
    widths = [max(len(row[index]) for row in rows) for index in range(3)]
    return [
        f"{resource_id:<{widths[0]}}  {resource_type:<{widths[1]}}  {supports:<{widths[2]}}  {description}"
        for resource_id, resource_type, supports, description in rows
    ]


def _manifest_text(
    resource_id: str,
    name: str,
    resource_type: str,
    description: str,
    supports: list[str],
    files: list[str],
) -> str:
    lines = [
        f"id: {resource_id}",
        f"name: {name}",
        f"type: {resource_type}",
        f"description: {description}",
        "supports:",
    ]
    lines.extend(f"  - {item}" for item in supports)
    if files:
        lines.append("files:")
        lines.extend(f"  - {item}" for item in files)
    return "\n".join(lines) + "\n"


def _select_resources(repo: Repository) -> list[str]:
    resources = repo.resources()
    for index, resource in enumerate(resources, start=1):
        print(f"{index}. {resource.id} [{resource.type}] - {resource.description}")
    answer = input("Select resources by number or id, comma-separated: ").strip()
    selected: list[str] = []
    for item in [part.strip() for part in answer.split(",") if part.strip()]:
        if item.isdigit():
            selected.append(resources[int(item) - 1].id)
        else:
            selected.append(item)
    return selected


def _install_resources(repo: Repository, args: argparse.Namespace) -> int:
    resource_ids = list(args.resource)
    profile_ids = list(args.profile)
    agent = args.agent
    target = Path(args.target).expanduser() if args.target else None
    if target is None and args.level and agent is not None:
        target = _default_install_target(str(agent), args.level, repo.root)

    interactive = bool(args.kind) or not (resource_ids or profile_ids) or agent is None or target is None
    if interactive:
        resources = repo.resources()
        if args.kind:
            resources = [resource for resource in resources if resource.type == args.kind]
        if not resources:
            print(f"No {args.kind or 'resources'} found")
            return 1
        if not resource_ids and not profile_ids:
            selected_resources = _select_resource_options(resources)
            resource_ids = [resource.id for resource in selected_resources]
        if agent is None:
            agent = _select_option("Agent", _agent_options())
        if target is None:
            level = args.level or _select_option("Level", ["global", "project"])
            target = _default_install_target(agent, level, repo.root)
    else:
        agent = str(agent)
        target = Path(target)

    resources_to_install = repo.resolve_resources(resource_ids, profile_ids)
    adapter = ADAPTERS[agent](target)
    env = dict(os.environ)
    plan = adapter.plan_install(resources_to_install, env=env)
    if plan.missing_variables:
        print("Missing variables: " + ", ".join(plan.missing_variables))
        return 2
    for action in plan.actions:
        print(f"WRITE {action.destination}")
    if not args.yes:
        answer = input("Apply install plan? [y/N] ").strip().lower()
        if answer not in ("y", "yes"):
            print("Cancelled")
            return 1
    adapter.apply(plan)
    print(f"Installed {len(plan.actions)} file(s) for {agent}")
    return 0


def _sync_repository(repo: Repository, args: argparse.Namespace) -> int:
    git = shutil.which("git")
    if not git:
        print("git is required for sync")
        return 1

    repo_root = repo.root.resolve()
    if not (repo_root / ".git").exists():
        print(f"Not a git repository: {repo_root}")
        return 1

    remote = args.remote or "origin"
    branch = args.branch or _current_branch(repo_root)

    if args.set_remote:
        existing_url = _git_capture(repo_root, ["remote", "get-url", remote], check=False).strip()
        if existing_url:
            _git_run(repo_root, ["remote", "set-url", remote, args.set_remote])
            print(f"Updated remote {remote}: {args.set_remote}")
        else:
            _git_run(repo_root, ["remote", "add", remote, args.set_remote])
            print(f"Added remote {remote}: {args.set_remote}")

    errors = repo.validate()
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1

    if args.action == "status":
        _git_stream(repo_root, ["status", "--short"])
        return 0

    if args.action == "pull":
        if not _remote_exists(repo_root, remote):
            print(f"Remote not found: {remote}. Use --set-remote <url> first.")
            return 1
        if not branch:
            print("Cannot determine current branch. Use --branch.")
            return 1
        _git_stream(repo_root, ["fetch", remote])
        _git_stream(repo_root, ["pull", "--rebase", remote, branch])
        return 0

    if args.action == "push":
        if not _remote_exists(repo_root, remote):
            print(f"Remote not found: {remote}. Use --set-remote <url> first.")
            return 1
        _git_stream(repo_root, ["status", "--short"])
        if not args.yes:
            answer = input("Commit and push current changes? [y/N] ").strip().lower()
            if answer not in ("y", "yes"):
                print("Cancelled")
                return 1
        _git_run(repo_root, ["add", "."])
        if _has_staged_changes(repo_root):
            message = args.message or "chore(agentkit): update resources"
            _git_run(repo_root, ["commit", "-m", message])
            print(f"Committed with message: {message}")
        else:
            print("No changes to commit")
        if not branch:
            print("Cannot determine current branch. Use --branch.")
            return 1
        _git_stream(repo_root, ["push", remote, branch])
        return 0

    return 1


def _git_run(repo_root: Path, args: list[str]) -> None:
    subprocess.run(["git", *args], cwd=repo_root, check=True)


def _git_stream(repo_root: Path, args: list[str]) -> None:
    subprocess.run(["git", *args], cwd=repo_root, check=True)


def _git_capture(repo_root: Path, args: list[str], check: bool = True) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=repo_root,
        check=check,
        text=True,
        capture_output=True,
    )
    return result.stdout


def _current_branch(repo_root: Path) -> str:
    return _git_capture(repo_root, ["branch", "--show-current"], check=False).strip()


def _has_staged_changes(repo_root: Path) -> bool:
    result = subprocess.run(
        ["git", "diff", "--cached", "--quiet"],
        cwd=repo_root,
        check=False,
    )
    return result.returncode == 1


def _remote_exists(repo_root: Path, remote: str) -> bool:
    result = subprocess.run(
        ["git", "remote", "get-url", remote],
        cwd=repo_root,
        check=False,
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


def _select_resource_options(resources: list[Resource]) -> list[Resource]:
    labels = [f"{resource.id} [{resource.type}] - {resource.description}" for resource in resources]
    indexes = _select_menu("Select resources", labels, multi=True)
    if indexes is not None:
        return [resources[index] for index in indexes]

    for index, resource in enumerate(resources, start=1):
        print(f"{index}. {resource.id} [{resource.type}] - {resource.description}")
    answer = input("Select resources by number or id, comma-separated: ").strip()
    selected: list[Resource] = []
    by_id = {resource.id: resource for resource in resources}
    for item in [part.strip() for part in answer.split(",") if part.strip()]:
        if item.isdigit():
            selected.append(resources[int(item) - 1])
        else:
            selected.append(by_id[item])
    return selected


def _select_option(label: str, options: list[str]) -> str:
    indexes = _select_menu(f"Select {label.lower()}", options, multi=False)
    if indexes is not None:
        return options[indexes[0]]

    for index, option in enumerate(options, start=1):
        print(f"{index}. {option}")
    answer = input(f"Select {label.lower()} by number or name: ").strip()
    if answer.isdigit():
        return options[int(answer) - 1]
    return answer


def _select_menu(title: str, options: list[str], multi: bool) -> list[int] | None:
    if not options or not sys.stdin.isatty() or not sys.stdout.isatty():
        return None

    index = 0
    selected: set[int] = set()
    _render_menu(title, options, index, selected, multi, first=True)
    try:
        while True:
            key = _read_menu_key()
            index, selected, done = _apply_menu_key(index, selected, key, len(options), multi)
            _render_menu(title, options, index, selected, multi)
            if done:
                print()
                return sorted(selected)
    except KeyboardInterrupt:
        print()
        raise


def _apply_menu_key(
    index: int,
    selected: set[int],
    key: str,
    count: int,
    multi: bool,
) -> tuple[int, set[int], bool]:
    selected = set(selected)
    if key == "up":
        return (index - 1) % count, selected, False
    if key == "down":
        return (index + 1) % count, selected, False
    if key == "space":
        if multi:
            if index in selected:
                selected.remove(index)
            else:
                selected.add(index)
        else:
            selected = {index}
        return index, selected, False
    if key == "enter":
        if not multi or not selected:
            selected = {index}
        return index, selected, True
    return index, selected, False


def _render_menu(
    title: str,
    options: list[str],
    index: int,
    selected: set[int],
    multi: bool,
    first: bool = False,
) -> None:
    if not first:
        sys.stdout.write(f"\x1b[{len(options) + 2}F")
    hint = "Use ↑/↓ to move, Space to select, Enter to continue." if multi else "Use ↑/↓ to move, Enter to continue."
    sys.stdout.write(f"\x1b[2K{title}\n")
    sys.stdout.write(f"\x1b[2K{hint}\n")
    for option_index, option in enumerate(options):
        cursor = ">" if option_index == index else " "
        mark = "[x]" if option_index in selected else "[ ]"
        if not multi:
            mark = "(*)" if option_index == index else "( )"
        sys.stdout.write(f"\x1b[2K{cursor} {mark} {option}\n")
    sys.stdout.flush()


def _read_menu_key() -> str:
    if os.name == "nt":
        return _read_windows_menu_key()
    return _read_posix_menu_key()


def _read_windows_menu_key() -> str:
    import msvcrt

    char = msvcrt.getwch()
    if char == "\x03":
        raise KeyboardInterrupt
    if char in ("\x00", "\xe0"):
        char = msvcrt.getwch()
        return {"H": "up", "P": "down"}.get(char, "")
    if char == " ":
        return "space"
    if char in ("\r", "\n"):
        return "enter"
    return ""


def _read_posix_menu_key() -> str:
    import termios
    import tty

    fd = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        char = sys.stdin.read(1)
        if char == "\x03":
            raise KeyboardInterrupt
        if char == "\x1b":
            sequence = sys.stdin.read(2)
            return {"[A": "up", "[B": "down"}.get(sequence, "")
        if char == " ":
            return "space"
        if char in ("\r", "\n"):
            return "enter"
        return ""
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)


def _agent_options() -> list[str]:
    preferred = ["codex", "claude"]
    return [agent for agent in preferred if agent in ADAPTERS] + [
        agent for agent in sorted(ADAPTERS) if agent not in preferred
    ]


def _default_install_target(agent: str, level: str, repo_root: Path) -> Path:
    if level == "project":
        project_root = Path(os.environ.get("AGENTKIT_PROJECT_CWD", str(Path.cwd())))
        return project_root / f".{agent}"
    home = Path(os.environ.get("USERPROFILE") or os.environ.get("HOME") or Path.home())
    if agent == "codex":
        return home / ".codex"
    if agent == "claude":
        return home / ".claude"
    return home / f".{agent}"
