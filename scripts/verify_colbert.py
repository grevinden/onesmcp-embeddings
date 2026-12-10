# -*- coding: utf-8 -*-
"""Живая проверка ``POST /encode_colbert`` на запущенной службе.

Проверяет не форму ответа заглушки, а поведение настоящей модели:
три представления на месте, токен-векторы единичной длины, а late
interaction ставит релевантный пассаж выше нерелевантного.

Запуск::

    python scripts/verify_colbert.py --url http://127.0.0.1:60175

Код возврата 1 — проверка не прошла; сообщения печатаются по-русски.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import urllib.error
import urllib.request

QUERY = "ошибка проведения документа в 1С"
RELEVANT = (
    "При проведении документа выявлена ошибка: не заполнен склад. "
    "Проверьте реквизиты и повторите проведение."
)
IRRELEVANT = "Сегодня в офисе отключили кофеварку, поэтому перерыв перенесли на час позже."


def post(url: str, payload: dict, timeout: int = 600) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def colbert_score(query: dict, document: dict) -> float:
    return sum(
        max(sum(a * b for a, b in zip(q_token, d_token)) for d_token in document["colbert"])
        for q_token in query["colbert"]
    )


def dense_score(query: dict, document: dict) -> float:
    return sum(a * b for a, b in zip(query["dense"], document["dense"]))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:60174")
    args = parser.parse_args()

    failures: list[str] = []

    def check(condition: bool, message: str) -> None:
        print(("ok   " if condition else "FAIL ") + message)
        if not condition:
            failures.append(message)

    body = post(
        args.url + "/encode_colbert",
        {"texts": [QUERY, RELEVANT, IRRELEVANT], "max_length": 512},
    )
    vectors = body["vectors"]
    check(body["max_length"] == 512, f"max_length в ответе = {body['max_length']}")
    check(len(vectors) == 3, f"векторов в ответе: {len(vectors)}")
    query, relevant, irrelevant = vectors

    for name, vector in (("запрос", query), ("пассаж", relevant), ("шум", irrelevant)):
        check(len(vector["dense"]) == 1024, f"{name}: dense = {len(vector['dense'])}")
        check(
            len(vector["sparse_indices"]) == len(vector["sparse_values"]),
            f"{name}: sparse пары = {len(vector['sparse_indices'])}",
        )
        check(
            len(vector["colbert"]) > 0 and len(vector["colbert"][0]) == 1024,
            f"{name}: токен-векторы = {len(vector['colbert'])} × "
            f"{len(vector['colbert'][0]) if vector['colbert'] else 0}",
        )
        norms = [math.sqrt(sum(x * x for x in token)) for token in vector["colbert"]]
        check(
            all(abs(norm - 1.0) < 1e-3 for norm in norms),
            f"{name}: нормы токен-векторов в [0.999, 1.001]",
        )

    query_colbert = colbert_score(query, relevant)
    noise_colbert = colbert_score(query, irrelevant)
    query_dense = dense_score(query, relevant)
    noise_dense = dense_score(query, irrelevant)
    print(f"     colbert: релевантный {query_colbert:.3f} > шум {noise_colbert:.3f}")
    print(f"     dense:   релевантный {query_dense:.4f} > шум {noise_dense:.4f}")
    check(query_colbert > noise_colbert, "ColBERT ставит релевантный пассаж выше шума")
    check(query_dense > noise_dense, "dense ставит релевантный пассаж выше шума")

    try:
        post(args.url + "/encode_colbert", {"texts": ["a"], "max_length": 8193})
    except urllib.error.HTTPError as error:
        payload = json.load(error)
        check(
            error.code == 400 and payload.get("error") == "плохой JSON-запрос",
            f"max_length сверх контекста: HTTP {error.code} {payload.get('error')}",
        )
    else:
        check(False, "max_length сверх контекста должен быть отвергнут")

    print("итог:", "все проверки прошли" if not failures else f"провалов {len(failures)}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        raise SystemExit(main())
    except (urllib.error.URLError, OSError) as error:
        print(f"служба недоступна: {error}")
        raise SystemExit(1) from error
