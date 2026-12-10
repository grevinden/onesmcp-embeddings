import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest

from onesmcp_embeddings_linux.api import busy_payload
from onesmcp_embeddings_linux.protocol import error_code
from onesmcp_embeddings_linux.telemetry import Telemetry, error_group


def test_telemetry_counts_requests_errors_and_routes():
    telemetry = Telemetry()
    telemetry.record("/encode", 10.0, 200)
    telemetry.record("/encode", 30.0, 200)
    telemetry.record("/rerank", 100.0, 503)
    telemetry.record("/metrics", 1.0, 200)  # служебные запросы не учитываем
    telemetry.record("/_nicegui/4.1.0/components/abc.js", 1.0, 200)
    assert telemetry.begin("/_nicegui/4.1.0/components/abc.js") is None

    snapshot = telemetry.snapshot(window_seconds=300, buckets=5)

    assert snapshot["requests"] == 3
    assert snapshot["errors"] == 1
    assert snapshot["avg_ms"] == pytest.approx(46.67, abs=0.01)
    assert snapshot["p95_ms"] == 100.0
    assert snapshot["by_route"] == {"/encode": 2, "/rerank": 1}
    assert len(snapshot["history"]) == 5
    assert sum(point["requests"] for point in snapshot["history"]) == 3
    assert sum(point["errors"] for point in snapshot["history"]) == 1


def test_telemetry_window_and_buckets_are_clamped():
    telemetry = Telemetry()
    telemetry.record("/encode", 1.0, 200)

    snapshot = telemetry.snapshot(window_seconds=99999, buckets=99999)

    assert snapshot["window_seconds"] == 3600
    assert len(snapshot["history"]) == 120


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_ready(port: int, process: subprocess.Popen, log: str) -> None:
    deadline = time.monotonic() + 60.0
    while time.monotonic() < deadline:
        if process.poll() is not None:
            break
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/health", timeout=1
            ) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.1)
    tail = ""
    try:
        with open(log, encoding="utf-8", errors="replace") as stream:
            tail = stream.read()[-4000:]
    except OSError:
        pass
    raise RuntimeError(
        f"служба не поднялась, код={process.poll()}; журнал:\n{tail}"
    )


@pytest.fixture
def running_server(tmp_path):
    """Живая служба тем же путём, что у пользователя: uvicorn + NiceGUI.

    ``ui.run`` — единственный способ поднять приложение: без него NiceGUI
    отказывается стартовать, поэтому тесты запускают настоящую точку входа.
    """
    port = _free_port()
    env = {
        **os.environ,
        "ONESMCP_EMBEDDINGS_HOST": "127.0.0.1",
        "ONESMCP_EMBEDDINGS_PORT": str(port),
        "ONESMCP_EMBEDDINGS_WARMUP": "0",
    }
    # NiceGUI считает себя в pytest и ждёт переменную экранного теста —
    # дочернему процессу этот признак родителя не нужен.
    env.pop("PYTEST_CURRENT_TEST", None)
    log = str(tmp_path / "service.log")
    with open(log, "wb") as stream:
        process = subprocess.Popen(
            [sys.executable, "-m", "onesmcp_embeddings_linux"],
            env=env,
            stdout=stream,
            stderr=subprocess.STDOUT,
        )
        try:
            _wait_ready(port, process, log)
            yield port
        finally:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def _get(port, path):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}") as response:
        return response.status, response.read().decode("utf-8")


def test_dashboard_and_metrics_routes(running_server):
    # `/` — редирект на дашборд; страницу рендерит NiceGUI, в HTML виден заголовок.
    status, page = _get(running_server, "/")
    assert status == 200
    assert "one-s-mcp" in page

    status, body = _get(running_server, "/dashboard")
    assert status == 200
    assert "one-s-mcp" in body

    # Проба моделей дешёвая и в телеметрию не идёт.
    status, models = _get(running_server, "/v1/models")
    assert status == 200
    cards = json.loads(models)["data"]
    assert cards[0]["id"] == "BAAI/bge-m3"
    assert cards[0]["context_length"] == 8192
    assert cards[0]["dimensions"] == 1024
    assert cards[0]["parameters"]["embedding_dimensions"] == 1024
    assert cards[1]["role"] == "reranker"

    # Ошибочный запрос попадает в телеметрию, а опросы служебных — нет.
    request = urllib.request.Request(
        f"http://127.0.0.1:{running_server}/encode",
        data=b'{"texts":[1]}',
        headers={"Content-Type": "application/json"},
    )
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(request)
    assert error.value.code == 400

    _get(running_server, "/metrics?window=60")
    _, body = _get(running_server, "/metrics?window=60")
    payload = json.loads(body)

    assert payload["stats"]["model_loaded"] is False
    assert payload["stats"]["version"]
    assert payload["telemetry"]["requests"] == 1
    assert payload["telemetry"]["errors"] == 1
    assert payload["telemetry"]["by_route"] == {"/encode": 1}


def test_busy_reply_has_code_and_retry_after():
    body, headers = busy_payload(None)
    assert body["code"] == "warming_up"
    assert headers == {"Retry-After": "15"}

    body, headers = busy_payload("indexing")
    assert body["code"] == "indexing"
    assert headers == {"Retry-After": "1"}


def test_error_code_reads_both_reply_shapes():
    assert error_code({"error": "мало памяти", "code": "too_much"}) == "too_much"
    assert (
        error_code({"error": {"message": "мало", "type": "x", "code": "invalid_request_error"}})
        == "invalid_request_error"
    )
    assert error_code({"error": "не найдено"}) is None
    assert error_code("не словарь") is None
    assert error_code(None) is None


def test_error_groups():
    assert error_group("warming_up", 503) == "queue"
    assert error_group("busy", 503) == "queue"
    assert error_group("too_much", 413) == "limits"
    assert error_group("gpu_required", 503) == "gpu"
    assert error_group("engine_failed", 500) == "engine"
    assert error_group(None, 404) == "client"
    assert error_group(None, 500) == "server"


def test_telemetry_categorizes_failures_by_code_group_and_route():
    telemetry = Telemetry()
    telemetry.record("/encode", 5.0, 200, texts=3, body_bytes=120)
    telemetry.record("/encode", 4.0, 503, code="search", texts=3, body_bytes=120)
    telemetry.record("/v1/embeddings", 2.0, 400, code="too_much", body_bytes=9000000)
    telemetry.record("/rerank", 1.0, 404)

    snapshot = telemetry.snapshot()

    assert snapshot["by_status"] == {"2xx": 1, "4xx": 2, "5xx": 1}
    assert snapshot["error_codes"] == {"search": 1, "too_much": 1, "http_404": 1}
    assert snapshot["errors_by_group"] == {"queue": 1, "limits": 1, "client": 1}
    assert snapshot["routes"]["/encode"] == {
        "requests": 2,
        "errors": 1,
        "error_percent": 50.0,
        "avg_ms": 4.5,
        "p95_ms": 5.0,
        "clients": 1,
        "clients_text": "— ×2",
    }
    assert snapshot["routes"]["/rerank"]["error_percent"] == 100.0
    by_path = {(entry["route"], entry["status"]): entry for entry in snapshot["recent_errors"]}
    assert by_path[("/v1/embeddings", 400)]["code"] == "too_much"
    assert by_path[("/v1/embeddings", 400)]["body_bytes"] == 9000000
    assert by_path[("/encode", 503)]["texts"] == 3
    # 404 без кода попадает в список как http-отказ без машинной метки.
    assert by_path[("/rerank", 404)]["code"] is None


def test_metrics_reports_failure_code_and_request_size(running_server):
    payload = json.dumps({"texts": ["a"] * 3000}).encode("utf-8")
    request = urllib.request.Request(
        f"http://127.0.0.1:{running_server}/encode",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(request)
    assert error.value.code == 400

    _, body = _get(running_server, "/metrics?window=60")
    snapshot = json.loads(body)["telemetry"]

    assert snapshot["error_codes"] == {"too_much": 1}
    assert snapshot["errors_by_group"] == {"limits": 1}
    failure = snapshot["recent_errors"][0]
    assert failure["route"] == "/encode"
    assert failure["status"] == 400
    assert failure["texts"] == 3000
    assert failure["body_bytes"] == len(payload)


def test_telemetry_groups_by_client_and_tracks_active_requests():
    telemetry = Telemetry()
    telemetry.record(
        "/encode", 10.0, 200,
        client_ip="10.0.0.1", client_peer="10.0.0.1", user_agent="one-s-mcp/1.0",
    )
    telemetry.record(
        "/encode", 30.0, 200,
        client_ip="10.0.0.2", client_peer="10.0.0.2", user_agent="curl/8.5",
    )
    token = telemetry.begin(
        "/rerank", client_ip="10.0.0.1", client_peer="10.0.0.1",
        user_agent="one-s-mcp/1.0",
    )

    snapshot = telemetry.snapshot()

    # Активный клиент — первым: панель отвечает на вопрос «кто считает сейчас».
    assert [row["client"] for row in snapshot["clients"]] == [
        "10.0.0.1 · one-s-mcp/1.0",
        "10.0.0.2 · curl/8.5",
    ]
    first = snapshot["clients"][0]
    assert first["active"] == 1
    assert first["requests"] == 1
    assert first["routes"] == {"/encode": 1}
    assert first["routes_text"] == "encode ×1"
    assert snapshot["clients"][1]["active"] == 0
    assert snapshot["clients_total"] == 2
    assert snapshot["active"][0]["route"] == "/rerank"
    assert snapshot["active"][0]["ip"] == "10.0.0.1"
    assert snapshot["recent_errors"] == []

    telemetry.end(token)
    assert telemetry.snapshot()["active"] == []


def test_clients_total_counts_clients_beyond_table_cap():
    telemetry = Telemetry()
    for octet in range(25):
        telemetry.record(
            "/encode", 1.0, 200,
            client_ip=f"10.0.0.{octet}", user_agent="curl/8.5",
        )

    snapshot = telemetry.snapshot()

    assert snapshot["clients_total"] == 25
    assert len(snapshot["clients"]) == 20


def test_panel_row_keys_stay_unique_for_identical_requests():
    """Ключ строки таблиц обязано быть уникальным — иначе Quasar их сливает.

    Панель подписывает строки по клиенту и маршруту, поэтому проверка на
    совпадающих запросах: двух активных запросах одного клиента, двух отказах
    в одну секунду и двух User-Agent, которые подпись сводит к одному имени.
    """
    from onesmcp_embeddings_linux.dashboard import DashboardHub

    class StubEngine:
        on_change = None

        def snapshot(self):
            return {
                "version": "0.1.12",
                "model_loaded": True,
                "warming": False,
                "device": "cuda",
                "model_name": "BAAI/bge-m3",
                "uptime_seconds": 5,
                "busy_with": None,
                "model_error": None,
                "warmup_attempts": 1,
                "reranker_loaded": True,
                "reranker_failed": False,
            }

    telemetry = Telemetry()
    for _ in range(2):
        telemetry.begin("/encode", client_ip="10.0.0.5", user_agent="curl/8.5")
    for _ in range(2):
        telemetry.record(
            "/encode", 12.0, 503, code="engine_failed",
            client_ip="10.0.0.5", user_agent="curl/8.5",
        )
    # Разные версии того же браузера: короткая подпись у них общая.
    for agent in ("Mozilla/5.0 Chrome/120", "Mozilla/5.0 Chrome/121"):
        telemetry.record(
            "/encode", 5.0, 200, client_ip="10.0.0.5", user_agent=agent
        )

    hub = DashboardHub(StubEngine(), telemetry)
    hub.refresh()

    for rows in (hub.state.active_rows, hub.state.clients_rows, hub.state.recent_rows):
        keys = [row["id"] for row in rows]
        assert rows and len(set(keys)) == len(keys)
    assert len(hub.state.active_rows) == 2
    assert len(hub.state.recent_rows) == 2
    # Компактная подпись клиентов одинаковая, ключи — разные.
    clients = hub.state.clients_rows
    assert len({row["client"] for row in clients}) < len(clients)


def test_client_identity_prefers_forwarded_headers_for_display():
    from onesmcp_embeddings_linux.api import client_identity

    scope = {
        "client": ("192.168.1.9", 51234),
        "headers": [
            (b"x-forwarded-for", b"10.1.2.3, 192.168.1.9"),
            (b"user-agent", b"one-s-mcp/1.2.5"),
        ],
    }
    assert client_identity(scope) == ("10.1.2.3", "192.168.1.9", "one-s-mcp/1.2.5")

    # Без доверенных заголовков IP — адрес TCP-соединения.
    assert client_identity({"client": ("127.0.0.1", 1), "headers": []}) == (
        "127.0.0.1",
        "127.0.0.1",
        "",
    )
