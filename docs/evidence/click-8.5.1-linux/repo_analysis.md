# Repo analysis: click

> candidate_areas are heuristic suggestions of WHERE work could happen, not feature proposals. Choosing different areas only diversifies code-area exploration; behavioural distinctness of tasks must be verified separately at the feature level. related_test_files are heuristic links (name/import/symbol), not measured coverage. declared_symbols are non-underscore definitions (including those in private modules); exported_symbols are the declared symbols that a package __init__ re-exports or the module lists in __all__.

- Analyzer version: 0.3.1
- Git commit: cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
- Fingerprint: `3a514b0f8690bf56640eddba4fc9fb749e779dd954cd5d3172644af414d76e9f`
- Primary language: Python
- Source files: 32 (library: 17) | Test files: 43 | Test support files: 16 | Total LOC: 23940
- Python library totals: 81 classes, 152 top-level functions, 8 conditional (module-level if/try) functions
- Root manifests: pyproject.toml (nested manifests ignored: 10)
- Libraries (root manifests only): pytest
- Test frameworks: pytest
- Suggested test command (Linux/Docker): `python -m pytest -q`
- Suggested test command (Windows): `py -m pytest -q`

## Definitions
- test file = Python file matching pytest python_files ['test_*.py', '*_test.py']; test support file = other .py under a tests/ folder

## README
**Click**

Click is a Python package for creating beautiful command line interfaces in a composable way with as little code as necessary. It's the "Command Line Interface Creation Kit". It's highly configurable but comes with sensible defaults out of the box. It aims to make the process of writing command line tools quick and fun while also preventing any frustration caused by the inability to

## Languages
| Language | Files (incl. tests) | LOC |
|---|---|---|
| Python | 91 | 23940 |

## Entry points
- `examples/complex/complex/cli.py`

## Most depended-on modules
- `src/click/__init__.py` (imported by 15)
- `src/click/_compat.py` (imported by 9)
- `src/click/utils.py` (imported by 9)
- `src/click/core.py` (imported by 8)
- `src/click/exceptions.py` (imported by 7)
- `src/click/globals.py` (imported by 6)
- `src/click/shell_completion.py` (imported by 4)
- `src/click/formatting.py` (imported by 3)
- `src/click/parser.py` (imported by 3)
- `src/click/termui.py` (imported by 3)

## Candidate implementation areas (spread across file areas; not a guarantee of distinct tasks)
| # | File | Area | LOC | Score | Related test files (heuristic, best first) |
|---|---|---|---|---|---|
| 1 | `src/click/formatting.py` | click/formatting | 264 | 8 | tests/test_formatting.py, tests/test_custom_classes.py |
| 2 | `src/click/decorators.py` | click/decorators | 482 | 7 | tests/test_context.py, tests/test_basic.py, tests/test_arguments.py, tests/test_formatting.py |
| 3 | `src/click/exceptions.py` | click/exceptions | 287 | 7 | tests/test_termui.py, tests/test_abort_interrupt.py, tests/test_arguments.py, tests/test_options.py |
| 4 | `src/click/parser.py` | click/parser | 447 | 7 | tests/test_parser.py, tests/test_deprecations.py |
| 5 | `src/click/shell_completion.py` | click/shell_completion | 637 | 7 | tests/test_shell_completion.py, tests/test_deprecations.py, tests/test_parser.py |
| 6 | `src/click/termui.py` | click/termui | 842 | 7 | tests/test_termui.py, tests/test_testing.py, tests/test_utils/test_echo.py, tests/test_utils/test_prompt.py |
| 7 | `src/click/types.py` | click/types | 1146 | 7 | tests/test_info_dict.py, tests/test_options.py, tests/test_termui.py, tests/test_arguments.py |
| 8 | `src/click/core.py` | click/core | 3148 | 6 | tests/test_context.py, tests/test_basic.py, tests/test_info_dict.py, tests/test_commands.py |
| 9 | `src/click/testing.py` | click/testing | 654 | 6 | tests/test_testing.py, tests/test_stream_lifecycle.py, tests/test_options.py, tests/test_context.py |
| 10 | `src/click/utils.py` | click/utils | 534 | 6 | tests/test_utils/test_open_file.py, tests/test_deprecations.py, tests/test_testing.py, tests/test_utils/test_echo.py |
| 11 | `src/click/_textwrap.py` | click/textwrap | 154 | 5 | tests/test_compat.py |
| 12 | `src/click/_compat.py` | click/compat | 472 | 4 | tests/test_compat.py, tests/test_formatting.py, tests/test_imports.py, tests/test_termui.py |

## Why these areas ranked this way
- `src/click/formatting.py`: 2 related test file(s) found by name/import/symbol heuristics (not measured coverage); good size (264 LOC); used by 3 other module(s); 5 definitions to build on
  - exported API: HelpFormatter, wrap_text
  - declared non-underscore symbols: HelpFormatter, measure_table, iter_rows, wrap_text, join_options
- `src/click/decorators.py`: 8 related test file(s) found by name/import/symbol heuristics (not measured coverage); size 482 LOC; used by 2 other module(s); 22 definitions to build on
  - exported API: pass_context, pass_obj, make_pass_decorator, command, group, argument, option, confirmation_option, password_option, version_option, custom_version_option, help_option
  - declared non-underscore symbols: pass_context, pass_obj, make_pass_decorator, pass_meta_key, command, group, argument, option, confirmation_option, password_option, version_option, custom_version_option
- `src/click/exceptions.py`: 8 related test file(s) found by name/import/symbol heuristics (not measured coverage); good size (287 LOC); central module used by 7 (high impact; needs careful regression tests); 14 definitions to build on
  - exported API: ClickException, UsageError, BadParameter, MissingParameter, NoSuchOption, NoSuchCommand, BadOptionUsage, BadArgumentUsage, FileError, Abort
  - declared non-underscore symbols: ClickException, UsageError, BadParameter, MissingParameter, NoSuchOption, NoSuchCommand, BadOptionUsage, BadArgumentUsage, NoArgsIsHelpError, FileError, Abort, Exit
- `src/click/parser.py`: 2 related test file(s) found by name/import/symbol heuristics (not measured coverage); size 447 LOC; used by 3 other module(s); 8 definitions to build on
  - exported API: none (not re-exported by a package __init__ or listed in __all__)
- `src/click/shell_completion.py`: 3 related test file(s) found by name/import/symbol heuristics (not measured coverage); size 637 LOC; used by 4 other module(s); 20 definitions to build on
  - exported API: none (not re-exported by a package __init__ or listed in __all__)
  - declared non-underscore symbols: CompletionItem, ShellComplete, BashComplete, ZshComplete, FishComplete, PowerShellComplete, shell_complete, add_completion_class, get_completion_class, split_arg_string
- `src/click/termui.py`: 7 related test file(s) found by name/import/symbol heuristics (not measured coverage); size 842 LOC; used by 3 other module(s); 27 definitions to build on
  - exported API: prompt, confirm, get_pager_file, echo_via_pager, progressbar, clear, style, unstyle, secho, edit, launch, getchar
  - declared non-underscore symbols: hidden_prompt_func, prompt, confirm, get_pager_file, echo_via_pager, progressbar, clear, style, unstyle, secho, edit, launch
- `src/click/types.py`: 8 related test file(s) found by name/import/symbol heuristics (not measured coverage); size 1146 LOC; used by 3 other module(s); 30 definitions to build on
  - exported API: ParamType, Choice, DateTime, IntRange, FloatRange, File, Path, Tuple
  - declared non-underscore symbols: ParamTypeInfoDict, ParamType, CompositeParamType, FuncParamType, UnprocessedParamType, StringParamType, Choice, DateTimeInfoDict, DateTime, IntParamType, IntRange, FloatParamType
- `src/click/core.py`: 8 related test file(s) found by name/import/symbol heuristics (not measured coverage); size 3148 LOC; central module used by 8 (high impact; needs careful regression tests); 21 definitions to build on
  - exported API: ParameterSource, Context, Command, Group, CommandCollection, Parameter, Option, Argument
  - declared non-underscore symbols: ParameterSource, Context, Command, Group, CommandCollection, Parameter, Option, Argument, batch, augment_usage_errors, iter_params_for_processing
- `src/click/testing.py`: 5 related test file(s) found by name/import/symbol heuristics (not measured coverage); size 654 LOC; leaf module (low risk to extend); 9 definitions to build on
  - exported API: none (not re-exported by a package __init__ or listed in __all__)
  - declared non-underscore symbols: EchoingStdin, BytesIOCopy, StreamMixer, Result, CliRunner, make_input_stream
- `src/click/utils.py`: 4 related test file(s) found by name/import/symbol heuristics (not measured coverage); size 534 LOC; central module used by 9 (high impact; needs careful regression tests); 16 definitions to build on
  - exported API: echo, open_file, format_filename, get_app_dir
  - declared non-underscore symbols: make_str, echo, open_file, format_filename, get_app_dir
- `src/click/_textwrap.py`: 1 related test file(s) found by name/import/symbol heuristics (not measured coverage); good size (154 LOC); used by 1 other module(s); private helper module (unlikely public feature target)
  - exported API: none (not re-exported by a package __init__ or listed in __all__)
  - declared non-underscore symbols (private module: not public API unless exported above): TextWrapper
- `src/click/_compat.py`: 8 related test file(s) found by name/import/symbol heuristics (not measured coverage); size 472 LOC; central module used by 9 (high impact; needs careful regression tests); private helper module (unlikely public feature target); 33 definitions to build on
  - exported API: none (not re-exported by a package __init__ or listed in __all__)
  - declared non-underscore symbols (private module: not public API unless exported above): is_ascii_encoding, get_best_encoding, get_binary_stdin, get_binary_stdout, get_binary_stderr, get_text_stdin, get_text_stdout, get_text_stderr, open_stream, strip_ansi, should_strip_ansi, term_len

## Library files with no related test files found (3)
- `src/click/__init__.py`
- `src/click/_winconsole.py`
- `src/click/globals.py`
