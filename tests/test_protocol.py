import pytest

from onesmcp_embeddings_linux.protocol import (
    COLBERT_DEFAULT_MAX_LENGTH,
    MAX_COLBERT_TEXTS,
    MAX_TEXTS,
    BadRequest,
    openai_models_payload,
    parse_colbert,
    parse_encode,
    parse_openai_embeddings,
    parse_rerank,
    plural_text,
    processor_allowed,
    too_many,
    too_many_colbert,
)


class _Headers(dict):
    def get(self, key, default=None):
        return super().get(key.lower(), default)


def test_too_many_boundary():
    assert too_many(MAX_TEXTS) is None
    refusal = too_many(MAX_TEXTS + 1)
    assert refusal is not None
    assert refusal["code"] == "too_much"


def test_too_many_colbert_boundary():
    assert too_many_colbert(MAX_COLBERT_TEXTS) is None
    refusal = too_many_colbert(MAX_COLBERT_TEXTS + 1)
    assert refusal is not None
    assert refusal["code"] == "too_much"
    assert "мультивектор" in refusal["error"]


def test_parse_colbert_defaults_and_limits():
    texts, batch_size, max_length = parse_colbert(
        {"texts": ["a", "b"]}, max_tokens=8192
    )
    assert (texts, batch_size, max_length) == (["a", "b"], 64, COLBERT_DEFAULT_MAX_LENGTH)

    assert (
        parse_colbert({"texts": ["a"], "max_length": 1024}, max_tokens=8192)[2]
        == 1024
    )
    # Контекст модели меньше умолчания — берём потолок, а не больше него.
    assert parse_colbert({"texts": ["a"]}, max_tokens=256)[2] == 256


@pytest.mark.parametrize("max_length", [0, -1, 8193, True, "512", 1.5])
def test_parse_colbert_rejects_bad_max_length(max_length):
    with pytest.raises(BadRequest):
        parse_colbert(
            {"texts": ["a"], "max_length": max_length}, max_tokens=8192
        )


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


def test_parse_openai_embeddings_string_and_batch():
    texts, encoding = parse_openai_embeddings({"model": "bge-m3", "input": "текст"})
    assert texts == ["текст"]
    assert encoding == "float"

    texts, encoding = parse_openai_embeddings(
        {"input": ["a", "b"], "encoding_format": "base64"}
    )
    assert texts == ["a", "b"]
    assert encoding == "base64"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"input": 1},
        {"input": ["a", 2]},
        {"input": "a", "encoding_format": "blob"},
        {"input": "a", "model": 1},
    ],
)
def test_parse_openai_embeddings_rejects_bad_payload(payload):
    with pytest.raises(BadRequest):
        parse_openai_embeddings(payload)


def test_openai_models_payload_shape():
    payload = openai_models_payload(["a", "b", "a"])
    assert payload["object"] == "list"
    assert [item["id"] for item in payload["data"]] == ["a", "b"]
    assert all(item["object"] == "model" for item in payload["data"])
    assert all(item["owned_by"] == "onesmcp-embeddings" for item in payload["data"])


def test_openai_models_payload_keeps_card_parameters():
    payload = openai_models_payload(
        [
            {"id": "embed", "context_length": 8192, "dimensions": 1024},
            {"id": "embed", "role": "дубликат"},
            "rerank",
        ]
    )

    assert [item["id"] for item in payload["data"]] == ["embed", "rerank"]
    first = payload["data"][0]
    assert first["context_length"] == 8192
    assert first["dimensions"] == 1024
    assert first["object"] == "model"
    assert first["owned_by"] == "onesmcp-embeddings"
    assert first["created"] == payload["data"][1]["created"]


def test_processor_allowed():
    assert processor_allowed(_Headers({"x-onesmcp-compute-processor": "1"})) is True
    assert processor_allowed(_Headers({})) is False


def test_plural_text():
    assert plural_text(1) == "текст"
    assert plural_text(2) == "текста"
    assert plural_text(5) == "текстов"
    assert plural_text(11) == "текстов"
