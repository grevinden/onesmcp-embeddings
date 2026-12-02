# -*- coding: utf-8 -*-
"""Необязательная предварительная загрузка моделей в кэш Hugging Face.

Служба умеет скачивать модели сама при старте, эта команда нужна только чтобы
сделать это заранее и увидеть прогресс в терминале.
"""
from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence

DEFAULT_REPOS = ("BAAI/bge-m3", "BAAI/bge-reranker-v2-m3")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--hf-home",
        default=os.environ.get("HF_HOME"),
        help="каталог кэша Hugging Face (по умолчанию ~/.cache/huggingface)",
    )
    parser.add_argument(
        "--repo",
        action="append",
        default=None,
        help=(
            "какую модель скачать; можно указать несколько раз, "
            "по умолчанию обе"
        ),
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

    failed: list[str] = []
    for repo in repos:
        cache = os.environ.get("HF_HOME", "~/.cache/huggingface")
        filters = snapshot_kwargs(repo)
        try:
            path = snapshot_download(repo_id=repo, local_files_only=True, **filters)
        except Exception:
            print(f"скачиваю {repo} в кэш {cache}", flush=True)
            try:
                path = snapshot_download(repo_id=repo, **filters)
            except Exception as error:
                print(f"не удалось скачать {repo}: {error}", file=sys.stderr, flush=True)
                failed.append(repo)
                continue
        else:
            print(f"{repo} уже есть в кэше {cache}", flush=True)
        print(f"  готово: {path}", flush=True)
    if failed:
        # Частичный успех — всё равно ошибка: вызывающий скрипт должен узнать.
        print("не подготовлены: " + ", ".join(failed), file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
