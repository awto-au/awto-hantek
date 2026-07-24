# Python Coding Style Guide — awto-hantek

Canonical Python style guidance is centralized in:

- /mnt/2tb/git/awto-dan/docs/coding/python.md

Shared cross-language and agent workflow guidance:

- /mnt/2tb/git/awto-dan/docs/coding/general.md
- /mnt/2tb/git/awto-dan/docs/agents/agent-coding.md
- /mnt/2tb/git/awto-dan/docs/agents/agent-rules.md

## Local overrides

- Fedora-first package policy: prefer `dnf install` for system packages unless there is a documented regression or package absence.
- `uv pip install` is the fallback for packages not available or unsuitable via Fedora repos.
- Keep hardware-specific acquisition and USB setup rules in this repository's local docs (`README.md`, `TESTS.md`, `udev/`).
