import pytest

from specmill.absence_verification import (
    AbsenceVerificationError,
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
