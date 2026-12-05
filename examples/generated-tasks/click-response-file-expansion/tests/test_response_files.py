
import click
from click.testing import CliRunner


def make_name_command(**attrs):
    @click.command(**attrs)
    @click.option("--name", required=True)
    def cli(name):
        click.echo(name)

    return cli


def test_expands_response_file(tmp_path):
    response_file = tmp_path / "args.txt"
    response_file.write_text('--name "Ada Lovelace"', encoding="utf-8")

    result = CliRunner().invoke(
        make_name_command(response_file_prefix="@"),
        [f"@{response_file}"],
    )

    assert result.exit_code == 0
    assert result.output.strip() == "Ada Lovelace"


def test_nested_response_files_use_including_file_directory(tmp_path):
    nested_dir = tmp_path / "nested"
    nested_dir.mkdir()

    inner = nested_dir / "inner.args"
    inner.write_text('--name "Nested User"', encoding="utf-8")

    outer = tmp_path / "outer.args"
    outer.write_text("@nested/inner.args", encoding="utf-8")

    result = CliRunner().invoke(
        make_name_command(response_file_prefix="@"),
        [f"@{outer}"],
    )

    assert result.exit_code == 0
    assert result.output.strip() == "Nested User"


def test_multiple_response_files_are_expanded_in_order(tmp_path):
    first = tmp_path / "first.args"
    second = tmp_path / "second.args"

    first.write_text("--first Alice", encoding="utf-8")
    second.write_text("--last Example", encoding="utf-8")

    @click.command(response_file_prefix="@")
    @click.option("--first", required=True)
    @click.option("--last", required=True)
    def cli(first, last):
        click.echo(f"{first} {last}")

    result = CliRunner().invoke(cli, [f"@{first}", f"@{second}"])

    assert result.exit_code == 0
    assert result.output.strip() == "Alice Example"


def test_response_file_supports_quotes_and_comments(tmp_path):
    response_file = tmp_path / "args.txt"
    response_file.write_text(
        '--name "Ada # Lovelace" # this is a comment\n',
        encoding="utf-8",
    )

    result = CliRunner().invoke(
        make_name_command(response_file_prefix="@"),
        [f"@{response_file}"],
    )

    assert result.exit_code == 0
    assert result.output.strip() == "Ada # Lovelace"


def test_response_file_supports_utf8_bom(tmp_path):
    response_file = tmp_path / "args.txt"
    response_file.write_text(
        '\ufeff--name "BOM User"',
        encoding="utf-8",
    )

    result = CliRunner().invoke(
        make_name_command(response_file_prefix="@"),
        [f"@{response_file}"],
    )

    assert result.exit_code == 0
    assert result.output.strip() == "BOM User"


def test_doubled_prefix_escapes_response_file_expansion():
    @click.command(response_file_prefix="@")
    @click.argument("value")
    def cli(value):
        click.echo(value)

    result = CliRunner().invoke(cli, ["@@literal"])

    assert result.exit_code == 0
    assert result.output.strip() == "@literal"


def test_response_file_expansion_is_disabled_by_default():
    @click.command()
    @click.argument("value")
    def cli(value):
        click.echo(value)

    result = CliRunner().invoke(cli, ["@literal"])

    assert result.exit_code == 0
    assert result.output.strip() == "@literal"


def test_tokens_after_double_dash_are_not_expanded(tmp_path):
    response_file = tmp_path / "tail.args"
    response_file.write_text("expanded", encoding="utf-8")

    @click.command(response_file_prefix="@")
    @click.argument("values", nargs=-1)
    def cli(values):
        click.echo("|".join(values))

    literal_token = f"@{response_file}"
    result = CliRunner().invoke(cli, ["--", literal_token])

    assert result.exit_code == 0
    assert result.output.strip() == literal_token


def test_missing_response_file_returns_click_error(tmp_path):
    missing = tmp_path / "missing.args"

    result = CliRunner().invoke(
        make_name_command(response_file_prefix="@"),
        [f"@{missing}"],
    )

    assert result.exit_code == 2
    assert str(missing) in result.output


def test_recursive_response_file_inclusion_is_rejected(tmp_path):
    first = tmp_path / "first.args"
    second = tmp_path / "second.args"

    first.write_text("@second.args", encoding="utf-8")
    second.write_text("@first.args", encoding="utf-8")

    result = CliRunner().invoke(
        make_name_command(response_file_prefix="@"),
        [f"@{first}"],
    )

    assert result.exit_code == 2
    assert "recursive" in result.output.lower()


def test_malformed_response_file_returns_click_error(tmp_path):
    response_file = tmp_path / "malformed.args"
    response_file.write_text('--name "unclosed quote', encoding="utf-8")

    result = CliRunner().invoke(
        make_name_command(response_file_prefix="@"),
        [f"@{response_file}"],
    )

    assert result.exit_code == 2
    assert str(response_file) in result.output


def test_repeated_response_file_inclusion_is_allowed(tmp_path):
    response_file = tmp_path / "repeat.args"
    response_file.write_text("one two", encoding="utf-8")

    @click.command(response_file_prefix="@")
    @click.argument("values", nargs=-1)
    def cli(values):
        click.echo("|".join(values))

    result = CliRunner().invoke(
        cli,
        [f"@{response_file}", f"@{response_file}"],
    )

    assert result.exit_code == 0
    assert result.output.strip() == "one|two|one|two"


def test_nested_response_file_supports_absolute_path(tmp_path):
    inner = tmp_path / "inner.args"
    inner.write_text('--name "Absolute Path"', encoding="utf-8")

    outer = tmp_path / "outer.args"
    outer.write_text(f'"@{inner.as_posix()}"', encoding="utf-8")

    result = CliRunner().invoke(
        make_name_command(response_file_prefix="@"),
        [f"@{outer}"],
    )

    assert result.exit_code == 0
    assert result.output.strip() == "Absolute Path"


def test_invalid_utf8_response_file_returns_click_error(tmp_path):
    response_file = tmp_path / "invalid.args"
    response_file.write_bytes(b"\xff\xfe\xfa")

    result = CliRunner().invoke(
        make_name_command(response_file_prefix="@"),
        [f"@{response_file}"],
    )

    assert result.exit_code == 2
    assert str(response_file) in result.output


def test_response_file_nesting_depth_is_limited(tmp_path):
    files = [tmp_path / f"level_{i}.args" for i in range(11)]

    for i in range(10):
        files[i].write_text(
            f"@{files[i + 1].name}",
            encoding="utf-8",
        )

    files[10].write_text('--name "Too Deep"', encoding="utf-8")

    result = CliRunner().invoke(
        make_name_command(response_file_prefix="@"),
        [f"@{files[0]}"],
    )

    assert result.exit_code == 2
    assert "maximum depth of 10" in result.output.lower()


def test_group_expands_response_file_before_subcommand_parsing(tmp_path):
    response_file = tmp_path / "command.args"
    response_file.write_text("hello", encoding="utf-8")

    @click.group(response_file_prefix="@")
    def cli():
        pass

    @cli.command()
    def hello():
        click.echo("Hello from subcommand")

    result = CliRunner().invoke(cli, [f"@{response_file}"])

    assert result.exit_code == 0
    assert result.output.strip() == "Hello from subcommand"


def test_inline_option_value_is_not_expanded(tmp_path):
    response_file = tmp_path / "value.args"
    response_file.write_text("unexpected", encoding="utf-8")

    @click.command(response_file_prefix="@")
    @click.option("--config")
    def cli(config):
        click.echo(config)

    argument = f"--config=@{response_file}"
    result = CliRunner().invoke(cli, [argument])

    assert result.exit_code == 0
    assert result.output.strip() == f"@{response_file}"

def test_doubled_prefix_inside_response_file_is_escaped(tmp_path):
    response_file = tmp_path / "args.txt"
    response_file.write_text("@@literal", encoding="utf-8")

    @click.command(response_file_prefix="@")
    @click.argument("value")
    def cli(value):
        click.echo(value)

    result = CliRunner().invoke(cli, [f"@{response_file}"])

    assert result.exit_code == 0
    assert result.output.strip() == "@literal"


def test_double_dash_inside_nested_file_stops_all_further_expansion(tmp_path):
    inner = tmp_path / "inner.args"
    inner.write_text("-- @literal", encoding="utf-8")

    outer = tmp_path / "outer.args"
    outer.write_text("@inner.args", encoding="utf-8")

    @click.command(response_file_prefix="@")
    @click.argument("values", nargs=-1)
    def cli(values):
        click.echo("|".join(values))

    result = CliRunner().invoke(
        cli,
        [f"@{outer}", "@still-literal"],
    )

    assert result.exit_code == 0
    assert result.output.strip() == "@literal|@still-literal"


def test_shell_completion_precedes_response_file_expansion(monkeypatch):
    def unexpected_expansion(*args, **kwargs):
        raise AssertionError(
            "Response-file expansion must not run during shell completion"
        )

    monkeypatch.setattr(
        "click.core._expand_args_from_files",
        unexpected_expansion,
    )

    cli = click.Group(
        "cli",
        commands=[click.Command("a"), click.Command("b")],
        response_file_prefix="@",
    )

    result = CliRunner().invoke(
        cli,
        ["@missing.args"],
        env={
            "_CLI_COMPLETE": "bash_complete",
            "COMP_WORDS": "",
            "COMP_CWORD": "0",
        },
    )

    assert result.exit_code == 0
    assert result.output == "plain,a\nplain,b\n"


def test_subcommand_expands_its_own_response_file(tmp_path):
    response_file = tmp_path / "child.args"
    response_file.write_text("Ada", encoding="utf-8")

    @click.group()
    def cli():
        pass

    @cli.command(response_file_prefix="@")
    @click.argument("name")
    def greet(name):
        click.echo(f"Hello {name}")

    result = CliRunner().invoke(
        cli,
        ["greet", f"@{response_file}"],
    )

    assert result.exit_code == 0
    assert result.output.strip() == "Hello Ada"


def test_chained_subcommand_expands_its_own_response_file(tmp_path):
    response_file = tmp_path / "chain.args"
    response_file.write_text("Ada", encoding="utf-8")

    @click.group(chain=True)
    def cli():
        pass

    @cli.command(response_file_prefix="@")
    @click.argument("name")
    def greet(name):
        click.echo(f"Hello {name}")

    @cli.command()
    def finish():
        click.echo("Finished")

    result = CliRunner().invoke(
        cli,
        ["greet", f"@{response_file}", "finish"],
    )

    assert result.exit_code == 0
    assert result.output.strip() == "Hello Ada\nFinished"
