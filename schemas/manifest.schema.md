# Resource Manifest Schema

`manifest.yaml` uses a small YAML subset supported by the bootstrap parser:
top-level scalars, top-level lists, and one-level maps.

Required fields:

- `id`: stable unique resource ID.
- `name`: human-friendly name.
- `type`: one of `skill`, `agent`, `mcp`, `command`, `hook`, `role`.
- `description`: short description for list output.
- `supports`: list of supported adapters, currently `codex` and `claude`.

Optional fields:

- `tags`: list used for filtering and future interactive selection.
- `files`: files copied into the target agent directory.
- `templates`: map of adapter-specific generated config templates.
- `variables`: environment variables required by templates.
- `source`: original URL or local source note.
- `version`: resource version.

Example:

```yaml
id: sample-skill
name: Sample Skill
type: skill
description: Minimal skill example
supports:
  - codex
  - claude
tags:
  - example
files:
  - SKILL.md
```
