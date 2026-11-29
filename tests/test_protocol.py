import pytest

from onesmcp_embeddings_linux.protocol import (
    MAX_TEXTS,
    BadRequest,
    parse_encode,
    parse_rerank,
    plural_text,
    processor_allowed,
    too_many,
)


class _Headers(dict):
    def get(self, key, default=None):
        return super().get(key.lower(), default)


def test_too_many_boundary():
    assert too_many(MAX_TEXTS) is None
    refusal = too_many(MAX_TEXTS + 1)
    assert refusal is not None
    assert refusal["code"] == "too_much"


def test_parse_encode_defaults():
    texts, batch_size, bulk = parse_encode({"texts": ["a", "b"]})
    assert texts == ["a", "b"]
    assert batch_size == 64
    assert bulk is True


@pytest.mark.parametrize(
    "payload",
    [
        None,
        {},
        {"texts": "not a list"},
        {"texts": [1]},
        {"texts": ["a"], "batch_size": 0},
        {"texts": ["a"], "bulk": "yes"},
    ],
)
def test_parse_encode_rejects_bad_payload(payload):
    with pytest.raises(BadRequest):
        parse_encode(payload)


def test_parse_rerank_both_forms():
    old, batched_old = parse_rerank({"query": "q", "candidates": [["id", "text"]]})
    assert batched_old is False
    assert old[0].candidates == [("id", "text")]

    groups, batched = parse_rerank(
        {"groups": [{"query": "q", "candidates": [["id", "text"]]}]}
    )
    assert batched is True
    assert len(groups) == 1


def test_processor_allowed():
    assert processor_allowed(_Headers({"x-onesmcp-compute-processor": "1"})) is True
    assert processor_allowed(_Headers({})) is False


def test_plural_text():
    assert plural_text(1) == "текст"
    assert plural_text(2) == "текста"
    assert plural_text(5) == "текстов"
    assert plural_text(11) == "текстов"
