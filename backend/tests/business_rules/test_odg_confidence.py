"""ATC-19 [FR5.1]: dependency confidence scoring decision table (name, type, schema, method)."""

import pytest

from app.services.odg.inference import ConsumerField, ProducerField, score_pair

MIN_CONFIDENCE = 0.5


def _producer(method: str, path: str, name: str, type_: str, **facts) -> ProducerField:
    return ProducerField(
        op_key=f"{method} {path}", method=method, path=path, field=name, name=name,
        type=type_, **facts,
    )


def _consumer(name: str, type_: str, location: str = "path", **facts) -> ConsumerField:
    return ConsumerField(
        op_key="GET /consumer/{x}", name=name, location=location, type=type_, **facts
    )


@pytest.mark.fr("FR5.1")
@pytest.mark.parametrize(
    ("producer", "consumer", "expected"),
    [
        pytest.param(_producer("POST", "/orders", "orderId", "integer"),
                     _consumer("orderId", "integer"), 1.0, id="exact_post_1.0"),
        pytest.param(_producer("GET", "/orders", "orderId", "integer"),
                     _consumer("orderId", "integer"), 0.9, id="exact_get_0.9"),
        pytest.param(_producer("PUT", "/orders", "orderId", "integer"),
                     _consumer("orderId", "integer"), 0.8, id="exact_put_0.8"),
        pytest.param(_producer("POST", "/books", "id", "integer"),
                     _consumer("bookId", "integer"), 0.9, id="resource_match_0.9"),
        pytest.param(_producer("POST", "/books", "id", "integer", format="int64"),
                     _consumer("bookId", "integer", format="int64"), 0.95,
                     id="resource_match_format_bonus_0.95"),
        pytest.param(_producer("POST", "/orders", "orderId", "integer", format="int64"),
                     _consumer("orderId", "integer", format="int64"), 1.0,
                     id="exact_format_bonus_capped_1.0"),
        pytest.param(_producer("POST", "/items", "price", "integer"),
                     _consumer("price", "number", location="body"), 1.0,
                     id="integer_number_compatible"),
        pytest.param(_producer("POST", "/inventory", "warehouseShelfBinSlotCode", "string"),
                     _consumer("warehouseShelfBinSlotCodeRef", "string", location="query"), 0.5,
                     id="partial_overlap_boundary_0.5_kept"),
        pytest.param(_producer("GET", "/inventory", "warehouseShelfBinSlotCode", "string"),
                     _consumer("warehouseShelfBinSlotCodeRef", "string", location="query"), None,
                     id="partial_overlap_get_0.45_dropped"),
        pytest.param(_producer("POST", "/orders", "title", "string"),
                     _consumer("bookTitle", "string", location="body"), None,
                     id="partial_overlap_below_threshold"),
        pytest.param(_producer("POST", "/books", "id", "string"),
                     _consumer("bookId", "integer"), None, id="type_mismatch_no_edge"),
        pytest.param(_producer("POST", "/books", "author", "string"),
                     _consumer("owner", "string", location="body"), None,
                     id="unrelated_names_no_edge"),
        pytest.param(_producer("POST", "/books", "id", None),
                     _consumer("bookId", "integer"), None, id="missing_type_no_edge"),
    ],
)
def test_ATC_19_confidence_scoring_decision_table(
    producer: ProducerField, consumer: ConsumerField, expected: float | None
) -> None:
    match = score_pair(producer, consumer, MIN_CONFIDENCE)
    if expected is None:
        assert match is None
        return
    assert match is not None
    assert match.confidence == pytest.approx(expected)
    assert MIN_CONFIDENCE <= match.confidence <= 1.0
    # FR5.2: the reason names the consumer field, the producer field and the method.
    assert consumer.name in match.reason
    assert f"{producer.op_key}.{producer.field}" in match.reason
    assert f"method {producer.method}" in match.reason
