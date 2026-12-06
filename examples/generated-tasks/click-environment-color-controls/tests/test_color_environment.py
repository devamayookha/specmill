import click
import click._compat
import pytest
from click.testing import CliRunner


STYLED = click.style("color", fg="red")
PLAIN = "color\n"
COLORED = f"{STYLED}\n"


@pytest.fixture(autouse=True)
def clean_color_environment(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("FORCE_COLOR", raising=False)


def use_non_tty(monkeypatch):
    monkeypatch.setattr(click._compat, "isatty", lambda stream: False)


def test_force_color_enables_color_without_tty(monkeypatch, capfd):
    monkeypatch.setenv("FORCE_COLOR", "1")
    use_non_tty(monkeypatch)
    click.echo(STYLED)
    assert capfd.readouterr().out == COLORED


def test_force_color_zero_still_enables_color(monkeypatch, capfd):
    monkeypatch.setenv("FORCE_COLOR", "0")
    use_non_tty(monkeypatch)
    click.echo(STYLED)
    assert capfd.readouterr().out == COLORED


def test_no_color_disables_color_on_tty(monkeypatch, capfd):
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setattr(click._compat, "isatty", lambda stream: True)
    click.echo(STYLED)
    assert capfd.readouterr().out == PLAIN


def test_no_color_takes_precedence_over_force_color(monkeypatch, capfd):
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("FORCE_COLOR", "1")
    monkeypatch.setattr(click._compat, "isatty", lambda stream: True)
    click.echo(STYLED)
    assert capfd.readouterr().out == PLAIN


def test_empty_color_variables_use_tty_detection(monkeypatch, capfd):
    monkeypatch.setenv("NO_COLOR", "")
    monkeypatch.setenv("FORCE_COLOR", "")
    monkeypatch.setattr(click._compat, "isatty", lambda stream: True)
    click.echo(STYLED)
    assert capfd.readouterr().out == COLORED


def test_empty_color_variables_fall_back_to_non_tty(monkeypatch, capfd):
    monkeypatch.setenv("NO_COLOR", "")
    monkeypatch.setenv("FORCE_COLOR", "")
    use_non_tty(monkeypatch)
    click.echo(STYLED)
    assert capfd.readouterr().out == PLAIN


def test_explicit_color_true_overrides_environment(monkeypatch, capfd):
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("FORCE_COLOR", "1")
    use_non_tty(monkeypatch)
    click.echo(STYLED, color=True)
    assert capfd.readouterr().out == COLORED


def test_explicit_color_false_overrides_environment(monkeypatch, capfd):
    monkeypatch.setenv("FORCE_COLOR", "1")
    use_non_tty(monkeypatch)
    click.echo(STYLED, color=False)
    assert capfd.readouterr().out == PLAIN


def test_explicit_context_color_true_overrides_environment(monkeypatch, capfd):
    monkeypatch.setenv("NO_COLOR", "1")
    use_non_tty(monkeypatch)
    ctx = click.Context(click.Command("test"), color=True)
    with ctx.scope():
        click.echo(STYLED)
    assert capfd.readouterr().out == COLORED


def test_explicit_context_color_false_overrides_environment(monkeypatch, capfd):
    monkeypatch.setenv("FORCE_COLOR", "1")
    use_non_tty(monkeypatch)
    ctx = click.Context(click.Command("test"), color=False)
    with ctx.scope():
        click.echo(STYLED)
    assert capfd.readouterr().out == PLAIN


def test_cli_runner_force_color():
    @click.command()
    def cli():
        click.echo(STYLED)

    result = CliRunner().invoke(cli, env={"FORCE_COLOR": "1"})
    assert result.exit_code == 0
    assert result.output == COLORED


def test_cli_runner_no_color_over_force_color():
    @click.command()
    def cli():
        click.echo(STYLED)

    result = CliRunner().invoke(
        cli, env={"NO_COLOR": "1", "FORCE_COLOR": "1"}
    )
    assert result.exit_code == 0
    assert result.output == PLAIN
