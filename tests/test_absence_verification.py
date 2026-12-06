import pytest

from specmill.absence_verification import (
    AbsenceVerificationError,
    verify_absence_probe,
    verify_candidate_absences,
    verify_constructor_keyword,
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


class AcceptsAnything:
    def __init__(self, **kwargs):
        raise ValueError("Custom validation failed")
""",
        encoding="utf-8",
    )

    click_package = tmp_path / "src" / "click"
    click_package.mkdir(parents=True)
    (click_package / "__init__.py").write_text("", encoding="utf-8")
    (click_package / "core.py").write_text(
        """
class Group:
    def add_command(self, cmd, name=None):
        return cmd

    def command(self, *args, **kwargs):
        return args, kwargs
""",
        encoding="utf-8",
    )
    (click_package / "termui.py").write_text(
        """
def prompt(text, default=None):
    return default

def confirm(text, default=False):
    return default
""",
        encoding="utf-8",
    )
    (click_package / "_termui_impl.py").write_text(
        """
class ProgressBar:
    def __init__(self, iterable=None, length=0, bar_template="%(label)s %(bar)s", file=None, show_eta=False):
        self.iterable = iterable
        self.length = length
        self.bar_template = bar_template
        self.file = file
        self.show_eta = show_eta

    def format_progress_line(self):
        return self.bar_template % {"label": "", "bar": "", "info": ""}
""",
        encoding="utf-8",
    )

    return tmp_path


def test_detects_unsupported_constructor_keyword(probe_repository):
    result = verify_constructor_keyword(
        probe_repository,
        "probe_pkg",
        "Demo",
        "missing",
        {"missing": True},
    )

    assert result["status"] == "absent_at_constructor_api"
    assert result["scope"] == "constructor_api_only"
    assert result["behavioural_novelty_proven"] is False


def test_detects_accepted_constructor_keyword(probe_repository):
    result = verify_constructor_keyword(
        probe_repository,
        "probe_pkg",
        "Demo",
        "supported",
        {"supported": "value"},
    )

    assert result["status"] == "keyword_accepted"


def test_marks_other_constructor_errors_inconclusive(probe_repository):
    result = verify_constructor_keyword(
        probe_repository,
        "probe_pkg",
        "AcceptsAnything",
        "missing",
        {"missing": True},
    )

    assert result["status"] == "inconclusive"


def test_rejects_import_from_outside_repository(probe_repository):
    result = verify_constructor_keyword(
        probe_repository,
        "json",
        "JSONDecoder",
        "missing",
        {"missing": True},
    )

    assert result["status"] == "wrong_source"


def test_rejects_invalid_repository_path():
    with pytest.raises(AbsenceVerificationError):
        verify_constructor_keyword(
            "C:/path/that/does/not/exist",
            "probe_pkg",
            "Demo",
            "missing",
            {"missing": True},
        )


def test_rejects_invalid_keyword(probe_repository):
    with pytest.raises(AbsenceVerificationError):
        verify_constructor_keyword(
            probe_repository,
            "probe_pkg",
            "Demo",
            "not-valid",
            {"not-valid": True},
        )


def test_rejects_missing_keyword_argument(probe_repository):
    with pytest.raises(AbsenceVerificationError):
        verify_constructor_keyword(
            probe_repository,
            "probe_pkg",
            "Demo",
            "missing",
            {"other": True},
        )


def test_rejects_invalid_timeout(probe_repository):
    with pytest.raises(AbsenceVerificationError):
        verify_constructor_keyword(
            probe_repository,
            "probe_pkg",
            "Demo",
            "missing",
            {"missing": True},
            timeout_seconds=0,
        )


def test_batch_verification_records_results(probe_repository):
    result = verify_candidate_absences(
        probe_repository,
        [
            {
                "id": "TEST-001",
                "module": "probe_pkg",
                "symbol": "Demo",
                "keyword": "missing",
                "kwargs": {"missing": True},
            },
            {
                "id": "TEST-002",
                "module": "probe_pkg",
                "symbol": "Demo",
                "keyword": "supported",
                "kwargs": {"supported": "value"},
            },
        ],
    )

    assert result["summary"]["total_probes"] == 2
    assert result["summary"]["absent_at_constructor_api"] == 1
    assert result["summary"]["keyword_accepted"] == 1
    assert result["behavioural_novelty_claim"] is False


def test_rejects_malformed_batch_probe(probe_repository):
    with pytest.raises(AbsenceVerificationError):
        verify_candidate_absences(
            probe_repository,
            [{"id": "TEST-001"}],
        )



def test_detects_absent_method_signature_parameter(probe_repository):
    result = verify_absence_probe(
        probe_repository,
        {
            "probe_type": "method_signature_parameter",
            "module": "click.core",
            "symbol": "Group",
            "method": "add_command",
            "parameter": "aliases",
        },
    )

    assert result["status"] == "absent_parameter"
    assert result["scope"] == "method_signature_only"
    assert result["method"] == "add_command"
    assert result["parameter"] == "aliases"
    assert result["behavioural_novelty_proven"] is False


def test_detects_absent_callable_signature_parameter(probe_repository):
    result = verify_absence_probe(
        probe_repository,
        {
            "probe_type": "callable_signature_parameter",
            "module": "click.termui",
            "symbol": "prompt",
            "parameter": "max_attempts",
        },
    )

    assert result["status"] == "absent_parameter"
    assert result["scope"] == "callable_signature_only"


def test_marks_variadic_method_signature_inconclusive(probe_repository):
    result = verify_absence_probe(
        probe_repository,
        {
            "probe_type": "method_signature_parameter",
            "module": "click.core",
            "symbol": "Group",
            "method": "command",
            "parameter": "aliases",
        },
    )

    assert result["status"] == "inconclusive_variadic_kwargs"
    assert result["scope"] == "method_signature_only"


def test_allowlisted_progress_bar_template_probe_detects_missing_rate(probe_repository):
    result = verify_absence_probe(
        probe_repository,
        {
            "probe_type": "format_template_token",
            "probe_key": "click_progress_bar_rate",
            "module": "click._termui_impl",
            "symbol": "ProgressBar",
            "method": "format_progress_line",
            "template": "%(label)s %(rate)s",
        },
    )

    assert result["status"] == "absent_template_token"
    assert result["scope"] == "allowlisted_formatter_token"
    assert result["missing_token"] == "rate"
    assert result["behavioural_novelty_proven"] is False


def test_rejects_unapproved_format_template_probe(probe_repository):
    with pytest.raises(AbsenceVerificationError, match="allowlist"):
        verify_absence_probe(
            probe_repository,
            {
                "probe_type": "format_template_token",
                "probe_key": "arbitrary_python_code",
                "module": "click._termui_impl",
                "symbol": "ProgressBar",
                "method": "format_progress_line",
                "template": "%(label)s %(rate)s",
            },
        )


def test_mixed_probe_batch_records_type_specific_absence(probe_repository):
    result = verify_candidate_absences(
        probe_repository,
        [
            {
                "id": "MIXED-P001",
                "probe_type": "method_signature_parameter",
                "module": "click.core",
                "symbol": "Group",
                "method": "add_command",
                "parameter": "aliases",
            },
            {
                "id": "MIXED-P002",
                "probe_type": "callable_signature_parameter",
                "module": "click.termui",
                "symbol": "prompt",
                "parameter": "max_attempts",
            },
            {
                "id": "MIXED-P003",
                "probe_type": "format_template_token",
                "probe_key": "click_progress_bar_rate",
                "module": "click._termui_impl",
                "symbol": "ProgressBar",
                "method": "format_progress_line",
                "template": "%(label)s %(rate)s",
            },
        ],
    )

    assert result["summary"]["total_probes"] == 3
    assert result["summary"]["absent_parameter"] == 2
    assert result["summary"]["absent_template_token"] == 1
    assert result["summary"]["inconclusive"] == 0
    assert all(item["return_code"] == 0 for item in result["results"])
