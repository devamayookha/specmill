import json
import subprocess
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from specmill.behavioral_probe import (
    verify_probe_definition,
    verify_probe_json,
)


@pytest.fixture
def probe_repository(tmp_path):
    package = tmp_path / "src" / "probe_pkg"
    package.mkdir(parents=True)

    (package / "__init__.py").write_text(
        """
class Demo:
    def __init__(self, supported=None):
        self.supported = supported

    def render(self, existing=None):
        return existing


class RaisesCustomError:
    def __init__(self, **kwargs):
        raise ValueError("custom validation failed")


def standalone(existing=None):
    return existing
""",
        encoding="utf-8",
    )

    # Create an isolated Click package for the formatter probe.
    click_package = tmp_path / "src" / "click"
    click_package.mkdir(parents=True)

    (click_package / "__init__.py").write_text(
        "",
        encoding="utf-8",
    )

    (click_package / "_termui_impl.py").write_text(
        """
class ProgressBar:
    def __init__(
        self,
        iterable=None,
        length=0,
        bar_template="%(label)s %(bar)s",
        file=None,
        show_eta=False,
    ):
        self.iterable = iterable
        self.length = length
        self.bar_template = bar_template
        self.file = file
        self.show_eta = show_eta

    def format_progress_line(self):
        return self.bar_template % {
            "label": "",
            "bar": "",
            "info": "",
        }
""",
        encoding="utf-8",
    )

    return tmp_path


def make_probe(**overrides):
    probe = {
        "schema_version": "1.0",
        "probe_id": "PROBE-001",
        "probe_type": "constructor_keyword",
        "target": {
            "module": "probe_pkg",
            "symbol": "Demo",
        },
        "scope": "constructor_api",
        "input": {
            "keyword": "missing",
            "kwargs": {"missing": True},
        },
    }

    probe.update(overrides)
    return probe


def make_method_probe(**overrides):
    probe = make_probe(
        probe_type="method_signature_parameter",
        scope="method_signature",
        input={
            "method": "render",
            "parameter": "missing",
        },
    )

    probe.update(overrides)
    return probe


def make_callable_probe(**overrides):
    probe = make_probe(
        probe_type="callable_signature_parameter",
        target={
            "module": "probe_pkg",
            "symbol": "standalone",
        },
        scope="callable_signature",
        input={
            "parameter": "missing",
        },
    )

    probe.update(overrides)
    return probe


def make_format_probe(**overrides):
    probe = make_probe(
        probe_type="format_template_token",
        target={
            "module": "click._termui_impl",
            "symbol": "ProgressBar",
        },
        scope="allowlisted_formatter_token",
        input={
            "probe_key": "click_progress_bar_rate",
            "method": "format_progress_line",
            "template": "%(label)s %(rate)s",
        },
    )

    probe.update(overrides)
    return probe


# ---------------------------------------------------------
# Constructor keyword tests
# ---------------------------------------------------------

def test_constructor_keyword_absence_returns_absent(
    probe_repository,
):
    result = verify_probe_definition(
        probe_repository,
        make_probe(),
    )

    assert result["status"] == "absent"
    assert result["probe_id"] == "PROBE-001"
    assert result["target_symbol"] == "probe_pkg.Demo"
    assert result["tested_scope"] == "constructor_api"
    assert result["repository_commit"] is None
    assert result["behavioural_novelty_proven"] is False
    assert result["limitations"]


def test_constructor_keyword_acceptance_returns_present(
    probe_repository,
):
    probe = make_probe(
        input={
            "keyword": "supported",
            "kwargs": {"supported": "value"},
        }
    )

    result = verify_probe_definition(
        probe_repository,
        probe,
    )

    assert result["status"] == "present"
    assert "accepted" in result["observed_behaviour"]


def test_constructor_exception_returns_inconclusive(
    probe_repository,
):
    probe = make_probe(
        target={
            "module": "probe_pkg",
            "symbol": "RaisesCustomError",
        }
    )

    result = verify_probe_definition(
        probe_repository,
        probe,
    )

    assert result["status"] == "inconclusive"


# ---------------------------------------------------------
# Method signature parameter tests
# ---------------------------------------------------------

def test_method_signature_parameter_absence(
    probe_repository,
):
    result = verify_probe_definition(
        probe_repository,
        make_method_probe(),
    )

    assert result["status"] == "absent"
    assert result["tested_scope"] == "method_signature"
    assert result["execution_status"] == "absent_parameter"
    assert result["execution_scope"] == "method_signature_only"
    assert result["behavioural_novelty_proven"] is False


def test_method_signature_parameter_present(
    probe_repository,
):
    probe = make_method_probe(
        input={
            "method": "render",
            "parameter": "existing",
        }
    )

    result = verify_probe_definition(
        probe_repository,
        probe,
    )

    assert result["status"] == "present"
    assert result["execution_status"] == "parameter_present"


def test_method_signature_rejects_variadic_kwargs(
    probe_repository,
):
    probe = make_method_probe(
        target={
            "module": "probe_pkg",
            "symbol": "RaisesCustomError",
        },
        input={
            "method": "__init__",
            "parameter": "missing",
        },
    )

    result = verify_probe_definition(
        probe_repository,
        probe,
    )

    assert result["status"] == "inconclusive"


# ---------------------------------------------------------
# Callable signature parameter tests
# ---------------------------------------------------------

def test_callable_signature_parameter_absence(
    probe_repository,
):
    result = verify_probe_definition(
        probe_repository,
        make_callable_probe(),
    )

    assert result["status"] == "absent"
    assert result["tested_scope"] == "callable_signature"
    assert result["execution_status"] == "absent_parameter"
    assert result["execution_scope"] == "callable_signature_only"
    assert result["behavioural_novelty_proven"] is False


def test_callable_signature_parameter_present(
    probe_repository,
):
    probe = make_callable_probe(
        input={
            "parameter": "existing",
        }
    )

    result = verify_probe_definition(
        probe_repository,
        probe,
    )

    assert result["status"] == "present"
    assert result["execution_status"] == "parameter_present"


# ---------------------------------------------------------
# Format template token tests
# ---------------------------------------------------------

def test_format_template_probe_uses_runtime_allowlist(
    probe_repository,
):
    from specmill.absence_verification import verify_absence_probe

    result = verify_absence_probe(
        repository_root=probe_repository,
        probe={
            "probe_type": "format_template_token",
            "module": "click._termui_impl",
            "symbol": "ProgressBar",
            "probe_key": "click_progress_bar_rate",
            "method": "format_progress_line",
            "template": "%(label)s %(rate)s",
        },
    )

    assert result["status"] in {
        "absent_template_token",
        "template_token_present",
        "inconclusive",
    }

    assert result["scope"] == "allowlisted_formatter_token"


def test_format_template_probe_rejects_unknown_allowlist_key(
    probe_repository,
):
    probe = make_format_probe(
        input={
            "probe_key": "unknown_formatter",
            "method": "format_progress_line",
            "template": "%(label)s %(rate)s",
        }
    )

    result = verify_probe_definition(
        probe_repository,
        probe,
    )

    assert result["status"] == "error"
    assert result["behavioural_novelty_proven"] is False


def test_format_template_probe_rejects_wrong_target(
    probe_repository,
):
    probe = make_format_probe(
        target={
            "module": "probe_pkg",
            "symbol": "Demo",
        }
    )

    result = verify_probe_definition(
        probe_repository,
        probe,
    )

    assert result["status"] == "error"


# ---------------------------------------------------------
# Unsupported probe and input tests
# ---------------------------------------------------------

def test_unsupported_probe_type_is_inconclusive(
    probe_repository,
):
    result = verify_probe_definition(
        probe_repository,
        make_probe(probe_type="unknown_handler"),
    )

    assert result["status"] == "inconclusive"
    assert "was not executed" in " ".join(
        result["limitations"]
    )


def test_malformed_json_returns_error(probe_repository):
    result = verify_probe_json(
        probe_repository,
        '{"schema_version":',
    )

    assert result["status"] == "error"
    assert result["probe_id"] is None


def test_missing_required_field_returns_error(
    probe_repository,
):
    probe = make_probe()
    del probe["scope"]

    result = verify_probe_definition(
        probe_repository,
        probe,
    )

    assert result["status"] == "error"
    assert "Missing required" in result["observed_behaviour"]


def test_python_source_is_not_executed_as_probe_definition(
    probe_repository,
):
    marker = probe_repository / "SHOULD_NOT_EXIST"

    source = (
        "__import__('pathlib').Path("
        + repr(str(marker))
        + ").write_text('executed')"
    )

    result = verify_probe_json(
        probe_repository,
        source,
    )

    assert result["status"] == "error"
    assert not marker.exists()


def test_commit_sha_is_recorded_when_git_metadata_exists(
    tmp_path,
):
    repo = tmp_path / "git_repo"
    repo.mkdir()

    def git(*args):
        return subprocess.run(
            ["git", *args],
            cwd=repo,
            capture_output=True,
            text=True,
            check=True,
        )

    git("init", "-q")
    git("config", "user.name", "SpecMill Tests")
    git("config", "user.email", "tests@specmill.local")

    (repo / "README.md").write_text(
        "test\n",
        encoding="utf-8",
    )

    git("add", "README.md")
    git("commit", "-m", "Initial commit")

    expected_commit = git(
        "rev-parse",
        "HEAD",
    ).stdout.strip()

    result = verify_probe_definition(
        repo,
        make_probe(probe_type="unsupported"),
    )

    assert result["repository_commit"] == expected_commit


# ---------------------------------------------------------
# Definition validation tests
# ---------------------------------------------------------

def test_rejects_unsupported_schema_version(probe_repository):
    result = verify_probe_definition(
        probe_repository,
        make_probe(schema_version="2.0"),
    )

    assert result["status"] == "error"


def test_rejects_unexpected_top_level_field(probe_repository):
    probe = make_probe()
    probe["executable"] = "print('unsafe')"

    result = verify_probe_definition(
        probe_repository,
        probe,
    )

    assert result["status"] == "error"
    assert "Unsupported top-level" in result["observed_behaviour"]


def test_rejects_invalid_constructor_scope(probe_repository):
    result = verify_probe_definition(
        probe_repository,
        make_probe(scope="general_behaviour"),
    )

    assert result["status"] == "error"


def test_rejects_invalid_constructor_input(probe_repository):
    result = verify_probe_definition(
        probe_repository,
        make_probe(
            input={
                "keyword": "missing",
                "kwargs": {},
            }
        ),
    )

    assert result["status"] == "error"


@pytest.mark.parametrize(
    "probe_factory",
    [
        make_method_probe,
        make_callable_probe,
    ],
)
def test_rejects_invalid_signature_scope(
    probe_repository,
    probe_factory,
):
    probe = probe_factory(scope="general_behaviour")

    result = verify_probe_definition(
        probe_repository,
        probe,
    )

    assert result["status"] == "error"


def test_rejects_invalid_method_input(probe_repository):
    probe = make_method_probe(
        input={
            "method": "render",
            "parameter": "not a valid name",
        }
    )

    result = verify_probe_definition(
        probe_repository,
        probe,
    )

    assert result["status"] == "error"


def test_rejects_invalid_callable_input(probe_repository):
    probe = make_callable_probe(
        input={
            "parameter": "not a valid name",
        }
    )

    result = verify_probe_definition(
        probe_repository,
        probe,
    )

    assert result["status"] == "error"


# ---------------------------------------------------------
# Fail-closed behaviour tests
# ---------------------------------------------------------

def test_invalid_handler_status_fails_closed(
    probe_repository,
    monkeypatch,
):
    from specmill import behavioral_probe

    monkeypatch.setitem(
        behavioral_probe.PROBE_HANDLERS,
        "constructor_keyword",
        lambda *args: {
            "status": "absent_without_evidence"
        },
    )

    result = verify_probe_definition(
        probe_repository,
        make_probe(),
    )

    assert result["status"] == "error"
    assert "invalid status" in result["observed_behaviour"].lower()
    assert result["behavioural_novelty_proven"] is False


def test_unexpected_handler_exception_fails_closed(
    probe_repository,
    monkeypatch,
):
    from specmill import behavioral_probe

    def broken_handler(*args):
        raise RuntimeError("simulated verifier crash")

    monkeypatch.setitem(
        behavioral_probe.PROBE_HANDLERS,
        "constructor_keyword",
        broken_handler,
    )

    result = verify_probe_definition(
        probe_repository,
        make_probe(),
    )

    assert result["status"] == "error"
    assert "Unexpected verifier failure" in result["observed_behaviour"]
    assert result["behavioural_novelty_proven"] is False


def test_handler_returning_unknown_status_fails_closed(
    probe_repository,
    monkeypatch,
):
    from specmill import behavioral_probe

    def invalid_handler(
        repository_root,
        data,
        timeout_seconds,
    ):
        return {
            "status": "verified_novelty",
            "observed_behaviour": "invalid status",
            "limitations": [],
        }

    monkeypatch.setitem(
        behavioral_probe.PROBE_HANDLERS,
        "constructor_keyword",
        invalid_handler,
    )

    result = verify_probe_definition(
        probe_repository,
        make_probe(),
    )

    assert result["status"] == "error"
    assert result["behavioural_novelty_proven"] is False


# ---------------------------------------------------------
# JSON Schema tests
# ---------------------------------------------------------

@pytest.fixture
def behavioral_schema():
    schema_path = (
        Path(__file__).parents[1]
        / "schemas"
        / "behavioral_probe.schema.json"
    )

    schema = json.loads(
        schema_path.read_text(encoding="utf-8")
    )

    Draft202012Validator.check_schema(schema)

    return schema


def test_probe_schema_is_valid(behavioral_schema):
    Draft202012Validator.check_schema(behavioral_schema)


def test_sample_probe_conforms_to_schema(behavioral_schema):
    root = Path(__file__).parents[1]

    probe = json.loads(
        (
            root
            / "examples"
            / "behavioral-probes"
            / "constructor_keyword.json"
        ).read_text(encoding="utf-8")
    )

    Draft202012Validator(behavioral_schema).validate(probe)


def test_schema_rejects_invalid_constructor_probe(
    behavioral_schema,
):
    probe = make_probe(scope="general_behaviour")

    with pytest.raises(ValidationError):
        Draft202012Validator(
            behavioral_schema
        ).validate(probe)


@pytest.mark.parametrize(
    "probe_factory",
    [
        make_method_probe,
        make_callable_probe,
        make_format_probe,
    ],
)
def test_schema_accepts_supported_probe_definitions(
    behavioral_schema,
    probe_factory,
):
    probe = probe_factory()

    Draft202012Validator(
        behavioral_schema
    ).validate(probe)


def test_schema_rejects_invalid_method_probe(
    behavioral_schema,
):
    probe = make_method_probe(
        input={
            "method": "render",
            "unexpected": "field",
        }
    )

    with pytest.raises(ValidationError):
        Draft202012Validator(
            behavioral_schema
        ).validate(probe)


def test_schema_rejects_invalid_callable_probe(
    behavioral_schema,
):
    probe = make_callable_probe(
        scope="wrong_scope"
    )

    with pytest.raises(ValidationError):
        Draft202012Validator(
            behavioral_schema
        ).validate(probe)


def test_schema_rejects_unallowlisted_format_probe(
    behavioral_schema,
):
    probe = make_format_probe(
        input={
            "probe_key": "unknown_formatter",
            "method": "format_progress_line",
            "template": "%(label)s %(rate)s",
        }
    )

    with pytest.raises(ValidationError):
        Draft202012Validator(
            behavioral_schema
        ).validate(probe)


# ---------------------------------------------------------
# Identifier and malformed-definition tests
# ---------------------------------------------------------

@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("probe_id", "INVALID ID"),
        ("probe_id", "-invalid"),
        ("probe_type", "unknown type"),
        ("probe_type", "invalid/type"),
    ],
)
def test_rejects_invalid_identifiers(
    probe_repository,
    field,
    value,
):
    result = verify_probe_definition(
        probe_repository,
        make_probe(**{field: value}),
    )

    assert result["status"] == "error"
    assert field in result["observed_behaviour"]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        (
            {"schema_version": "2.0"},
            "Unsupported schema_version",
        ),
        (
            {"unexpected": "field"},
            "Unsupported top-level probe fields",
        ),
        (
            {
                "target": {
                    "module": "../outside",
                    "symbol": "Demo",
                }
            },
            "dotted Python identifier",
        ),
        (
            {
                "target": {
                    "module": "probe_pkg",
                    "symbol": "Demo",
                    "extra": "x",
                }
            },
            "exactly",
        ),
        (
            {"scope": "other_scope"},
            "must use scope",
        ),
        (
            {
                "input": {
                    "keyword": "missing",
                    "kwargs": {},
                }
            },
            "containing input.keyword",
        ),
    ],
)
def test_malformed_definitions_return_error(
    probe_repository,
    changes,
    message,
):
    result = verify_probe_definition(
        probe_repository,
        make_probe(**changes),
    )

    assert result["status"] == "error"
    assert message in result["observed_behaviour"]
    assert result["behavioural_novelty_proven"] is False


def test_non_finite_json_number_returns_error(
    probe_repository,
):
    raw = json.dumps(
        make_probe()
    ).replace(
        '"missing": true',
        '"missing": NaN',
    )

    result = verify_probe_json(
        probe_repository,
        raw,
    )

    assert result["status"] == "error"
    assert "non-finite" in result["observed_behaviour"]