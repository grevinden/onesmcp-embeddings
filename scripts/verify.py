# -*- coding: utf-8 -*-
"""Сверка ответов своей службы с эталоном live 60174."""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path


def post(url: str, payload: dict) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=600) as response:
        return json.load(response)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:60174")
    default_reference = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "hybrid_reference.json"
    parser.add_argument(
        "--reference",
        default=str(default_reference),
    )
    args = parser.parse_args()

    reference = json.load(open(args.reference, encoding="utf-8"))["vectors"]
    texts = ["Справка. Как работает подключение к серверу", "Настройка Режим работы. Адрес сервера"]
    hybrid = post(args.url + "/encode_hybrid", {"texts": texts, "batch_size": 8, "bulk": False})
    dense = post(args.url + "/encode", {"texts": texts, "batch_size": 8, "bulk": False})
    with urllib.request.urlopen(args.url + "/stats", timeout=10) as response:
        stats = json.load(response)
    print("stats:", json.dumps(stats, ensure_ascii=False))
    for index, (ours, theirs) in enumerate(zip(hybrid["vectors"], reference)):
        diff = max(abs(a - b) for a, b in zip(ours["dense"], theirs["dense"]))
        ids_equal = ours["sparse_indices"] == theirs["sparse_indices"]
        values_equal = ours["sparse_values"] == theirs["sparse_values"]
        dense_equal = dense["vectors"][index] == theirs["dense"]
        print(
            f"{index}: dense maxdiff={diff}, dense exact={dense_equal}, "
            f"sparse ids={ids_equal}, sparse values={values_equal}"
        )


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
