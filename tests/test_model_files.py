from fnmatch import fnmatch

from onesmcp_embeddings_linux.model_files import snapshot_kwargs


def _matches(path: str, patterns: list[str]) -> bool:
    return any(fnmatch(path, pattern) for pattern in patterns)


def test_bge_m3_downloads_only_files_needed_by_flagembedding():
    filters = snapshot_kwargs("BAAI/bge-m3")

    for path in (
        "config.json",
        "tokenizer.json",
        "sentencepiece.bpe.model",
        "pytorch_model.bin",
        "colbert_linear.pt",
        "sparse_linear.pt",
        "1_Pooling/config.json",
    ):
        assert _matches(path, filters["allow_patterns"]), path
    assert _matches("onnx/model.onnx_data", filters["ignore_patterns"])
    assert _matches("imgs/mkqa.jpg", filters["ignore_patterns"])


def test_reranker_downloads_only_model_and_tokenizer():
    filters = snapshot_kwargs("BAAI/bge-reranker-v2-m3")

    for path in ("config.json", "tokenizer.json", "model.safetensors"):
        assert _matches(path, filters["allow_patterns"]), path
    assert _matches("assets/BEIR-bge-en-v1.5.png", filters["ignore_patterns"])


def test_unknown_repo_keeps_default_behavior():
    assert snapshot_kwargs("some/other-model") == {}
