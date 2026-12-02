# Repo analysis: click

- Analyzer version: 0.2.0
- Git commit: cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
- Fingerprint: `3a514b0f8690bf56...`
- Primary language: Python
- Source files: 32 | Test files: 59 | Total LOC: 23940
- Libraries detected: click, pytest
- Test frameworks: pytest
- Suggested test command (Linux/Docker): `python -m pytest -q`
- Suggested test command (Windows): `py -m pytest -q`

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
- `src/click/__init__.py` (used by 15)
- `src/click/_compat.py` (used by 9)
- `src/click/utils.py` (used by 9)
- `src/click/core.py` (used by 8)
- `src/click/exceptions.py` (used by 7)
- `src/click/globals.py` (used by 6)
- `src/click/shell_completion.py` (used by 4)
- `src/click/formatting.py` (used by 3)
- `src/click/parser.py` (used by 3)
- `src/click/termui.py` (used by 3)

## Diverse feature shortlist (one area at a time)
| # | File | Area | LOC | Score | Related tests (best first) |
|---|---|---|---|---|---|
| 1 | `src/click/decorators.py` | click/decorators | 482 | 8 | tests/test_context.py, tests/test_basic.py, tests/test_arguments.py, tests/test_formatting.py |
| 2 | `src/click/exceptions.py` | click/exceptions | 287 | 8 | tests/test_termui.py, tests/test_abort_interrupt.py, tests/test_arguments.py, tests/test_options.py |
| 3 | `src/click/formatting.py` | click/formatting | 264 | 8 | tests/test_formatting.py, tests/test_custom_classes.py |
| 4 | `src/click/shell_completion.py` | click/shell_completion | 637 | 8 | tests/test_shell_completion.py, tests/test_deprecations.py, tests/test_parser.py |
| 5 | `src/click/termui.py` | click/termui | 842 | 8 | tests/test_termui.py, tests/test_testing.py, tests/test_utils/test_echo.py, tests/test_utils/test_prompt.py |
| 6 | `src/click/types.py` | click/types | 1146 | 8 | tests/test_info_dict.py, tests/test_options.py, tests/test_termui.py, tests/test_arguments.py |
| 7 | `src/click/core.py` | click/core | 3148 | 7 | tests/test_context.py, tests/test_basic.py, tests/test_info_dict.py, tests/test_commands.py |
| 8 | `src/click/parser.py` | click/parser | 447 | 7 | tests/test_parser.py, tests/test_deprecations.py |
| 9 | `src/click/testing.py` | click/testing | 654 | 7 | tests/test_testing.py, tests/test_stream_lifecycle.py, tests/test_options.py, tests/conftest.py |
| 10 | `src/click/utils.py` | click/utils | 534 | 7 | tests/test_utils/test_open_file.py, tests/test_deprecations.py, tests/test_testing.py, tests/test_utils/test_echo.py |
| 11 | `src/click/_compat.py` | click/compat | 472 | 5 | tests/test_compat.py, tests/test_formatting.py, tests/test_imports.py, tests/test_termui.py |
| 12 | `src/click/_textwrap.py` | click/textwrap | 154 | 5 | tests/test_compat.py |

## Why these were picked
- `src/click/decorators.py`: 8 related test file(s) (regression safety); well covered by tests; size 482 LOC; used by 2 other module(s); 22 definitions to build on
  - public symbols: pass_context, pass_obj, make_pass_decorator, pass_meta_key, command, group, argument, option, confirmation_option, password_option, version_option, custom_version_option
- `src/click/exceptions.py`: 8 related test file(s) (regression safety); well covered by tests; good size (287 LOC); central module used by 7 (high impact; needs careful regression tests); 14 definitions to build on
  - public symbols: ClickException, UsageError, BadParameter, MissingParameter, NoSuchOption, NoSuchCommand, BadOptionUsage, BadArgumentUsage, NoArgsIsHelpError, FileError, Abort, Exit
- `src/click/formatting.py`: 2 related test file(s) (regression safety); good size (264 LOC); used by 3 other module(s); 5 definitions to build on
  - public symbols: HelpFormatter, measure_table, iter_rows, wrap_text, join_options
- `src/click/shell_completion.py`: 3 related test file(s) (regression safety); well covered by tests; size 637 LOC; used by 4 other module(s); 20 definitions to build on
  - public symbols: CompletionItem, ShellComplete, BashComplete, ZshComplete, FishComplete, PowerShellComplete, shell_complete, add_completion_class, get_completion_class, split_arg_string
- `src/click/termui.py`: 7 related test file(s) (regression safety); well covered by tests; size 842 LOC; used by 3 other module(s); 27 definitions to build on
  - public symbols: hidden_prompt_func, prompt, confirm, get_pager_file, echo_via_pager, progressbar, clear, style, unstyle, secho, edit, launch
- `src/click/types.py`: 8 related test file(s) (regression safety); well covered by tests; size 1146 LOC; used by 3 other module(s); 30 definitions to build on
  - public symbols: ParamTypeInfoDict, ParamType, CompositeParamType, FuncParamType, UnprocessedParamType, StringParamType, Choice, DateTimeInfoDict, DateTime, IntParamType, IntRange, FloatParamType
- `src/click/core.py`: 8 related test file(s) (regression safety); well covered by tests; size 3148 LOC; central module used by 8 (high impact; needs careful regression tests); 21 definitions to build on
  - public symbols: ParameterSource, Context, Command, Group, CommandCollection, Parameter, Option, Argument, batch, augment_usage_errors, iter_params_for_processing
- `src/click/parser.py`: 2 related test file(s) (regression safety); size 447 LOC; used by 3 other module(s); 8 definitions to build on
- `src/click/testing.py`: 6 related test file(s) (regression safety); well covered by tests; size 654 LOC; leaf module (low risk to extend); 9 definitions to build on
  - public symbols: EchoingStdin, BytesIOCopy, StreamMixer, Result, CliRunner, make_input_stream
- `src/click/utils.py`: 4 related test file(s) (regression safety); well covered by tests; size 534 LOC; central module used by 9 (high impact; needs careful regression tests); 16 definitions to build on
  - public symbols: make_str, echo, open_file, format_filename, get_app_dir
- `src/click/_compat.py`: 8 related test file(s) (regression safety); well covered by tests; size 472 LOC; central module used by 9 (high impact; needs careful regression tests); private helper module (unlikely public feature target); 30 definitions to build on
  - public symbols: is_ascii_encoding, get_best_encoding, get_binary_stdin, get_binary_stdout, get_binary_stderr, get_text_stdin, get_text_stdout, get_text_stderr, open_stream, strip_ansi, should_strip_ansi, term_len
- `src/click/_textwrap.py`: 1 related test file(s) (regression safety); good size (154 LOC); used by 1 other module(s); private helper module (unlikely public feature target)
  - public symbols: TextWrapper

## Source files with no related tests (first 50)
- `src/click/__init__.py`
- `src/click/_winconsole.py`
- `src/click/globals.py`
