import pytest
import click

from click.testing import CliRunner


def invoke_choice(value, choice):
    @click.command()
    @click.argument("colour", type=choice)
    def cli(colour):
        click.echo(colour)

    return CliRunner().invoke(cli, [value])


def test_alias_resolves_to_canonical_choice():
    choice = click.Choice(
        ["red", "blue"],
        aliases={"r": "red", "b": "blue"},
    )

    result = invoke_choice("r", choice)

    assert result.exit_code == 0
    assert result.output.strip() == "red"


def test_canonical_choices_remain_supported():
    choice = click.Choice(
        ["red", "blue"],
        aliases={"r": "red"},
    )

    result = invoke_choice("blue", choice)

    assert result.exit_code == 0
    assert result.output.strip() == "blue"


def test_alias_respects_case_insensitive_mode():
    choice = click.Choice(
        ["red", "blue"],
        case_sensitive=False,
        aliases={"R": "red"},
    )

    result = invoke_choice("r", choice)

    assert result.exit_code == 0
    assert result.output.strip() == "red"


def test_alias_respects_context_token_normalization():
    choice = click.Choice(
        ["production", "development"],
        aliases={"fast_mode": "production"},
    )

    @click.command(
        context_settings={
            "token_normalize_func": (
                lambda value: value.replace("_", "-").casefold()
            )
        }
    )
    @click.argument("environment", type=choice)
    def cli(environment):
        click.echo(environment)

    result = CliRunner().invoke(cli, ["fast-mode"])

    assert result.exit_code == 0
    assert result.output.strip() == "production"


def test_shell_completion_includes_aliases():
    choice = click.Choice(
        ["red", "blue"],
        aliases={"r": "red", "b": "blue"},
    )

    ctx = click.Context(click.Command("cli"))
    param = click.Argument(["colour"], type=choice)

    results = choice.shell_complete(ctx, param, "r")
    values = {item.value for item in results}

    assert "red" in values
    assert "r" in values


def test_alias_target_must_be_an_existing_choice():
    with pytest.raises(ValueError):
        click.Choice(
            ["red", "blue"],
            aliases={"g": "green"},
        )


def test_alias_cannot_conflict_with_canonical_choice():
    with pytest.raises(ValueError):
        click.Choice(
            ["red", "blue"],
            aliases={"red": "blue"},
        )


def test_case_insensitive_alias_conflicts_are_rejected():
    with pytest.raises(ValueError):
        click.Choice(
            ["red", "blue"],
            case_sensitive=False,
            aliases={"R": "red", "r": "blue"},
        )
