# ComputeProcessorHeader

> **Категория:** бизнес · **Слой:** протокол · **Исходник:** [`processor_allowed`](../../../onesmcp_embeddings_linux/protocol.py:289)

## Назначение

Один HTTP-заголовок `x-onesmcp-compute-processor` — разрешение клиенту считать векторы на CPU, когда служба работает в режиме `gpu_required`. Функция [`processor_allowed`](../../../onesmcp_embeddings_linux/protocol.py:289-291) сводит заголовок к булеву знаменателю проверки [`_check_cpu`](../../../onesmcp_embeddings_linux/engine.py:308). Это не аутентификация: заголовок «просто разрешает счёт CPU» ([`README.md:258`](../../../README.md:258)).

## Область применения

Вызывается ровно из одного места — [`_check_cpu`](../../../onesmcp_embeddings_linux/engine.py:308-314), который, в свою очередь, вызывается только из [`_ensure_embedder`](../../../onesmcp_embeddings_linux/engine.py:318). Заголовки запроса доезжают туда через параметры маршрутов: `/encode` и `/encode_hybrid` ([`server.py:121`](../../../onesmcp_embeddings_linux/server.py:121), [`:126`](../../../onesmcp_embeddings_linux/server.py:126)) и `/v1/embeddings` ([`:193`](../../../onesmcp_embeddings_linux/server.py:193)). Отказ при запрете — 503 `gpu_required` ([`server.py:135-136`](../../../onesmcp_embeddings_linux/server.py:135)).

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| `x-onesmcp-compute-processor` | `str` (заголовок) | нет | `""` → `False` | любое непустое, кроме `"0"` | `str(value).strip().lower() not in {"", "0"}` ([`protocol.py:291`](../../../onesmcp_embeddings_linux/protocol.py:291)) | разрешение счёта CPU |

Логика пермиссивная: истинно всё, что после `strip().lower()` не пусто и не равно `"0"` — `"1"`, `"yes"`, `"да"`, `"true"` одинаково разрешают ([`test_protocol.py:98-100`](../../../tests/test_protocol.py:98): `"1"` → `True`, пустые заголовки → `False`).

## Валидация

Собственной валидации нет — невалидным значением считаются только `""` и `"0"` (с любым регистром и пробелами). Проверка срабатывает при пересечении трёх условий ([`engine.py:308-314`](../../../onesmcp_embeddings_linux/engine.py:308)):

| Условие | Источник |
| --- | --- |
| `settings.gpu_required` | конфигурация ([`Settings`](../config-runtime/settings.md)) |
| `self._device == "cpu"` | результат [`_resolve_device`](../../../onesmcp_embeddings_linux/engine.py:59) |
| `not processor_allowed(headers)` | заголовок запроса ([`protocol.py:289`](../../../onesmcp_embeddings_linux/protocol.py:289)) |

Все три истинны → `CpuComputeForbidden(CPU_COMPUTE_FORBIDDEN_MESSAGE)` ([`engine.py:313`](../../../onesmcp_embeddings_linux/engine.py:313), текст [`protocol.py:25`](../../../onesmcp_embeddings_linux/protocol.py:25)) → 503 `gpu_required`.

## Жизненный цикл

1. **Клиент** шлёт заголовок на `/encode*` или `/v1/embeddings`; `self.headers` передаётся в движок ([`server.py:121`](../../../onesmcp_embeddings_linux/server.py:121), [`:193`](../../../onesmcp_embeddings_linux/server.py:193)).
2. **Чтение** — `headers.get("x-onesmcp-compute-processor", "")`: регистр имени заголовка не важен (нормализация `email.message`), важна точность значения после `strip().lower()`.
3. **Решение** — `_check_cpu` в момент загрузки эмбеддера; заголовок не кешируется между запросами.
4. **Последствие** — разрешено: счёт на CPU продолжается; запрещено: 503 `gpu_required` без частичной работы.

## Бизнес-правила и логика создания и изменения

- **Не секрет**: `ONESMCP_COMPUTE_PASS` читается конфигурацией, но нигде не проверяется ([`README.md:252`](../../../README.md:252), [`:330`](../../../README.md:330); [`docs/README.md:321`](../../README.md:321)) — заголовок не сравнивается с паролем, это джентльменское согласие клиента на медленный CPU-счёт.
- **Гейтится только эмбеддинги**: [`_ensure_reranker`](../../../onesmcp_embeddings_linux/engine.py:337) не вызывает `_check_cpu` — `/rerank` считает на CPU без заголовка.
- **Пермиссивность сознательная**: любое непустое значение, кроме `"0"`, — разрешение; строгий флаг (`=="1"`) сломал бы клиентов, шлющие `yes`/`true`.
- **Проверка — на загрузке модели**, а не на каждом батче: пока эмбеддер в памяти, последующие запросы без заголовка проходят ту же ветку `_ensure_embedder` ([`engine.py:317-335`](../../../onesmcp_embeddings_linux/engine.py:317)) — `_check_cpu` выполняется при каждом вызове, но тяжёлая часть закеширована.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`CpuComputeForbidden`](../engine/cpu-compute-forbidden.md) | исключение при запрете | проверка → исключение |
| [`Settings`](../config-runtime/settings.md) | `gpu_required` — условие проверки | конфиг → проверка |
| [`EmbeddingsEngine`](../engine/embeddings-engine.md) | `_check_cpu` в `_ensure_embedder` | движок → проверка |
| [`ProtocolErrorResponse`](./protocol-error-response.md) | 503 `gpu_required` — форма отказа | проверка → отказ |
| [`ProtocolErrorCodes`](./error-codes.md) | код `gpu_required` | коды → отказ |
| [`_Handler`](../../../onesmcp_embeddings_linux/server.py:43) | проброс `self.headers` в движок | HTTP → проверка |

## Примеры использования

Разрешение CPU-счёта ([`README.md:258`](../../../README.md:258)):

```bash
curl -s -X POST http://127.0.0.1:80/encode \
  -H 'x-onesmcp-compute-processor: 1' \
  -d '{"texts": ["разрешите посчитать на CPU"]}'
```

Без заголовка на CPU-хосте с `ONESMCP_GPU_REQUIRED=1` — отказ ([`server.py:135-136`](../../../onesmcp_embeddings_linux/server.py:135)):

```json
{"error": "Серверу нечем считать отпечатки: видеокарта недоступна, а расчёт на процессоре на сервере отменён. Индексация и поиск подождут появления видеокарты.", "code": "gpu_required"}
```

Юнит-поведение ([`test_protocol.py:98-100`](../../../tests/test_protocol.py:98), помощник `_Headers` — dict с нижнерегистровыми ключами, [`:16-18`](../../../tests/test_protocol.py:16)):

```python
assert processor_allowed({"x-onesmcp-compute-processor": "1"}) is True
assert processor_allowed({}) is False
```

## Известные ограничения и ловушки

- **Это не защита**: любой клиент может поставить заголовок; пароль `ONESMCP_COMPUTE_PASS` не проверяется ([`README.md:252`](../../../README.md:252)) — не считайте его контролем доступа.
- **`/rerank` вне проверки**: переоценщик считает на CPU молча ([`engine.py:337-354`](../../../onesmcp_embeddings_linux/engine.py:337)) — заголовок там не нужен и не помогает.
- **`"0"` — единственное «нет»**: `"false"`, `"no"`, `"off"` — это «да» ([`protocol.py:291`](../../../onesmcp_embeddings_linux/protocol.py:291)); клиент, шлющий `x-onesmcp-compute-processor: false`, получит CPU-счёт вопреки намерению.
- **Задача указывала тест на [`test_protocol.py:103-107`](../../../tests/test_protocol.py:103)** — фактически `test_processor_allowed` занимает [`:98-100`](../../../tests/test_protocol.py:98), а `:103-107` — `test_plural_text`.

## Рекомендации по интеграции

- Формально шлите `x-onesmcp-compute-processor: 1` — это единственный документированный «да» ([`README.md:329-331`](../../../README.md:329)).
- Ставьте заголовок на все вызовы `/encode*` в CPU-деплоях с `gpu_required` — иначе каждый запрос будет ловить 503.
- Не используйте значение заголовка как токен: он логируется в HTTP-стеке и не секретен.

## Открытые вопросы

- Планируется ли связка `ONESMCP_COMPUTE_PASS` с проверкой заголовка (сейчас переменная читается, но не сверяется) — код ответа не даёт; зафиксировано в [`docs/README.md:321`](../../README.md:321).

## См. также

- [./error-codes.md](./error-codes.md) — `gpu_required` и его генераторы.
- [./protocol-error-response.md](./protocol-error-response.md) — форма 503-го отказа.
- [../engine/cpu-compute-forbidden.md](../engine/cpu-compute-forbidden.md) — исключение проверки.
- [../config-runtime/settings.md](../config-runtime/settings.md) — `gpu_required` и `ONESMCP_COMPUTE_PASS`.
- [../../README.md](../../README.md) — обзор архитектуры и реестр моделей.
