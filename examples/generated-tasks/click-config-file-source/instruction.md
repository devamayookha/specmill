# Add JSON Configuration-file Parameter Support to Click

## Goal

Add native JSON configuration-file support to Click commands and groups. Configuration values must participate in Click's normal parameter-resolution process and report their source correctly.

## API

Support configuration files through Click context settings:

    @click.command(context_settings={"config_file": "settings.json"})
    @click.option("--name")
    def cli(name):
        click.echo(name)

The Context constructor must also accept an optional `config_file` argument of type `str | os.PathLike[str] | None`.

The new argument must be appended to the existing constructor signature to preserve positional compatibility.

## Functional requirements

1. Load configuration files as UTF-8 JSON.
2. Require the JSON document's top-level value to be an object.
3. Use top-level JSON keys as parameter names for the root command.
4. Support nested command configuration sections keyed by command name.
5. Inherit the appropriate configuration section into nested command contexts.
6. Treat a missing nested section as an absence of configuration values.
7. Require a present nested command section to be a JSON object.
8. Add `ParameterSource.CONFIG_FILE` to identify configuration-file values.
9. Preserve explicit JSON null values and distinguish them from missing keys.
10. Preserve falsy values such as empty strings, zero and false.
11. Support JSON arrays for multi-value parameters.
12. Split string values for multi-value parameters using Click's type-specific splitting behavior.
13. Preserve the existing lightweight-import behavior by importing the JSON module lazily.
14. Report file access, decoding and JSON parsing errors as Click UsageError exceptions.

## Parameter precedence

Resolve parameter values using this order:

1. Command-line arguments
2. Environment variables
3. Configuration-file values
4. Context default_map
5. Parameter defaults

The selected source must be correctly reported by `Context.get_parameter_source()`.

## Error handling

- Missing or unreadable files must raise UsageError.
- Malformed JSON must raise UsageError.
- A top-level JSON array or scalar must raise UsageError.
- A nested command section that is not an object must raise UsageError.

## Compatibility

When no configuration file is supplied:

- Existing Click behavior must remain unchanged.
- Existing default_map behavior must remain unchanged.
- Existing parameter-source tracking must remain unchanged.
- Existing lightweight-import behavior must remain unchanged.

## Validation

All 19 feature tests and all 9 regression tests must pass.
