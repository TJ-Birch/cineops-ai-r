import logging

from cineops.observability import SensitiveDataFilter, correlation_id, safe_attributes


def test_sensitive_values_are_redacted() -> None:
    record = logging.LogRecord(
        "cineops",
        logging.INFO,
        __file__,
        1,
        "authorization: BearerSecret password=hunter2",
        (),
        None,
    )
    assert SensitiveDataFilter().filter(record)
    assert "BearerSecret" not in record.getMessage()
    assert "hunter2" not in record.getMessage()


def test_metric_attributes_have_bounded_cardinality() -> None:
    attributes = safe_attributes(
        {
            "operation": "/api/projects/{id}",
            "status": "200",
            "project_id": 123,
            "filename": "secret.pdf",
        }
    )
    assert attributes == {"operation": "/api/projects/{id}", "status": "200"}


def test_correlation_ids_are_validated() -> None:
    assert correlation_id("request-1234") == "request-1234"
    assert len(correlation_id("bad id with spaces")) == 32
