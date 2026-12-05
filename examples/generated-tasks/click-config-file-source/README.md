# CLICK-004: Configuration-file Parameter Source

Adds native JSON configuration-file support to Click.

## Feature

Click commands and groups can load parameter defaults from a UTF-8 JSON configuration file through `context_settings={"config_file": ...}`.

The implementation introduces `ParameterSource.CONFIG_FILE` and integrates configuration values into Click's normal parameter-resolution flow.

### Supported behavior

- JSON object loading.
- Root command parameter configuration.
- Nested command configuration sections.
- Parameter-source tracking.
- Correct precedence over default_map and parameter defaults.
- Command-line and environment-variable overrides.
- Explicit null and falsy values.
- Multi-value parameters.
- UsageError handling for invalid configuration files.
- Lazy JSON import to preserve lightweight imports.

## Configuration example

Root command configuration:

    {
        "name": "root-value"
    }

Nested command configuration:

    {
        "name": "root-value",
        "child": {
            "name": "child-value"
        }
    }

## Parameter precedence

Command line > Environment > Configuration file > default_map > Parameter default.

## Reproducibility

- Repository: https://github.com/pallets/click
- Base commit: cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
- Reference implementation commit: b18e7dd
- Feature tests: 19
- Regression tests: 9
- Validation: Harbor NOP and Oracle

## Package structure

- instruction.md: Feature requirements.
- solution/reference.patch: Reference implementation.
- tests/test_config_file.py: Feature tests.
- tests/fail_to_pass.json: Feature test manifest.
- tests/pass_to_pass.json: Regression test manifest.
- tests/: Test suite and runner.
- environment/Dockerfile: Pinned Click environment.
- task.toml: Task and validation configuration.
