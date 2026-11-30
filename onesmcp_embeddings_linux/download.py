# -*- coding: utf-8 -*-
"""Необязательная предварительная загрузка моделей в кэш Hugging Face.

Служба умеет скачивать модели сама при старте, эта команда нужна только чтобы
сделать это заранее и увидеть прогресс в терминале.
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import Sequence

DEFAULT_REPOS = ("BAAI/bge-m3", "BAAI/bge-reranker-v2-m3")


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--hf-home",
        default=os.environ.get("HF_HOME"),
        help="каталог кэша Hugging Face (по умолчанию ~/.cache/huggingface)",
    )
    parser.add_argument(
        "--repo",
        action="append",
        choices=list(DEFAULT_REPOS),
        default=None,
        help="какую модель скачать; по умолчанию обе",
    )
    parser.add_argument(
        "--only-embedder",
        action="store_true",
        help="скачать только BAAI/bge-m3",
    )
    args = parser.parse_args(argv)

    if args.hf_home:
        os.environ["HF_HOME"] = args.hf_home

    repos = list(DEFAULT_REPOS) if args.repo is None else list(args.repo)
    if args.only_embedder:
        repos = [repo for repo in repos if repo == DEFAULT_REPOS[0]]

    from huggingface_hub import snapshot_download

    from .model_files import snapshot_kwargs

    for repo in repos:
        cache = os.environ.get("HF_HOME", "~/.cache/huggingface")
        filters = snapshot_kwargs(repo)
        try:
            path = snapshot_download(repo_id=repo, local_files_only=True, **filters)
        except Exception:
            print(f"скачиваю {repo} в кэш {cache}", flush=True)
            path = snapshot_download(repo_id=repo, **filters)
        else:
            print(f"{repo} уже есть в кэше {cache}", flush=True)
        print(f"  готово: {path}", flush=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
