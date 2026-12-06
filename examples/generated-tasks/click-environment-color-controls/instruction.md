# Add Environment-Based Color Controls to Click

## Objective

Add support for the `NO_COLOR` and `FORCE_COLOR` environment variables
when Click resolves its default color behaviour.

## Functional Requirements

1. A non-empty `NO_COLOR` value must disable color.
2. A non-empty `FORCE_COLOR` value must enable color, including when its
   value is `"0"`.
3. If both variables are non-empty, `NO_COLOR` takes precedence.
4. Empty environment variable values must be ignored.
5. An explicit `color` argument must take precedence over environment
   variables.
6. An explicitly configured `Context.color` must take precedence over
   environment variables.
7. If neither an explicit setting nor a non-empty environment variable
   applies, Click must retain its existing terminal and Jupyter detection.
8. The environment behaviour must work for Click output invoked directly
   and through `CliRunner`.
9. Existing commands without explicit color settings must remain
   backward compatible when neither environment variable is set.

## Compatibility and Scope

- Implement the default resolution within Click's existing color-resolution
  architecture.
- Do not introduce external dependencies.
- Do not add unrelated environment variables or change unrelated ANSI
  parsing behaviour.
- Preserve explicit application-level color configuration.

## Completion Criteria

All feature tests and regression tests must pass. The implementation must
work on the pinned Click baseline and preserve existing output behaviour
when the environment variables are absent or empty.
