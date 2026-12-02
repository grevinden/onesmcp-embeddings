# CpuComputeForbidden

> **Категория:** бизнес · **Слой:** движок · **Исходник:** [`CpuComputeForbidden`](../../../onesmcp_embeddings_linux/engine.py:48)

## Назначение

Политическое исключение «считать на процессоре запрещено»: служба жива и здорова, но в конфигурации включён `gpu_required`, видеокарта недоступна, а клиент не разрешил CPU-расчёт заголовком. Смысл — не дать эмбеддингам незаметно деградировать на медленный CPU: отпечатки, посчитанные не там, где ожидает оператор, хуже честного отказа. Сообщение единственное и неизменное — [`CPU_COMPUTE_FORBIDDEN_MESSAGE`](../../../onesmcp_embeddings_linux/protocol.py:25); в HTTP это всегда 503 `gpu_required`.

## Область применения

Единственное место рождения — [`_check_cpu`](../../../onesmcp_embeddings_linux/engine.py:308), который, в свою очередь, вызывается ровно из одной точки — [`_ensure_embedder`](../../../onesmcp_embeddings_linux/engine.py:318), до любой загрузки и даже до проверки кэша эмбеддера. Сюда доезжают заголовки трёх маршрутов: [`/encode` и `/encode_hybrid`](../../../onesmcp_embeddings_linux/server.py:121) и [`/v1/embeddings`](../../../onesmcp_embeddings_linux/server.py:193). [`/rerank`](../../../onesmcp_embeddings_linux/server.py:140) исключение породить не может: [`_ensure_reranker`](../../../onesmcp_embeddings_linux/engine.py:337) не зовёт `_check_cpu`, и обработчика `CpuComputeForbidden` у маршрута нет ([`error-codes.md:91`](../protocol/error-codes.md:91)). Через [`_translated`](../../../onesmcp_embeddings_linux/engine.py:300) проходит без перевода.

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| [`message`](../../../onesmcp_embeddings_linux/engine.py:48) | `str` | всегда (позиционный) | — | только [`CPU_COMPUTE_FORBIDDEN_MESSAGE`](../../../onesmcp_embeddings_linux/protocol.py:25): «Серверу нечем считать отпечатки: видеокарта недоступна, а расчёт на процессоре на сервере отменён. Индексация и поиск подождут появления видеокарты.» | текст инвариантен — единственный сайт броска ([`engine.py:314`](../../../onesmcp_embeddings_linux/engine.py:314)) не подставляет переменных | причина отказа для человека |

Наследуется от `RuntimeError` ([`:48`](../../../onesmcp_embeddings_linux/engine.py:48)); тела класса нет (`pass`). В отличие от [`BusyError`](./busy-error.md), `holder` нет: `code` ответа всегда один — [`gpu_required`](../../../onesmcp_embeddings_linux/protocol.py:18).

## Валидация

Конструктор не проверяет ничего; инвариантность текста гарантирует единственный сайт броска. Само исключение — результат пересечения трёх условий ([`engine.py:309-313`](../../../onesmcp_embeddings_linux/engine.py:309)), все должны быть истинны одновременно:

| Условие | Источник | Чем снимается |
| --- | --- | --- |
| `settings.gpu_required` | [`Settings.gpu_required`](../config-runtime/settings.md) | выключить `gpu_required` в конфигурации |
| `self._device == "cpu"` | старт — сырое [`settings.device`](../../../onesmcp_embeddings_linux/engine.py:138); становится `"cpu"` при явном `device="cpu"` или после фактической загрузки на CPU ([`:334`](../../../onesmcp_embeddings_linux/engine.py:334), [`:352`](../../../onesmcp_embeddings_linux/engine.py:352)) | поднять видеокарту: [`_resolve_device`](../../../onesmcp_embeddings_linux/engine.py:59) вернёт `cuda` |
| `not processor_allowed(headers)` | заголовок `x-onesmcp-compute-processor` ([`protocol.py:289-291`](../../../onesmcp_embeddings_linux/protocol.py:289): истинно всё, что после `strip().lower()` не пусто и не `"0"`) | передать разрешающий заголовок ([`ComputeProcessorHeader`](../protocol/compute-processor-header.md)) |

## Жизненный цикл

1. **Запрос** — маршрут передаёт `self.headers` в движок ([`server.py:121`](../../../onesmcp_embeddings_linux/server.py:121), [`:126`](../../../onesmcp_embeddings_linux/server.py:126), [`:193`](../../../onesmcp_embeddings_linux/server.py:193)).
2. **Проверка** — [`_ensure_embedder`](../../../onesmcp_embeddings_linux/engine.py:318) зовёт `_check_cpu` **до** возврата закэшированного эмбеддера ([`:318` раньше `:319`](../../../onesmcp_embeddings_linux/engine.py:318)): запрет действует и когда модель уже загружена и простаивает.
3. **Решение** — все три условия истинны → `raise CpuComputeForbidden(CPU_COMPUTE_FORBIDDEN_MESSAGE)` ([`:314`](../../../onesmcp_embeddings_linux/engine.py:314)); любое условие ложно → молчаливое продолжение расчёта.
4. **HTTP-развязка** — 503 `gpu_required` (см. таблицу ниже).
5. **Гибель** — состояние движка не меняется: ни `model_error`, ни флагов; следующий запрос проверится заново, заголовок между запросами не кешируется.

## Бизнес-правила и логика создания и изменения

### Момент включения ворот

- Проверка выполняется на **каждом** запросе к `encode*`/`/v1/embeddings`, а не один раз при загрузке: GPU мог исчезнуть после успешного прогрева, и следующий запрос уже получит 503.
- При `device="auto"` без видеокарты на первом запросе `_device` ещё равно `"auto"` ([`:138`](../../../onesmcp_embeddings_linux/engine.py:138)) — `_check_cpu` его не видит, первый расчёт проходит на CPU ([`_resolve_device`](../../../onesmcp_embeddings_linux/engine.py:325)) и фиксирует `_device = "cpu"` ([`:334`](../../../onesmcp_embeddings_linux/engine.py:334)); с этого момента ворота закрыты для всех без заголовка. На практике «первый» расчёт забирает warm-up ([`warm_up`](../../../onesmcp_embeddings_linux/engine.py:520)), и клиентский трафик застаёт уже закрытые ворота.
- Политика README: `auto` выбирает CUDA, CPU возможен только явно и с разрешающим заголовком ([`README.md:188`](../../../README.md:188)).

### Кросс-энкодер под ворота не попадает

[`_ensure_reranker`](../../../onesmcp_embeddings_linux/engine.py:337) `_check_cpu` не вызывает: при явном `rerank_mode` (не `off`, и не `auto` без CUDA) переоценка молча посчитает на CPU ([`error-codes.md:91`](../protocol/error-codes.md:91)). `gpu_required` поэтому означает «запрещён расчёт **эмбеддингов** на CPU», а не «сервер ничего не считает на процессоре».

### Отражение в HTTP

| Маршрут | Обработчик | Статус | Тело |
| --- | --- | --- | --- |
| `/encode`, `/encode_hybrid` | [`server.py:135-136`](../../../onesmcp_embeddings_linux/server.py:135) | 503 | `{"error": CPU_COMPUTE_FORBIDDEN_MESSAGE, "code": "gpu_required"}` ([`GPU_REQUIRED_CODE`](../../../onesmcp_embeddings_linux/protocol.py:18)) |
| `/rerank` | — | — | породить нельзя; перехватчика нет ([`server.py:157-167`](../../../onesmcp_embeddings_linux/server.py:157)) |
| `/v1/embeddings` | [`server.py:204-208`](../../../onesmcp_embeddings_linux/server.py:204) | 503 | вложенная ошибка: `code = "gpu_required"`, `error_type = "server_error"` ([`send_openai_error`](../../../onesmcp_embeddings_linux/protocol.py:252)) |

Статус именно **503**, а не 4xx: состояние временное — служба «подождёт появления видеокарты» ([`error-codes.md:101`](../protocol/error-codes.md:101): не кэшируйте `gpu_required` как фатальный).

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`EmbeddingsEngine`](./embeddings-engine.md) | единственный производитель (`_check_cpu` в `_ensure_embedder`) | движок → ошибка |
| [`Settings`](../config-runtime/settings.md) | `gpu_required` и `device` — два из трёх условий | конфигурация → ошибка |
| [`ComputeProcessorHeader`](../protocol/compute-processor-header.md) | заголовок `x-onesmcp-compute-processor` снимает запрет per-request | протокол → ошибка |
| [`ProtocolErrorCodes`](../protocol/error-codes.md) | константа `gpu_required` | протокол → ошибка |
| [`ProtocolErrorResponse`](../protocol/protocol-error-response.md) | форма 503-ответа | ошибка → протокол |
| [`EngineSnapshot`](./engine-snapshot.md) | `device: "cpu"` — предвестник срабатывания ворот | данные → прогноз отказа |

## Примеры использования

Отказ на `/encode` (текст — фактический [`CPU_COMPUTE_FORBIDDEN_MESSAGE`](../../../onesmcp_embeddings_linux/protocol.py:25)):

```json
{
  "error": "Серверу нечем считать отпечатки: видеокарта недоступна, а расчёт на процессоре на сервере отменён. Индексация и поиск подождут появления видеокарты.",
  "code": "gpu_required"
}
```

Сознательный CPU-расчёт одним запросом (разрешающий заголовок — [`protocol.py:290`](../../../onesmcp_embeddings_linux/protocol.py:290)):

```bash
curl -sS http://127.0.0.1:8089/encode \
  -H 'Content-Type: application/json' \
  -H 'x-onesmcp-compute-processor: 1' \
  -d '{"texts": ["отпечаток на процессоре"], "batch_size": 8}'
```

Ждать видеокарту перед кампанией (предикат по снимку, а не по 503 вслепую):

```python
import time
import requests

def wait_gpu(base: str, deadline: float = 600.0) -> bool:
    started = time.monotonic()
    while time.monotonic() - started < deadline:
        device = requests.get(f"{base}/stats", timeout=5).json()["device"]
        if device.startswith("cuda"):
            return True
        time.sleep(5)
    return False
```

## Известные ограничения и ловушки

- **Ворота проверяются по `_device`, а не по живому CUDA**: проверка — сравнение строки ([`:311`](../../../onesmcp_embeddings_linux/engine.py:311)); GPU может вернуться, но пока `_device == "cpu"` (модель уже загружена на CPU), отказы продолжатся до перезапуска службы.
- **Первый расчёт при `device="auto"` проскакивает на CPU** до фиксации `_device = "cpu"` ([`:325-334`](../../../onesmcp_embeddings_linux/engine.py:325)) — обычно его поглощает warm-up, но при отключённом/упавшем прогреве один CPU-расчёт случится.
- **`gpu_required` не действует на `/rerank`**: переоценка на CPU выполнится молча ([`error-codes.md:91`](../protocol/error-codes.md:91)) — не считайте флаг тотальным запретом процессорных вычислений.
- **Заголовок — не аутентификация**: любой клиент, знающий `x-onesmcp-compute-processor`, снимает запрет per-request ([`compute-processor-header.md`](../protocol/compute-processor-header.md)).
- **Отказ невидим в снимке**: `CpuComputeForbidden` не пишет `model_error` — в `/stats` останутся только `device: "cpu"` и telemetry-счётчик 503; алерт строится на паре `device` + коды ответов.
- **Расхождение карточки протокола**: пример 503 `gpu_required` в [`protocol-error-response.md:81`](../protocol/protocol-error-response.md:81) приводит другой текст `error`; контракт — `code`, а не формулировка (фактический текст — [`protocol.py:25-29`](../../../onesmcp_embeddings_linux/protocol.py:25)).

## Рекомендации по интеграции

- Ветвитесь по `code: "gpu_required"`, текст не парсите; трактовайте как временный отказ и не кэшируйте фатальность ([`error-codes.md:101`](../protocol/error-codes.md:101)).
- Для bulk-задач проверяйте `device` в [`/stats`](../../../onesmcp_embeddings_linux/server.py:75) до отправки — это дешевле, чем собирать 503; при `device: "cpu"` и `gpu_required` все `encode*` без заголовка обречены.
- Если CPU-расчёт допустим как fallback — выключите `gpu_required` на сервере ([`Settings`](../config-runtime/settings.md)), а не расставляйте заголовок во все клиенты: заголовок уместен для редких осознанных запросов.
- После починки GPU помните: уже загруженная на CPU модель не «переедет» на CUDA — планируйте перезапуск службы и сверяйтесь с `device` в снимке.
- Держите клиентский таймаут и ретраи для 503 общими с [`BusyError`](./busy-error.md): статус один, стратегия — backoff с джиттером ([`README.md:179`](../../../README.md:179)).

## Открытые вопросы

- Не распространять ли `_check_cpu` на [`_ensure_reranker`](../../../onesmcp_embeddings_linux/engine.py:337), чтобы `gpu_required` стал честным запретом любых CPU-расчётов?
- Не проверять ли фактическую доступность CUDA (или `_resolve_device`), а не строковое `_device`, чтобы ворота открывались сразу при возвращении GPU без перезапуска?
- Не выставить ли `gpu_required` в [`EngineSnapshot`](./engine-snapshot.md), чтобы клиент мог предсказать отказ до отправки запроса?

## См. также

- [`EmbeddingsEngine`](./embeddings-engine.md) — `_check_cpu` в составе ленивой инициализации.
- [`ComputeProcessorHeader`](../protocol/compute-processor-header.md) — разрешающий заголовок.
- [`ProtocolErrorCodes`](../protocol/error-codes.md) — `gpu_required` и его ловушки.
- [`ProtocolErrorResponse`](../protocol/protocol-error-response.md) — форма 503-ответа.
- [`Settings`](../config-runtime/settings.md) — `gpu_required`, `device`.
- [Реестр моделей](../../README.md).
