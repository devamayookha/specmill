# Add Response-File Expansion to Click Commands

## Objective

Extend Click's command-line argument handling to support optional response-file expansion.

A response file is a text file containing command-line arguments. Instead of supplying all arguments directly in the terminal, users can reference a file using a configurable prefix.

For example:

    @arguments.txt

## Required API

Add an optional `response_file_prefix` parameter to `click.Command`.

Example:

    @click.command(response_file_prefix="@")
    @click.option("--name", required=True)
    def greet(name):
        click.echo(f"Hello {name}")

When invoked with:

    python app.py @arguments.txt

And `arguments.txt` contains:

    --name "Ada Lovelace"

The command must behave as though the arguments were supplied directly:

    python app.py --name "Ada Lovelace"

Response-file support must also work with Click groups and nested subcommands.

## Functional Requirements

1. Response-file expansion must be disabled by default.
2. Only complete argument tokens beginning with the configured prefix must be expanded.
3. Multiple response files must be supported and expanded in argument order.
4. Nested response files must be supported.
5. Top-level relative paths must resolve against the current working directory.
6. Nested relative paths must resolve against the directory of the file that includes them.
7. Absolute response-file paths must be supported.
8. Files must be read using UTF-8, with optional UTF-8 BOM support.
9. Response-file contents must support shell-style quoting, whitespace separation and comments beginning with `#` outside quoted strings.
10. Quoted values containing spaces must remain a single argument.
11. A doubled prefix must escape expansion. For example, `@@literal` must become the literal argument `@literal`.
12. Recursive inclusion must be detected and rejected with a clear error.
13. Repeated inclusion of a file must be allowed when it is not recursively active.
14. Response-file nesting must be limited to a maximum depth of 10.
15. Missing, unreadable, invalidly encoded or malformed response files must produce clear Click usage errors identifying the relevant path where applicable.
16. Empty response-file references must be rejected.
17. An inline option value such as `--config=@settings.args` must not be expanded as a response-file reference.
18. Once `--` is encountered, subsequent arguments must not be expanded, including when the marker occurs inside a nested response file.
19. Shell-completion requests must be handled before response-file expansion.
20. Explicitly supplied arguments and arguments obtained from the process command line must both be supported.
21. A command's own configuration must be respected when it is invoked as a nested subcommand, including chained subcommands.

## Compatibility Requirements

- Existing Click commands without `response_file_prefix` must remain backward compatible.
- The feature must be opt-in.
- Both `Command` and `Group` must support the configuration.
- Existing argument parsing and command invocation behaviour must remain intact.
- Do not introduce unnecessary external dependencies.

## Error Handling

Invalid response-file references must not leak raw filesystem, Unicode or shell-parsing exceptions to the command-line user.

Report errors using Click's established usage-error handling conventions.

## Scope

Implement response-file expansion within Click's existing command and argument-processing architecture.

Do not modify unrelated functionality or introduce changes to the existing behaviour of commands that have not enabled response files.

## Completion Criteria

The implementation must expose the optional API, expand response files according to the requirements, support nested command invocation, preserve shell completion and backward compatibility, and provide clear error handling.

All new feature tests and existing regression tests must pass.
