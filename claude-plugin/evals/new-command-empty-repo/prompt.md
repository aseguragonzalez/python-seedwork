---
description: First command in a repository that only depends on the package
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit]
---

This is a new Python service built on python-seedwork (installed in `.venv`); it has no code yet. Add its first use
case: registering a customer with a name and an email. Include the command and its handler, the aggregate, the
repository port, an in-memory repository, the composition root that wires the command bus, and a test for the handler.
When you're done, paste the final contents of the command, the handler, the aggregate and the composition root in your
last message.
