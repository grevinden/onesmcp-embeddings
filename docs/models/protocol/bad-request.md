# BadRequest

> **Категория:** бизнес · **Слой:** протокол · **Исходник:** [`BadRequest`](../../../onesmcp_embeddings_linux/protocol.py:38)

## Назначение

Исключение-маркер «клиент прислал тело, не проходящее структурную валидацию». Объявление предельно простое — `class BadRequest(Exception): pass` ([`protocol.py:38-39`](../../../onesmcp_embeddings_linux/protocol.py:38)): вся семантика в местах `raise` (текст сообщения) и `except` (преобразование в HTTP 400). Служба отличает им «плохой запрос» от лимитных отказов (те возвращаются dict'ом, а не бросаются) и от ошибок движка (5xx).

## Область применения

Бросается парсерами и читателем тела [`protocol.py`](../../../onesmcp_embeddings_linux/protocol.py); перехватывается в трёх точках [`server.py`](../../../onesmcp_embeddings_linux/server.py): общий [`do_POST`](../../../onesmcp_embeddings_linux/server.py:104-105), локальный [`_rerank`](../../../onesmcp_embeddings_linux/server.py:148-152) и [`_openai_embeddings`](../../../onesmcp_embeddings_linux/server.py:184-185). Первые две отвечают каноническим «плохой JSON-запрос», третья сохраняет авторский текст через [`send_openai_error`](../../../onesmcp_embeddings_linux/protocol.py:252).

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| (нет собственных полей) | — | — | — | — | `pass` в теле класса ([`:39`](../../../onesmcp_embeddings_linux/protocol.py:39)) | только наследуемый `Exception.args` — текст сообщения |

## Валидация

Сам класс ничего не проверяет; он — язык отказов. Точки `raise`:

| Место | Условие | Сообщение |
| --- | --- | --- |
| [`read_raw:123`](../../../onesmcp_embeddings_linux/protocol.py:123) | chunked-размер не парсится из hex | «плохой JSON-запрос» |
| [`read_raw:143`](../../../onesmcp_embeddings_linux/protocol.py:143) | `Content-Length` не целое | «плохой JSON-запрос» |
| [`read_raw:144-145`](../../../onesmcp_embeddings_linux/protocol.py:144) | `Content-Length < 0` | «плохой JSON-запрос» |
| [`parse_encode:185`](../../../onesmcp_embeddings_linux/protocol.py:185) | тело не объект | «плохой JSON-запрос» |
| [`parse_encode:188`](../../../onesmcp_embeddings_linux/protocol.py:188) | `texts` отсутствует или не список строк | «плохой JSON-запрос» |
| [`parse_encode:191`](../../../onesmcp_embeddings_linux/protocol.py:191) | `batch_size` не положительное int (bool отвергается) | «плохой JSON-запрос» |
| [`parse_encode:194`](../../../onesmcp_embeddings_linux/protocol.py:194) | `bulk` не строгий bool | «плохой JSON-запрос» |
| [`parse_rerank:200`](../../../onesmcp_embeddings_linux/protocol.py:200) | тело не объект | «плохой JSON-запрос» |
| [`parse_rerank:205`](../../../onesmcp_embeddings_linux/protocol.py:205) | `groups` не список | «плохой JSON-запрос» |
| [`_one_group:214`](../../../onesmcp_embeddings_linux/protocol.py:214) | группа не объект | «плохой JSON-запрос» |
| [`_one_group:218`](../../../onesmcp_embeddings_linux/protocol.py:218) | нет `query: str` / `candidates: list` | «плохой JSON-запрос» |
| [`_one_group:227`](../../../onesmcp_embeddings_linux/protocol.py:227) | кандидат не пара строк | «плохой JSON-запрос» |
| [`parse_openai_embeddings:235`](../../../onesmcp_embeddings_linux/protocol.py:235) | тело не объект | «плохой JSON-запрос» |
| [`parse_openai_embeddings:242`](../../../onesmcp_embeddings_linux/protocol.py:242) | `input` не строка и не массив строк | «поле input должно быть строкой или массивом строк» |
| [`parse_openai_embeddings:245`](../../../onesmcp_embeddings_linux/protocol.py:245) | `model` не строка | «поле model должно быть строкой» |
| [`parse_openai_embeddings:248`](../../../onesmcp_embeddings_linux/protocol.py:248) | `encoding_format` вне `float`/`base64` | «поддерживаются encoding_format=float и base64» |

## Жизненный цикл

1. **Бросок** — парсер обнаруживает нарушение и поднимает `BadRequest` с текстом (негативы: [`test_protocol.py:35-48`](../../../tests/test_protocol.py:35)).
2. **Перехват** — ближайший `except BadRequest`: локальный в `_rerank`/`_openai_embeddings` или общий в `do_POST`.
3. **Преобразование** — в HTTP 400: нативные маршруты подставляют канонический текст ([`server.py:104-105`](../../../onesmcp_embeddings_linux/server.py:104)), OpenAI-маршрут сохраняет авторский ([`:184-185`](../../../onesmcp_embeddings_linux/server.py:184)).
4. **Исчезновение** — исключение не логируется и не всплывает выше обработчика; тред HTTP живёт дальше.

## Бизнес-правила и логика создания и изменения

- **Исключение vs dict**: структурные поломки — `BadRequest`; лимиты (`too_much`/`too_many`) — возвращаемые dict'ы ([`protocol.py:89`](../../../onesmcp_embeddings_linux/protocol.py:89), [`:93`](../../../onesmcp_embeddings_linux/protocol.py:93)). Это разделение позволяет лимитным отказам сохранять текст на всех маршрутах.
- **Текст сообщения — расходный материал на нативных маршрутах**: `except BadRequest: send_json(self, 400, {"error": "плохой JSON-запрос"})` ([`server.py:104-105`](../../../onesmcp_embeddings_linux/server.py:104)) — авторский текст отбрасывается; на `/v1/embeddings` он доходит до клиента ([`:184-185`](../../../onesmcp_embeddings_linux/server.py:184)).
- **`_rerank` ловит локально** ([`:148-152`](../../../onesmcp_embeddings_linux/server.py:148)), потому что выше по потоку уже отработали пересылки dict-отказов; ответ идентичен общему обработчику.
- **Единый канон текста** «плохой JSON-запрос» во всех нативных точках `raise` — клиенту не нужно различать причины 400.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`read_raw`](../../../onesmcp_embeddings_linux/protocol.py:111) | `read_raw` бросает при битых заголовках | чтение → исключение |
| [`EncodeRequest`](./encode-request.md) | валидация `texts`/`batch_size`/`bulk` | парсер → исключение |
| [`RerankRequest`](./rerank-request.md) | валидация `groups` и пар кандидатов | парсер → исключение |
| [`OpenAIEmbeddingsRequest`](./openai-embeddings-request.md) | авторские сообщения для OpenAI-ответа | парсер → исключение |
| [`ProtocolErrorResponse`](./protocol-error-response.md) | 400 без `code` — итоговая форма | исключение → отказ |
| [`_Handler`](../../../onesmcp_embeddings_linux/server.py:43) | три точки `except` | обработчик → отказ |

## Примеры использования

Негативы парсера ([`test_protocol.py:35-48`](../../../tests/test_protocol.py:35)):

```python
with pytest.raises(BadRequest):
    parse_encode({"texts": "не список"})
with pytest.raises(BadRequest):
    parse_encode({"texts": ["ok"], "batch_size": 0})
with pytest.raises(BadRequest):
    parse_encode({"texts": ["ok"], "bulk": "true"})
```

Ответ клиента при битом JSON ([`server.py:104-105`](../../../onesmcp_embeddings_linux/server.py:104)):

```bash
curl -s -X POST http://127.0.0.1:80/encode -d '{texts:'
# {"error": "плохой JSON-запрос"}
```

Сохранение авторского текста на OpenAI-маршруте ([`protocol.py:242`](../../../onesmcp_embeddings_linux/protocol.py:242)):

```json
{"error": {"message": "поле input должно быть строкой или массивом строк", "type": "invalid_request_error", "param": null, "code": null}}
```

## Известные ограничения и ловушки

- **Текст теряется нативных маршрутах**: все структурные 400 выглядят одинаково — отладка возможна только по отправленному телу ([`server.py:104-105`](../../../onesmcp_embeddings_linux/server.py:104)).
- **Нет поля `code`**: в отличие от `too_much`, отказ `BadRequest` без кода ([`protocol-error-response.md`](./protocol-error-response.md)).
- **Пустое тело — не `BadRequest`**: `parse_json` на пустых байтах даёт ошибку JSON → тот же канон 400 ([`protocol.py:177-180`](../../../onesmcp_embeddings_linux/protocol.py:177)).
- **`bool` — подти́п `int`**: `batch_size: true` отвергается только явной проверкой `isinstance(..., bool)` ([`protocol.py:189-191`](../../../onesmcp_embeddings_linux/protocol.py:189)) — при расширении парсеров эту проверку легко забыть.

## Рекомендации по интеграции

- Клиенту: при 400 без `code` проверяйте структуру тела по спецификации парсера — текст не поможет.
- Разработчику новых парсеров: бросайте `BadRequest` с конкретным текстом — на OpenAI-маршрутах он дойдёт до пользователя; на нативных канон подставит обработчик.
- Не используйте `BadRequest` для лимитов — для них есть dict-механизм `too_much`, сохраняющий текст.

## Открытые вопросы

- Задача не подтвердила кодом намерение добавить в отказ нативных маршрутов различимые коды структурных ошибок (сейчас один канон на всё).

## См. также

- [./protocol-error-response.md](./protocol-error-response.md) — форма 400-го ответа.
- [./encode-request.md](./encode-request.md) — парсер с четырьмя точками броска.
- [./rerank-request.md](./rerank-request.md) — локальный перехват в `_rerank`.
- [./protocol-limits.md](./protocol-limits.md) — лимиты как альтернатива исключениям.
- [../../README.md](../../README.md) — обзор архитектуры и реестр моделей.
