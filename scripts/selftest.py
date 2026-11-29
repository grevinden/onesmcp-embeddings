# -*- coding: utf-8 -*-
"""Проверка протокола: ошибки, старая и пакетная форма /rerank, gzip."""
from __future__ import annotations

import argparse
import gzip
import json
import sys
import urllib.error
import urllib.request


def request(base: str, path: str, obj: object, *, gzipped: bool = False) -> None:
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if gzipped:
        data = gzip.compress(data)
        headers["Content-Encoding"] = "gzip"
    req = urllib.request.Request(base + path, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            print(path, response.status, response.read().decode("utf-8")[:300])
    except urllib.error.HTTPError as error:
        print(path, error.code, error.read().decode("utf-8")[:300])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:60174")
    args = parser.parse_args()
    request(args.url, "/rerank", {"query": "q", "candidates": [["a", "text"]]})
    request(
        args.url,
        "/rerank",
        {
            "groups": [
                {"query": "q", "candidates": [["a", "text"]]},
                {"query": "q2", "candidates": [["b", "text2"]]},
            ]
        },
        gzipped=True,
    )
    request(args.url, "/encode", {"texts": ["x"] * 2049})
    request(args.url, "/encode", {"texts": "not a list"})
    request(args.url, "/rerank", {"query": "q", "candidates": [["a", "x"]] * 2049})
    request(args.url, "/encode", {"texts": ["x" * 9_000_000]})


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
