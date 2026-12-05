# CLICK-003: Default Subcommand

Adds configurable default-subcommand support to Click Groups.

## Feature

A Group can configure a default_command to invoke a registered child command when no explicit subcommand is selected.

Explicit registered subcommands take precedence. Arguments and child options are forwarded to the default command.

Nested groups, callbacks, result callbacks and backward compatibility are covered by tests.

## Reproducibility

- Repository: https://github.com/pallets/click
- Base commit: cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
- Feature tests: 12
- Regression tests: 9
- Validation: Harbor NOP and Oracle

## Package structure

- instruction.md: Feature requirements.
- solution/reference.patch: Reference implementation.
- tests/fail_to_pass.json: Feature test manifest.
- tests/pass_to_pass.json: Regression test manifest.
- tests/: Test suite and runner.
- environment/Dockerfile: Pinned Click environment.
- task.toml: Task and validation configuration.
