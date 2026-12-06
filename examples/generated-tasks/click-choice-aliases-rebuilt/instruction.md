# Add Alias Support to click.Choice

## Objective

Extend Click's Choice parameter type to support alternative input values (aliases) that resolve to existing canonical choices.

## Required API

Add an optional aliases mapping to the click.Choice constructor.

Example:

    click.Choice(
        ["production", "development"],
        aliases={
            "prod": "production",
            "dev": "development",
        },
    )

When a user supplies "prod", Click must return the canonical value "production".

## Functional Requirements

1. Existing canonical choices must continue working unchanged.
2. Aliases must resolve to their corresponding original choice values.
3. Alias matching must respect the case_sensitive setting.
4. Alias matching must respect the active context's token_normalize_func.
5. Alias targets must correspond to existing canonical choices.
6. Aliases must not conflict with canonical choices after normalization.
7. Aliases must not create ambiguous mappings.
8. Invalid alias definitions must produce clear validation errors.
9. Choice informational metadata must represent configured aliases.
10. Help text, invalid-choice messages and shell completion must account for aliases.

## Compatibility Requirements

- The aliases argument must be optional.
- Existing Choice usage without aliases must remain backward compatible.
- Support for non-string canonical choice values must remain intact.
- The caller's aliases mapping must not be mutated.
- Do not introduce unnecessary external dependencies.

## Scope

Implement this feature within Click's existing architecture.

Preserve established Choice conversion, normalization, error-reporting and shell-completion conventions.

Do not modify unrelated functionality or weaken existing validation.

## Completion Criteria

The implementation must expose the optional aliases argument, resolve alternative inputs to canonical values, reject invalid or ambiguous configurations, integrate with existing Choice behaviour and preserve backward compatibility.
