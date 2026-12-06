import pytest

import click
from click.testing import CliRunner


def test_default_command_runs_without_arguments():
    @click.group(default_command="run")
    def cli():
        pass

    @cli.command()
    def run():
        click.echo("default executed")

    result = CliRunner().invoke(cli)

    assert result.exit_code == 0
    assert result.output == "default executed\n"


def test_default_command_receives_positional_arguments():
    @click.group(default_command="run")
    def cli():
        pass

    @cli.command()
    @click.argument("filename")
    def run(filename):
        click.echo(filename)

    result = CliRunner().invoke(cli, ["input.txt"])

    assert result.exit_code == 0
    assert result.output == "input.txt\n"


def test_default_command_receives_unknown_options():
    @click.group(default_command="run")
    def cli():
        pass

    @cli.command()
    @click.option("--format")
    def run(format):
        click.echo(format)

    result = CliRunner().invoke(cli, ["--format", "json"])

    assert result.exit_code == 0
    assert result.output == "json\n"


def test_explicit_subcommand_takes_precedence():
    @click.group(default_command="run")
    def cli():
        pass

    @cli.command()
    def run():
        click.echo("default")

    @cli.command()
    def status():
        click.echo("status")

    result = CliRunner().invoke(cli, ["status"])

    assert result.exit_code == 0
    assert result.output == "status\n"


def test_group_options_and_default_command_options():
    @click.group(default_command="run")
    @click.option("--verbose", is_flag=True)
    @click.pass_context
    def cli(ctx, verbose):
        ctx.ensure_object(dict)
        ctx.obj["verbose"] = verbose

    @cli.command()
    @click.option("--output")
    @click.pass_context
    def run(ctx, output):
        click.echo(f"{ctx.obj['verbose']}:{output}")

    result = CliRunner().invoke(
        cli, ["--verbose", "--output", "result.txt"]
    )

    assert result.exit_code == 0
    assert result.output == "True:result.txt\n"


def test_group_and_result_callbacks_are_preserved():
    @click.group(default_command="run")
    def cli():
        click.echo("group")

    @cli.command()
    def run():
        click.echo("child")
        return "completed"

    @cli.result_callback()
    def process_result(value):
        click.echo(f"result:{value}")

    result = CliRunner().invoke(cli)

    assert result.exit_code == 0
    assert result.output.splitlines() == [
        "group",
        "child",
        "result:completed",
    ]


def test_nested_groups_can_have_default_commands():
    @click.group(default_command="workspace")
    def cli():
        pass

    @cli.group(default_command="open")
    def workspace():
        pass

    @workspace.command()
    def open():
        click.echo("workspace opened")

    result = CliRunner().invoke(cli)

    assert result.exit_code == 0
    assert result.output == "workspace opened\n"


def test_unknown_positional_token_goes_to_default_command():
    @click.group(default_command="run")
    def cli():
        pass

    @cli.command()
    @click.argument("value")
    def run(value):
        click.echo(value)

    result = CliRunner().invoke(cli, ["not-a-command"])

    assert result.exit_code == 0
    assert result.output == "not-a-command\n"


def test_invalid_default_command_is_reported():
    @click.group(default_command="missing")
    def cli():
        pass

    result = CliRunner().invoke(cli)

    assert result.exit_code == 2
    assert "missing" in result.output
    assert "not registered" in result.output


def test_explicit_no_args_is_help_is_respected():
    @click.group(default_command="run", no_args_is_help=True)
    def cli():
        pass

    @cli.command()
    def run():
        click.echo("default")

    result = CliRunner().invoke(cli)

    assert result.exit_code == 2
    assert "Usage:" in result.output
    assert "default" not in result.output


def test_default_command_is_incompatible_with_chain_mode():
    with pytest.raises(ValueError, match="chain=True"):
        click.Group(default_command="run", chain=True)


def test_empty_default_command_is_rejected():
    with pytest.raises(ValueError, match="non-empty"):
        click.Group(default_command="")


def test_missing_command_behavior_is_unchanged_without_default():
    @click.group(no_args_is_help=False)
    def cli():
        pass

    @cli.command()
    def run():
        click.echo("run")

    result = CliRunner().invoke(cli)

    assert result.exit_code == 2
    assert "Error: Missing command." in result.output
