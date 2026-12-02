import json
import threading
import urllib.request
from dataclasses import replace

import pytest

from onesmcp_embeddings_linux.config import Settings
from onesmcp_embeddings_linux.engine import BusyError
from onesmcp_embeddings_linux.server import _busy, build_server
from onesmcp_embeddings_linux.telemetry import Telemetry


def test_telemetry_counts_requests_errors_and_routes():
    telemetry = Telemetry()
    telemetry.record("/encode", 10.0, 200)
    telemetry.record("/encode", 30.0, 200)
    telemetry.record("/rerank", 100.0, 503)
    telemetry.record("/metrics", 1.0, 200)  # служебные запросы не учитываем

    snapshot = telemetry.snapshot(window_seconds=300, buckets=5)

    assert snapshot["requests"] == 3
    assert snapshot["errors"] == 1
    assert snapshot["avg_ms"] == pytest.approx(46.67, abs=0.01)
    assert snapshot["p95_ms"] == 100.0
    assert snapshot["by_route"] == {"/encode": 2, "/rerank": 1}
    assert len(snapshot["history"]) == 5
    assert sum(point["requests"] for point in snapshot["history"]) == 3


def test_telemetry_window_and_buckets_are_clamped():
    telemetry = Telemetry()
    telemetry.record("/encode", 1.0, 200)

    snapshot = telemetry.snapshot(window_seconds=99999, buckets=99999)

    assert snapshot["window_seconds"] == 3600
    assert len(snapshot["history"]) == 120


@pytest.fixture
def running_server():
    server, _ = build_server(replace(Settings(), host="127.0.0.1", port=0))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _get(port, path):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}") as response:
        return response.status, response.read().decode("utf-8")


def test_dashboard_and_metrics_routes(running_server):
    status, page = _get(running_server, "/")
    assert status == 200
    assert "canvas" in page
    assert "/metrics" in page
    assert "Параметры модели" in page

    status, body = _get(running_server, "/dashboard")
    assert status == 200
    assert page == body

    # Проба моделей дешёвая и в график не идёт: телеметрия остаётся той же.
    status, models = _get(running_server, "/v1/models")
    assert status == 200
    cards = json.loads(models)["data"]
    assert cards[0]["id"] == "BAAI/bge-m3"
    assert cards[0]["context_length"] == 8192
    assert cards[0]["dimensions"] == 1024
    assert cards[0]["parameters"]["embedding_dimensions"] == 1024
    assert cards[1]["role"] == "reranker"

    # Ошибочный запрос попадает в телеметрию, а опросы дашборда — нет.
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
    body, headers = _busy(BusyError("модель занята"))
    assert body["code"] == "busy"
    assert headers == {"Retry-After": "1"}

    body, headers = _busy(BusyError("идёт прогрев", holder="warming_up"))
    assert body["code"] == "warming_up"
    assert headers == {"Retry-After": "15"}
