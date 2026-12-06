import json

import pytest

import click


def write_config(tmp_path, data):
    config_file = tmp_path / "config.json"
    config_file.write_text(json.dumps(data), encoding="utf-8")
    return config_file


def test_load_config_file(runner, tmp_path):
    config_file = write_config(tmp_path, {"name": "configured"})

    @click.command(context_settings={"config_file": config_file})
    @click.option("--name", default="original")
    @click.pass_context
    def cli(ctx, name):
        click.echo(f"{name}:{ctx.get_parameter_source('name').name}")

    result = runner.invoke(cli)

    assert not result.exception
    assert result.output == "configured:CONFIG_FILE\n"


@pytest.mark.parametrize(
    (
        "config",
        "args",
        "env",
        "default_map",
        "expected_value",
        "expected_source",
    ),
    [
        pytest.param(
            {"name": "configured"},
            ["--name", "cli"],
            {"NAME": "environment"},
            {"name": "mapped"},
            "cli",
            "COMMANDLINE",
            id="command-line-wins",
        ),
        pytest.param(
            {"name": "configured"},
            [],
            {"NAME": "environment"},
            {"name": "mapped"},
            "environment",
            "ENVIRONMENT",
            id="environment-wins",
        ),
        pytest.param(
            {"name": "configured"},
            [],
            None,
            {"name": "mapped"},
            "configured",
            "CONFIG_FILE",
            id="config-file-wins",
        ),
        pytest.param(
            {},
            [],
            None,
            {"name": "mapped"},
            "mapped",
            "DEFAULT_MAP",
            id="default-map-fallback",
        ),
        pytest.param(
            {},
            [],
            None,
            None,
            "original",
            "DEFAULT",
            id="parameter-default-fallback",
        ),
    ],
)
def test_config_file_precedence(
    runner,
    tmp_path,
    config,
    args,
    env,
    default_map,
    expected_value,
    expected_source,
):
    config_file = write_config(tmp_path, config)

    @click.command(context_settings={"config_file": config_file})
    @click.option("--name", default="original", envvar="NAME")
    @click.pass_context
    def cli(ctx, name):
        source = ctx.get_parameter_source("name")
        click.echo(f"{name}:{source.name}")

    kwargs = {}

    if env is not None:
        kwargs["env"] = env

    if default_map is not None:
        kwargs["default_map"] = default_map

    result = runner.invoke(cli, args, **kwargs)

    assert not result.exception
    assert result.output == f"{expected_value}:{expected_source}\n"


def test_config_file_explicit_none(runner, tmp_path):
    config_file = write_config(tmp_path, {"name": None})

    @click.command(context_settings={"config_file": config_file})
    @click.option("--name", default="original")
    @click.pass_context
    def cli(ctx, name):
        source = ctx.get_parameter_source("name")
        click.echo(f"{name!r}:{source.name}")

    result = runner.invoke(cli)

    assert not result.exception
    assert result.output == "None:CONFIG_FILE\n"


@pytest.mark.parametrize(
    ("value", "param_type", "default", "expected"),
    [
        pytest.param("", click.STRING, "original", "", id="empty-string"),
        pytest.param(0, click.INT, 10, "0", id="zero"),
        pytest.param(False, click.BOOL, True, "False", id="false"),
    ],
)
def test_config_file_falsy_values(
    runner, tmp_path, value, param_type, default, expected
):
    config_file = write_config(tmp_path, {"value": value})

    @click.command(context_settings={"config_file": config_file})
    @click.option("--value", type=param_type, default=default)
    @click.pass_context
    def cli(ctx, value):
        source = ctx.get_parameter_source("value")
        click.echo(f"{value}:{source.name}")

    result = runner.invoke(cli)

    assert not result.exception
    assert result.output == f"{expected}:CONFIG_FILE\n"


def test_nested_command_config_sections(runner, tmp_path):
    config_file = write_config(
        tmp_path,
        {
            "name": "root-config",
            "child": {
                "name": "child-config",
            },
        },
    )

    @click.group(context_settings={"config_file": config_file})
    @click.option("--name", default="root-default")
    @click.pass_context
    def cli(ctx, name):
        source = ctx.get_parameter_source("name")
        click.echo(f"root={name}:{source.name}")

    @cli.command()
    @click.option("--name", default="child-default")
    @click.pass_context
    def child(ctx, name):
        source = ctx.get_parameter_source("name")
        click.echo(f"child={name}:{source.name}")

    result = runner.invoke(cli, ["child"])

    assert not result.exception
    assert result.output == (
        "root=root-config:CONFIG_FILE\n"
        "child=child-config:CONFIG_FILE\n"
    )


def test_missing_nested_config_section(runner, tmp_path):
    config_file = write_config(
        tmp_path,
        {"unrelated": {"name": "other-value"}},
    )

    @click.group(context_settings={"config_file": config_file})
    def cli():
        pass

    @cli.command()
    @click.option("--name", default="child-default")
    def child(name):
        click.echo(name)

    result = runner.invoke(cli, ["child"])

    assert not result.exception
    assert result.output == "child-default\n"


def test_invalid_nested_config_section(runner, tmp_path):
    config_file = write_config(tmp_path, {"child": "not-an-object"})

    @click.group(context_settings={"config_file": config_file})
    def cli():
        pass

    @cli.command()
    def child():
        pass

    result = runner.invoke(cli, ["child"])

    assert result.exit_code == 2
    assert "must be a JSON object" in result.output


def test_missing_config_file(runner, tmp_path):
    config_file = tmp_path / "missing.json"

    @click.command(context_settings={"config_file": config_file})
    def cli():
        pass

    result = runner.invoke(cli)

    assert result.exit_code == 2
    assert "Could not read configuration file" in result.output


def test_invalid_json_config_file(runner, tmp_path):
    config_file = tmp_path / "invalid.json"
    config_file.write_text("{invalid json", encoding="utf-8")

    @click.command(context_settings={"config_file": config_file})
    def cli():
        pass

    result = runner.invoke(cli)

    assert result.exit_code == 2
    assert "Invalid JSON in configuration file" in result.output


def test_config_file_must_contain_json_object(runner, tmp_path):
    config_file = tmp_path / "array.json"
    config_file.write_text("[1, 2, 3]", encoding="utf-8")

    @click.command(context_settings={"config_file": config_file})
    def cli():
        pass

    result = runner.invoke(cli)

    assert result.exit_code == 2
    assert "Configuration file must contain a JSON object" in result.output


def test_config_file_multi_value_json_array(runner, tmp_path):
    config_file = write_config(tmp_path, {"pair": ["one", "two"]})

    @click.command(context_settings={"config_file": config_file})
    @click.option("--pair", nargs=2)
    def cli(pair):
        click.echo(repr(pair))

    result = runner.invoke(cli)

    assert not result.exception
    assert result.output == "('one', 'two')\n"


def test_config_file_multi_value_string(runner, tmp_path):
    config_file = write_config(tmp_path, {"pair": "one two"})

    @click.command(context_settings={"config_file": config_file})
    @click.option("--pair", nargs=2)
    def cli(pair):
        click.echo(repr(pair))

    result = runner.invoke(cli)

    assert not result.exception
    assert result.output == "('one', 'two')\n"


def test_lookup_config_distinguishes_missing_and_none(tmp_path):
    config_file = write_config(
        tmp_path,
        {"present": None, "zero": 0},
    )

    ctx = click.Context(
        click.Command("test"),
        config_file=config_file,
    )

    assert ctx._config_map_has("present")
    assert ctx.lookup_config("present") is None

    assert ctx._config_map_has("zero")
    assert ctx.lookup_config("zero") == 0

    assert not ctx._config_map_has("missing")
    assert ctx.lookup_config("missing") is None
