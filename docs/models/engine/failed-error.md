# FailedError

> **Категория:** бизнес · **Слой:** движок · **Исходник:** [`FailedError`](../../../onesmcp_embeddings_linux/engine.py:44)

## Назначение

Доменное исключение «внутренний сбой расчёта»: любое не-доменное исключение, случившееся внутри вычислительного пайплайна [`EmbeddingsEngine`](./embeddings-engine.md), переводится в `FailedError` с коротким русским текстом из [`_explain`](../../../onesmcp_embeddings_linux/engine.py:541). Клиент никогда не видит сырой ML-трейсбек и не зависит от типов `torch`/`FlagEmbedding`: наружу уходит только человекочитаемое сообщение, а HTTP-код всегда один — 500 `engine_failed`. Оригинальная причина сохраняется только как `__cause__` ([`from error`](../../../onesmcp_embeddings_linux/engine.py:306)).

## Область применения

Единственное место рождения — контекстный менеджер [`_translated`](../../../onesmcp_embeddings_linux/engine.py:296), оборачивающий расчёты в [`encode`](../../../onesmcp_embeddings_linux/engine.py:367), [`encode_hybrid`](../../../onesmcp_embeddings_linux/engine.py:391) и [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:429). До HTTP долетает из `encode*` и перехватывается в [`_encode`](../../../onesmcp_embeddings_linux/server.py:137) и [`_openai_embeddings`](../../../onesmcp_embeddings_linux/server.py:209). Из `rerank_many` он перехвачен заранее ([`:444`](../../../onesmcp_embeddings_linux/engine.py:444)) — обработчик [`server.py:165`](../../../onesmcp_embeddings_linux/server.py:165) остаётся страховкой.

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| [`message`](../../../onesmcp_embeddings_linux/engine.py:44) | `str` | всегда (позиционный) | — | ровно один из двух текстов [`_explain`](../../../onesmcp_embeddings_linux/engine.py:541) (см. таблицу ниже) | в `args[0]`; в HTTP уходит как `error` без изменений | расшифрованная причина сбоя |
| `__cause__` | `BaseException \| None` | всегда | `None` | исходное исключение | установлено связыванием [`from error`](../../../onesmcp_embeddings_linux/engine.py:306); наружу не сериализуется | оригинальная ML-ошибка для трейсбека на сервере |

Наследуется от `RuntimeError` ([`:44`](../../../onesmcp_embeddings_linux/engine.py:44)); тела класса нет (`pass`) — структурированных полей, в отличие от [`BusyError.holder`](./busy-error.md), нет.

## Валидация

Конструктор ничего не проверяет. Единственная гарантия содержания — [`_explain`](../../../onesmcp_embeddings_linux/engine.py:541): текст сообщения всегда принадлежит одному из двух классов (ниже), поэтому клиент может различать «нет файлов весов» и «прочий сбой» даже при одном HTTP-коде — но только по тексту, что нежелательно (см. «Рекомендации»).

## Жизненный цикл

1. **Сбой** — внутри блока `with self._translated(...)` вспыхивает любое исключение, кроме [`BusyError`](./busy-error.md) и [`CpuComputeForbidden`](./cpu-compute-forbidden.md) (они проходят насквозь, [`:300-301`](../../../onesmcp_embeddings_linux/engine.py:300)).
2. **Расшифровка** — [`_explain(error)`](../../../onesmcp_embeddings_linux/engine.py:541) сводит причину к одному русскому тексту ([`:303`](../../../onesmcp_embeddings_linux/engine.py:303)).
3. **Учёт** — при `marks_model=True` текст пишется в [`_model_error`](../../../onesmcp_embeddings_linux/engine.py:304-305) и становится виден в [`model_error`](../../../onesmcp_embeddings_linux/engine.py:151) снимка.
4. **Бросок** — `raise FailedError(explained) from error` ([`:306`](../../../onesmcp_embeddings_linux/engine.py:306)).
5. **Развязка** — 500 `engine_failed` (для `/rerank` — проглочен до HTTP); `__cause__` живёт до сборки мусора.
6. **Забвение** — следующий успешный `encode*` очищает `_model_error` ([`:379`](../../../onesmcp_embeddings_linux/engine.py:379)); сам объект исключения не сохраняется.

## Бизнес-правила и логика создания и изменения

### Два класса сообщений (`_explain`)

| Триггер | Сообщение |
| --- | --- |
| в `str(error).lower()` есть маркер `"offline mode"`, `"local_files_only"`, `"cached files"` или `"entrynotfound"`, либо имя класса исключения — `LocalEntryNotFoundError` / `EntryNotFoundError` ([`:543-546`](../../../onesmcp_embeddings_linux/engine.py:543)) | [`MODEL_FILES_MISSING_MESSAGE`](../../../onesmcp_embeddings_linux/engine.py:32): «Файлов модели поиска нет в кэше, а скачивать их службе запрещено. Загрузите модели заранее в HF_HOME и перезапустите службу.» |
| всё остальное ([`:548`](../../../onesmcp_embeddings_linux/engine.py:548)) | «Расчёт векторов упал внутри службы: {`type(error).__name__'}.» — имя класса оригинальной ошибки вшито в текст |

### Флаг `marks_model` — кто имеет право пачкать `model_error`

| Вызов | `marks_model` | Эффект при сбое |
| --- | --- | --- |
| [`encode` / `encode_hybrid`](../../../onesmcp_embeddings_linux/engine.py:367) | `True` (по умолчанию) | `_model_error` заполнен → `model_error` в [`EngineSnapshot`](./engine-snapshot.md); следующий успех очистит ([`:378-379`](../../../onesmcp_embeddings_linux/engine.py:378)) |
| [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:429) | `False` | `model_error` эмбеддера не трогается: падение кросс-энкодера — не болезнь эмбеддера |

### Проглатывание на `/rerank`

`FailedError` из расчёта кросс-энкодера ловится самим [`rerank_many`](../../../onesmcp_embeddings_linux/engine.py:444-447): `log.warning("реранкинг недоступен: %s", error)`, липкий [`_reranker_failed = True`](../../../onesmcp_embeddings_linux/engine.py:446) и `(None, False)` → HTTP 200 с `available: false`. Исключение из подготовки модели ([`:421-424`](../../../onesmcp_embeddings_linux/engine.py:421)) даёт тот же исход. Поэтому 500 `engine_failed` на `/rerank` практически недостижим, и, как зафиксировано в [`error-codes.md:92`](../protocol/error-codes.md:92), `engine_failed` на `/rerank` не означает смерть эмбеддера.

### Отражение в HTTP

| Маршрут | Обработчик | Статус | Тело |
| --- | --- | --- | --- |
| `/encode`, `/encode_hybrid` | [`server.py:137-138`](../../../onesmcp_embeddings_linux/server.py:137) | 500 | `{"error": message, "code": "engine_failed"}` ([`ENGINE_FAILED_CODE`](../../../onesmcp_embeddings_linux/protocol.py:19)) |
| `/rerank` | [`server.py:165-166`](../../../onesmcp_embeddings_linux/server.py:165) | 500 | та же форма; страховочный путь (см. выше) |
| `/v1/embeddings` | [`server.py:209-213`](../../../onesmcp_embeddings_linux/server.py:209) | 500 | вложенная ошибка `code = "engine_failed"`, `error_type = "server_error"` ([`send_openai_error`](../../../onesmcp_embeddings_linux/protocol.py:252)) |

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`EmbeddingsEngine`](./embeddings-engine.md) | единственный производитель (`_translated`) | движок → ошибка |
| [`EngineSnapshot`](./engine-snapshot.md) | `model_error` хранит текст последнего сбоя эмбеддера | ошибка → данные |
| [`ProtocolErrorCodes`](../protocol/error-codes.md) | константа `engine_failed` для всех трёх маршрутов | протокол → ошибка |
| [`ProtocolErrorResponse`](../protocol/protocol-error-response.md) | форма 500-ответа native-маршрутов | ошибка → протокол |
| [`Settings`](../config-runtime/settings.md) | `model`, `auto_download`, `hf_home` определяют, возникнет ли класс «нет файлов» | конфигурация → ошибка |
| [`DownloadCli`](../model-files/download-cli.md) | штатный способ долечить класс `MODEL_FILES_MISSING_MESSAGE` | инструмент → ремонт |

## Примеры использования

500 на `/encode` — весов нет в кэше, скачивание запрещено ([`engine.py:32-35`](../../../onesmcp_embeddings_linux/engine.py:32)):

```json
{
  "error": "Файлов модели поиска нет в кэше, а скачивать их службе запрещено. Загрузите модели заранее в HF_HOME и перезапустите службу.",
  "code": "engine_failed"
}
```

500 прочего сбоя — имя оригинального класса вшито в текст ([`engine.py:548`](../../../onesmcp_embeddings_linux/engine.py:548)):

```json
{
  "error": "Расчёт векторов упал внутри службы: OutOfMemoryError.",
  "code": "engine_failed"
}
```

Разбор 500 клиентом по `model_error` из [`/stats`](../../../onesmcp_embeddings_linux/server.py:75):

```python
import requests

def diagnose_500(base: str) -> str:
    stats = requests.get(f"{base}/stats", timeout=5).json()
    err = stats["model_error"]
    if err is None:
        return "сбой одноразовый — model_error уже очищен успехом или не писался"
    if "нет в кэше" in err:
        return "долечить веса: python -m onesmcp_embeddings_linux.download (см. download-cli)"
    return f"внутренний сбой, чинить на сервере: {err}"
```

## Известные ограничения и ловушки

- **Один код на два разных мира**: и «нет весов» (ремонт — [`DownloadCli`](../model-files/download-cli.md) + рестарт), и «упало внутри» (чинить кодом/железом) приходят как `engine_failed`; различить их можно только подстрокой в `error`.
- **Текст — не контракт**: в общий класс вшито `type(error).__name__` ([`:548`](../../../onesmcp_embeddings_linux/engine.py:548)) — апгрейд библиотек меняет строки; ветвиться надо по `code`, как советует [`error-codes.md:98`](../protocol/error-codes.md:98).
- **`/rerank` почти никогда не отдаст 500**: сбой кросс-энкодера превращается в 200 `available: false` ([`:444-447`](../../../onesmcp_embeddings_linux/engine.py:444)); не ждите `engine_failed` как сигнал «кросс-энкодер умер» — смотрите `reranker_loaded` в снимке.
- **Оригинальный traceback не логируется на маршрутах**: `_translated` сохраняет только короткий текст ([`:303`](../../../onesmcp_embeddings_linux/engine.py:303)), а обработчики `server.py` при 500 лишь отправляют тело — трейсбек виден только в warm-up, где он логируется с исключением ([`CHANGELOG.md:40`](../../../CHANGELOG.md:40)).
- **`_model_error` — «последний known bad», а не «сейчас плохо»**: поле живёт до первого успеха ([`:379`](../../../onesmcp_embeddings_linux/engine.py:379)); при нулевом трафике служба может быть здорова, но показывать вчерашнюю ошибку.
- **Распознавание «нет весов» — по маркерам текста и имени класса** ([`:543-546`](../../../onesmcp_embeddings_linux/engine.py:543)): переименование классов в `huggingface_hub` или иной текст деградирует сообщение до общего класса.

## Рекомендации по интеграции

- При 500 `engine_failed` читайте `model_error` в [`/stats`](../../../onesmcp_embeddings_linux/server.py:75): текст «нет в кэше» — операционный ремонт (загрузить веса в `HF_HOME`, перезапустить; см. [`DownloadCli`](../model-files/download-cli.md)), прочие тексты — инцидент на сервере.
- Не ретрайте `engine_failed` агрессивно: `MODEL_FILES_MISSING_MESSAGE` не пройдёт сам, а `OutOfMemoryError` повтором только усилит нагрузку на занятый GPU.
- После ремонта веса проверяйте readiness по `model_loaded: true` и пустому `model_error`, а не по отсутствию 503/500.
- Наблюдайте `reranker_loaded` и лог `реранкинг недоступен` — это единственный видимый сигнал липкой смерти кросс-энкодера (`_reranker_failed` сбрасывается только рестартом).
- Заложите алерт на содержимое `model_error` (подстрока «нет в кэше») — это упреждающий сигнал о неверной подготовке `HF_HOME`/`auto_download`.

## Открытые вопросы

- Не ввести ли отдельный код (например, `model_files_missing`) вместо различения по тексту — сейчас оба класса скрыты под `engine_failed`?
- Не должен ли `_translated` логировать оригинальный traceback на уровне ERROR (сейчас — только в warm-up), чтобы 500 на маршрутах были расследуемы?
- Стоит ли выставлять липкий `_reranker_failed` в снимок отдельным полем, чтобы `reranker_loaded: false` различал «ещё не загружен» и «умер навсегда»?

## См. также

- [`EmbeddingsEngine`](./embeddings-engine.md) — `_translated` и пайплайны, где рождается ошибка.
- [`EngineSnapshot`](./engine-snapshot.md) — поле `model_error`.
- [`ProtocolErrorCodes`](../protocol/error-codes.md) — `engine_failed` и его ловушки.
- [`ProtocolErrorResponse`](../protocol/protocol-error-response.md) — форма 500-ответа.
- [`DownloadCli`](../model-files/download-cli.md) — ремонт класса «нет файлов весов».
- [Реестр моделей](../../README.md).
