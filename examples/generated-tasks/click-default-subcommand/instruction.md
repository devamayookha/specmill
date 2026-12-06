# Add configurable default subcommand support to Click Groups

## Goal

Add a native default_command option to click.Group and the @click.group decorator.

## API

Support:

    @click.group(default_command="run")
    def cli():
        pass

The parameter must be optional and default to None. Preserve the positional order of existing Group constructor parameters.

## Functional requirements

1. Invoke the configured default child when no registered subcommand is selected.
2. Explicitly registered subcommands take precedence.
3. Forward positional arguments to the default command.
4. Preserve unknown options for the default command without weakening normal group option parsing.
5. Give the default child a normal Click context with its parent context.
6. Preserve group callbacks, child callbacks and result callbacks.
7. Support nested groups with independently configured defaults.
8. Default no_args_is_help to False when a default command is configured.
9. Respect explicitly supplied no_args_is_help=True.
10. Display optional subcommand usage in help output.
11. Reject an empty default command name with ValueError.
12. Reject default_command combined with chain=True using ValueError.
13. Report an invalid configured default command clearly.

## Argument routing

Explicit registered subcommands always take precedence.

When no registered subcommand is selected, remaining arguments are passed to the configured default command.

An unregistered first positional token is treated as an argument to the default command rather than an unknown-command error.

## Compatibility

When default_command is not configured, existing Click Group behavior must remain unchanged, including missing-command handling and option parsing.

## Validation

All 12 feature tests and all 9 regression tests must pass.
