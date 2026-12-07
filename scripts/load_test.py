"""Живая нагрузочная проверка службы эмбеддингов.

Проверяет границы протокола на настоящей службе: контекст, количество
текстов, тело запроса, реранкер, занятость и параллельные запросы. Подмен и
фиктивных серверов нет.

Адрес и учётные данные берутся только из окружения:

    ONESMCP_TEST_TARGET=https://user:password@edge.example.com[/prefix]
    ONESMCP_TEST_USERNAME / ONESMCP_TEST_PASSWORD  — сильнее userinfo из URL
    ONESMCP_TEST_CA_BUNDLE                         — PEM своего CA
    ONESMCP_TEST_TLS_VERIFY=0                      — отключить проверку TLS
    ONESMCP_TEST_TIMEOUT=1800                      — таймаут одного запроса, с
    ONESMCP_TEST_SKIP_BODY=1                       — не гонять тела по 8 МиБ
    ONESMCP_TEST_SKIP_HEAVY=1                      — не гонять батчи по 2048

Запуск:

    uv run python scripts/load_test.py
"""
from __future__ import annotations

import base64
import gzip
import http.client
import json
import os
import ssl
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

TARGET = os.environ.get("ONESMCP_TEST_TARGET", "").strip()
USERNAME = os.environ.get("ONESMCP_TEST_USERNAME", "")
PASSWORD = os.environ.get("ONESMCP_TEST_PASSWORD", "")
CA_BUNDLE = os.environ.get("ONESMCP_TEST_CA_BUNDLE", "")
VERIFY_TLS = os.environ.get("ONESMCP_TEST_TLS_VERIFY", "1").strip().lower() not in {
    "0",
    "false",
    "no",
    "off",
}
TIMEOUT = float(os.environ.get("ONESMCP_TEST_TIMEOUT", "1800"))
SKIP_BODY = os.environ.get("ONESMCP_TEST_SKIP_BODY", "").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
SKIP_HEAVY = os.environ.get("ONESMCP_TEST_SKIP_HEAVY", "").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}

if not TARGET:
    print("ONESMCP_TEST_TARGET не задан", file=sys.stderr)
    raise SystemExit(2)

SPLIT = urllib.parse.urlsplit(TARGET)
HOST = SPLIT.hostname or ""
PORT = SPLIT.port or (443 if SPLIT.scheme == "https" else 80)
PREFIX = SPLIT.path.rstrip("/")
URL_USER = urllib.parse.unquote(SPLIT.username or "")
URL_PASSWORD = urllib.parse.unquote(SPLIT.password or "")
USERNAME = USERNAME or URL_USER
PASSWORD = PASSWORD or URL_PASSWORD
AUTH = ""
if USERNAME or PASSWORD:
    raw = f"{USERNAME}:{PASSWORD}".encode()
    AUTH = "Basic " + base64.b64encode(raw).decode("ascii")


def _tls_context() -> ssl.SSLContext | None:
    if SPLIT.scheme != "https":
        return None
    if not VERIFY_TLS:
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        return context
    return ssl.create_default_context(cafile=CA_BUNDLE or None)


CONTEXT = _tls_context()


@dataclass
class Reply:
    status: int
    headers: dict[str, str]
    body: bytes
    elapsed: float
    json: Any = None
    error: str | None = None

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", "replace")

    def summary(self, limit: int = 240) -> str:
        body = self.text
        if len(body) > limit:
            body = body[:limit] + "..."
        return f"{self.status} {self.elapsed:.3f}s {len(self.body)}B {body}"


def request(
    method: str,
    path: str,
    payload: bytes | None = None,
    headers: dict[str, str] | None = None,
    *,
    chunked: bool = False,
) -> Reply:
    cls = http.client.HTTPSConnection if SPLIT.scheme == "https" else http.client.HTTPConnection
    conn = cls(HOST, PORT, timeout=TIMEOUT, context=CONTEXT) if CONTEXT else cls(
        HOST, PORT, timeout=TIMEOUT
    )
    head = {"Accept": "application/json"}
    if AUTH:
        head["Authorization"] = AUTH
    if headers:
        head.update(headers)
    started = time.monotonic()
    try:
        if chunked:
            head["Transfer-Encoding"] = "chunked"
            conn.putrequest(method, PREFIX + path)
            for key, value in head.items():
                conn.putheader(key, value)
            conn.endheaders()
            assert payload is not None
            for start in range(0, len(payload), 65536):
                chunk = payload[start : start + 65536]
                conn.send(f"{len(chunk):X}\r\n".encode() + chunk + b"\r\n")
            conn.send(b"0\r\n\r\n")
        else:
            if payload is not None:
                head.setdefault("Content-Type", "application/json")
                head["Content-Length"] = str(len(payload))
            conn.request(method, PREFIX + path, body=payload, headers=head)
        response = conn.getresponse()
        body = response.read()
        reply = Reply(response.status, dict(response.getheaders()), body, time.monotonic() - started)
        try:
            reply.json = json.loads(body.decode("utf-8")) if body else None
        except Exception as error:  # noqa: BLE001
            reply.error = f"json: {type(error).__name__}: {error}"
        return reply
    except Exception as error:  # noqa: BLE001
        return Reply(0, {}, b"", time.monotonic() - started, error=f"{type(error).__name__}: {error}")
    finally:
        conn.close()


def get(path: str) -> Reply:
    return request("GET", path)


def post(path: str, obj: Any, **kwargs: Any) -> Reply:
    return request("POST", path, json.dumps(obj, ensure_ascii=False).encode(), **kwargs)


def words(count: int) -> str:
    return ("слово " * count).strip()


CHECKS: list[bool] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append(ok)
    mark = "OK  " if ok else "FAIL"
    print(f"[{mark}] {name}" + (f" — {detail}" if detail else ""), flush=True)


def expect(name: str, reply: Reply, *, status: int = 200, code: str | None = None) -> None:
    body = reply.json if isinstance(reply.json, dict) else {}
    ok = reply.status == status and (code is None or body.get("code") == code)
    check(name, ok, reply.summary() if not ok else f"{reply.elapsed:.3f}s")


def main() -> int:
    print(
        f"target={SPLIT.scheme}://{HOST}:{PORT}{PREFIX} user={USERNAME or '-'} "
        f"timeout={TIMEOUT:.0f}s",
        flush=True,
    )

    stats = get("/stats")
    expect("/stats", stats)
    if isinstance(stats.json, dict):
        params = stats.json.get("model_parameters") or {}
        print(
            f"  version={stats.json.get('version')} device={stats.json.get('device')} "
            f"loaded={stats.json.get('model_loaded')} context={params.get('context_length')}",
            flush=True,
        )
    expect("/v1/models", get("/v1/models"))

    # --- контекст ---------------------------------------------------------
    print("\n== контекст ==", flush=True)
    for count in (8192, 8193, 8194, 16384, 100000):
        reply = post("/v1/embeddings", {"input": words(count), "model": "bge-m3"})
        body = reply.json if isinstance(reply.json, dict) else {}
        tokens = (body.get("usage") or {}).get("prompt_tokens")
        check(
            f"контекст {count} токенов",
            reply.status == 200 and tokens == count and len(body.get("data", [])) == 1,
            f"usage={tokens} {reply.elapsed:.3f}s",
        )

    # --- пустой батч ------------------------------------------------------
    print("\n== пустой батч ==", flush=True)
    for path, payload in (
        ("/encode", {"texts": []}),
        ("/encode_hybrid", {"texts": []}),
        ("/v1/embeddings", {"input": [], "model": "bge-m3"}),
    ):
        reply = post(path, payload)
        body = reply.json if isinstance(reply.json, dict) else {}
        ok = reply.status == 200 and (
            body.get("vectors") == [] or body.get("data") == []
        )
        check(f"{path} с пустым списком", ok, reply.summary())

    # --- количество текстов ----------------------------------------------
    print("\n== количество текстов ==", flush=True)
    expect("/encode 64 текста", post("/encode", {"texts": ["текст"] * 64}))
    expect(
        "/encode_hybrid 8 текстов",
        post("/encode_hybrid", {"texts": ["гибрид"] * 8}),
    )
    for label, value in (("0", 0), ("-1", -1), ("true", True)):
        expect(f"batch_size={label}", post("/encode", {"texts": ["т"], "batch_size": value}), status=400)
    expect(
        "batch_size=100000 при одном тексте",
        post("/encode", {"texts": ["т"], "batch_size": 100000}),
    )

    if not SKIP_HEAVY:
        reply = post("/encode", {"texts": ["текст"] * 2048, "batch_size": 128})
        body = reply.json if isinstance(reply.json, dict) else {}
        check(
            "/encode 2048 текстов",
            reply.status == 200 and len(body.get("vectors", [])) == 2048,
            f"{reply.elapsed:.3f}s {len(reply.body)}B",
        )
        reply = post("/v1/embeddings", {"input": ["текст"] * 2048, "model": "bge-m3"})
        body = reply.json if isinstance(reply.json, dict) else {}
        check(
            "/v1/embeddings 2048 текстов",
            reply.status == 200 and len(body.get("data", [])) == 2048,
            f"{reply.elapsed:.3f}s {len(reply.body)}B",
        )
        expect(
            "/encode 2049 текстов",
            post("/encode", {"texts": ["т"] * 2049}),
            status=400,
            code="too_much",
        )
        expect(
            "/encode_hybrid 2049 текстов",
            post("/encode_hybrid", {"texts": ["т"] * 2049}),
            status=400,
            code="too_much",
        )
        expect(
            "/v1/embeddings 2049 текстов",
            post("/v1/embeddings", {"input": ["т"] * 2049, "model": "bge-m3"}),
            status=400,
        )

        reply = post("/encode", {"texts": [words(8192)] * 4, "batch_size": 1})
        body = reply.json if isinstance(reply.json, dict) else {}
        check(
            "4 текста по 8192 токена",
            reply.status == 200 and len(body.get("vectors", [])) == 4,
            f"{reply.elapsed:.3f}s",
        )

    # --- реранкер ---------------------------------------------------------
    print("\n== реранкер ==", flush=True)
    expect(
        "/rerank 2 кандидата",
        post("/rerank", {"query": "q", "candidates": [["a", "TLS"], ["b", "GPU"]]}),
    )
    expect(
        "/rerank пустые кандидаты",
        post("/rerank", {"query": "q", "candidates": []}),
    )
    expect(
        "/rerank пустые группы",
        post("/rerank", {"groups": []}),
    )
    expect(
        "/rerank длинный кандидат",
        post("/rerank", {"query": "q", "candidates": [["long", words(20000)]]}),
    )
    expect(
        "/rerank длинный запрос",
        post("/rerank", {"query": words(20000), "candidates": [["a", "b"]]}),
    )
    if not SKIP_HEAVY:
        pairs = [[str(index), "короткий кандидат"] for index in range(2048)]
        expect(
            "/rerank 2048 кандидатов",
            post("/rerank", {"query": "q", "candidates": pairs}),
        )
        expect(
            "/rerank 2049 кандидатов",
            post("/rerank", {"query": "q", "candidates": pairs + [["x", "лишний"]]}),
            status=400,
            code="too_much",
        )
        groups = [
            {"query": "q", "candidates": [[str(index), "short"] for index in range(32)]}
            for _ in range(64)
        ]
        reply = post("/rerank", {"groups": groups})
        body = reply.json if isinstance(reply.json, dict) else {}
        check(
            "/rerank 64 группы × 32",
            reply.status == 200 and len(body.get("scores", [])) == 64,
            f"{reply.elapsed:.3f}s",
        )

    # --- тело запроса -----------------------------------------------------
    if not SKIP_BODY:
        print("\n== тело запроса ==", flush=True)
        limit = 8 * 1024 * 1024
        overhead = len(json.dumps({"texts": [""]}).encode())
        for label, size in (("ровно 8 МиБ", limit), ("8 МиБ + 1", limit + 1)):
            raw = json.dumps({"texts": ["a" * (size - overhead)]}).encode()
            reply = request("POST", "/encode", raw)
            check(label, len(raw) == size and (
                reply.status == 200 if size == limit else
                reply.status == 400 and (reply.json or {}).get("code") == "too_much"
            ), f"{len(raw)}B {reply.summary(120)}")

        plain = json.dumps({"query": "q", "candidates": [["a", "b" * (limit + 100)]]}).encode()
        reply = request(
            "POST",
            "/rerank",
            gzip.compress(plain, 6),
            {"Content-Encoding": "gzip"},
        )
        check(
            "gzip-бомба",
            reply.status == 400 and (reply.json or {}).get("code") == "too_much",
            reply.summary(160),
        )
        reply = request(
            "POST",
            "/encode",
            gzip.compress(json.dumps({"texts": ["x"]}).encode()),
            {"Content-Encoding": "gzip"},
        )
        check("gzip на /encode", reply.status == 400, reply.summary(160))
        reply = request("POST", "/encode", b"not-gzip", {"Content-Encoding": "gzip"})
        check("битый gzip /encode", reply.status == 400, reply.summary(160))

        reply = request("POST", "/encode", json.dumps({"texts": ["chunked"]}).encode(), chunked=True)
        check("chunked малый", reply.status == 200, reply.summary(160))
        reply = request(
            "POST",
            "/encode",
            json.dumps({"texts": ["a" * (limit + 64)]}).encode(),
            chunked=True,
        )
        check(
            "chunked больше 8 МиБ",
            reply.status == 400 and (reply.json or {}).get("code") == "too_much",
            reply.summary(160),
        )

    # --- занятость --------------------------------------------------------
    if not SKIP_HEAVY:
        print("\n== занятость ==", flush=True)
        with ThreadPoolExecutor(max_workers=1) as pool:
            holder = pool.submit(
                post, "/encode", {"texts": ["x"] * 2048, "batch_size": 128}
            )
            saw_busy = False
            for _ in range(100):
                time.sleep(0.1)
                current = get("/stats")
                if isinstance(current.json, dict) and current.json.get("busy_with"):
                    saw_busy = True
                    break
            replies: list[Reply] = []
            if saw_busy:
                with ThreadPoolExecutor(max_workers=5) as workers:
                    replies = list(
                        workers.map(
                            lambda _: post(
                                "/encode", {"texts": ["y"] * 128, "bulk": False}
                            ),
                            range(5),
                        )
                    )
            held = holder.result()

        check("bulk 2048 завершился", held.status == 200, held.summary(120))
        busy = [
            (reply.status, reply.headers.get("Retry-After"), (reply.json or {}).get("code"))
            for reply in replies
        ]
        check(
            "занятость ждёт в очереди и отвечает 200",
            saw_busy and bool(replies) and all(status == 200 for status, _, _ in busy),
            f"busy_with={saw_busy} ответы={busy}",
        )

        def short(index: int) -> int:
            return post("/encode", {"texts": [f"параллельный {index}"], "bulk": False}).status

        with ThreadPoolExecutor(max_workers=16) as pool:
            statuses = list(pool.map(short, range(16)))
        check(
            "16 параллельных коротких",
            all(status == 200 for status in statuses),
            str(statuses),
        )

    # --- ошибки -----------------------------------------------------------
    print("\n== ошибки ==", flush=True)
    for label, raw in (
        ("плохой JSON", b"{"),
        ("нет texts", b"{}"),
        ("texts не список", b'{"texts": "x"}'),
        ("texts содержит число", b'{"texts": [1]}'),
    ):
        expect(label, request("POST", "/encode", raw), status=400)
    expect("неизвестный GET", get("/nope"), status=404)

    # --- итог -------------------------------------------------------------
    final = get("/stats")
    expect("/stats после нагрузки", final)
    if isinstance(final.json, dict):
        check(
            "служба без ошибок после нагрузки",
            final.json.get("model_error") is None
            and final.json.get("reranker_failed") is False
            and final.json.get("busy_with") is None,
            f"model_error={final.json.get('model_error')} "
            f"reranker_failed={final.json.get('reranker_failed')} "
            f"busy_with={final.json.get('busy_with')}",
        )

    passed = sum(CHECKS)
    print(f"\nИТОГО: {passed}/{len(CHECKS)} проверок пройдено", flush=True)
    return 0 if passed == len(CHECKS) else 1


if __name__ == "__main__":
    sys.exit(main())
