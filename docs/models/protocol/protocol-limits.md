# ProtocolLimits

> **Категория:** данные · **Слой:** протокол · **Исходник:** [`MAX_TEXTS`](../../../onesmcp_embeddings_linux/protocol.py:13)

## Назначение

Три модульные константы, ограничивающие размер входящего запроса службы: число текстов, размер одного текста и размер незапечатанного тела HTTP. Без них один запрос мог бы забрать всю память процесса и сорвать прогрев ML-моделей; все отказы «слишком много» собираются из этих значений.

## Область применения

Константы объявлены в теле модуля [`protocol.py`](../../../onesmcp_embeddings_linux/protocol.py:13) при импорте и не меняются в рантайме. Читаются:

- [`read_raw`](../../../onesmcp_embeddings_linux/protocol.py:111) — потолок `MAX_PLAIN_BODY` для chunked ([`:128`](../../../onesmcp_embeddings_linux/protocol.py:128)) и для `Content-Length` ([`:146`](../../../onesmcp_embeddings_linux/protocol.py:146));
- [`body_json`](../../../onesmcp_embeddings_linux/protocol.py:152) — потолок для разжатого gzip-тела `/rerank` ([`:160`](../../../onesmcp_embeddings_linux/protocol.py:160), [`:163`](../../../onesmcp_embeddings_linux/protocol.py:163));
- [`too_many`](../../../onesmcp_embeddings_linux/protocol.py:93) — сравнение `count <= MAX_TEXTS` ([`:95`](../../../onesmcp_embeddings_linux/protocol.py:95)); вызывается из [`_encode`](../../../onesmcp_embeddings_linux/server.py:114) и [`_rerank`](../../../onesmcp_embeddings_linux/server.py:153).

## Константы

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| [`MAX_TEXTS`](../../../onesmcp_embeddings_linux/protocol.py:13) | `int` | всегда | `2048` | фиксировано | не настраивается окружением | максимум строк в `texts` (`/encode*`) и сумма кандидатов по всем группам (`/rerank`) |
| [`MAX_TEXT_BYTES`](../../../onesmcp_embeddings_linux/protocol.py:14) | `int` | всегда | `2048` | фиксировано | входит только в формулу `MAX_PLAIN_BODY`; отдельной проверки длины текста в коде нет | «размер одного текста» по декларации [`README.md`](../../../README.md:144) |
| [`MAX_PLAIN_BODY`](../../../onesmcp_embeddings_linux/protocol.py:15) | `int` | всегда | `8 388 608` = `2 * MAX_TEXTS * MAX_TEXT_BYTES` | фиксировано | применяется к незапечатанному байтовому телу | потолок сырого и разжатого тела запроса |

## Валидация

Сами константы не валидируются — это литералы. Проверяются только данные против них:

- превышение `MAX_PLAIN_BODY` при чтении chunked → отказ `too_much` «тело запроса больше предела 8388608 байт» ([`protocol.py:128-136`](../../../onesmcp_embeddings_linux/protocol.py:128));
- `Content-Length > MAX_PLAIN_BODY` → тело сливается [`_discard`](../../../onesmcp_embeddings_linux/protocol.py:102) и возвращается тот же отказ ([`:146-148`](../../../onesmcp_embeddings_linux/protocol.py:146));
- разжатое gzip-тело длиннее `MAX_PLAIN_BODY` → «сжатое тело разворачивается сверх предела» ([`:163-164`](../../../onesmcp_embeddings_linux/protocol.py:163));
- `count > MAX_TEXTS` → [`too_many`](../../../onesmcp_embeddings_linux/protocol.py:93) отдаёт «в одном запросе {count} {plural_text(count)}, предел — 2048: нарежьте работу порциями» ([`:96-99`](../../../onesmcp_embeddings_linux/protocol.py:96)).

Граница включительная: `too_many(MAX_TEXTS)` возвращает `None`, `too_many(MAX_TEXTS + 1)` — отказ ([`test_protocol.py:21-25`](../../../tests/test_protocol.py:21)).

## Жизненный цикл

1. **Импорт [`protocol.py`](../../../onesmcp_embeddings_linux/protocol.py:13)** — значения зафиксированы в bytecode, пересчёта нет.
2. **Работа** — только чтение из потоков HTTP; мутаций нет, блокировки не нужны.
3. **Изменение** — только правкой исходника и перезапуском; переменных окружения для лимитов не существует.

## Бизнес-правила и логика создания и изменения

- Формула `MAX_PLAIN_BODY = 2 * MAX_TEXTS * MAX_TEXT_BYTES` ([`protocol.py:15`](../../../onesmcp_embeddings_linux/protocol.py:15)) даёт запас ×2 на JSON-обвязку (кавычки, запятые, экранирование) при полном пакете из 2048 текстов по 2048 байт.
- Лимит текстов для `/rerank` считается **по сумме кандидатов всех групп**, а не по числу групп ([`server.py:153`](../../../onesmcp_embeddings_linux/server.py:153)): `too_many(sum(len(group.candidates) for group in groups))`.
- Превышение потолка тела — это не исключение, а **готовый JSON-отказ**: `read_raw`/`body_json` возвращают dict с `code: "too_much"`, а обработчик маршрута пересылает его с 400 ([`server.py:110-111`](../../../onesmcp_embeddings_linux/server.py:110), [`:142-143`](../../../onesmcp_embeddings_linux/server.py:142)).
- Для `Content-Length` тело не бросается недопрочитанным — [`_discard`](../../../onesmcp_embeddings_linux/protocol.py:102) вычитывает его целиком, чтобы keep-alive соединение осталось пригодным для следующего запроса ([`protocol.py:146-147`](../../../onesmcp_embeddings_linux/protocol.py:146)).

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`read_raw`](../../../onesmcp_embeddings_linux/protocol.py:111) | применяет `MAX_PLAIN_BODY` к сырому и gzip-телу | лимиты → чтение |
| [`EncodeRequest`](./encode-request.md) | `too_many(len(texts))` на входе `/encode*` | лимиты → парсер |
| [`RerankRequest`](./rerank-request.md) | `too_many(Σ кандидатов)` на входе `/rerank` | лимиты → парсер |
| [`ProtocolErrorResponse`](./protocol-error-response.md) | `too_much` — форма отказа при превышении | лимиты → отказ |
| [`ProtocolErrorCodes`](./error-codes.md) | `TOO_MUCH_CODE` — код этих отказов | лимиты → коды |
| [`_Handler`](../../../onesmcp_embeddings_linux/server.py:43) | маршруты, вызывающие проверки лимитов | лимиты → сервер |

## Примеры использования

Граница лимита ([`test_protocol.py:21-25`](../../../tests/test_protocol.py:21)):

```python
from onesmcp_embeddings_linux.protocol import MAX_TEXTS, too_many

assert too_many(MAX_TEXTS) is None          # ровно 2048 — проходит
body = too_many(MAX_TEXTS + 1)              # 2049 — отказ
assert body["code"] == "too_much"
```

Зонды самопроверки ([`selftest.py:43-46`](../../../scripts/selftest.py:43)):

```bash
python3 scripts/selftest.py http://127.0.0.1:60174
# /encode {"texts": ["x"] * 2049}                    -> 400 too_much (2049 текстов)
# /rerank {"query": "q", "candidates": [["a","x"]] * 2049} -> 400 too_much
# /encode {"texts": ["x" * 9_000_000]}               -> 400 too_much (тело > MAX_PLAIN_BODY)
```

Эталонный запрос остаётся далеко внутри лимитов ([`verify.py:33-34`](../../../scripts/verify.py:33)): два текста по ~50 байт, `batch_size: 8`.

## Известные ограничения и ловушки

- **`MAX_TEXT_BYTES` никем не проверяется напрямую.** README декларирует «2048 байт на текст» ([`README.md:144`](../../../README.md:144), [`:343`](../../../README.md:343)), но в коде константа участвует только в формуле `MAX_PLAIN_BODY` ([`protocol.py:15`](../../../onesmcp_embeddings_linux/protocol.py:15)). Один текст в 9 МБ ([`selftest.py:46`](../../../scripts/selftest.py:46)) отклоняется как **переполнение тела**, а не как «длинный текст»; текст в 3 КБ пройдёт, если тело целиком ≤ 8 МБ.
- **Лимиты не настраиваются**: ни переменных окружения, ни параметров конструктора; изменение требует правки [`protocol.py`](../../../onesmcp_embeddings_linux/protocol.py:13).
- **Для `/rerank` лимит суммарный**: 100 групп по 21 кандидату — это 2100 кандидатов → отказ, хотя «запросов переоценки» всего 100.
- **gzip не увеличивает потолок**: разжатое тело тоже меряется `MAX_PLAIN_BODY` ([`protocol.py:163`](../../../onesmcp_embeddings_linux/protocol.py:163)); zip-бомба останавливается на чтении `MAX_PLAIN_BODY + 1` байта ([`:160`](../../../onesmcp_embeddings_linux/protocol.py:160)).

## Рекомендации по интеграции

- Режьте пакеты **до** отправки: держите `len(texts) ≤ 2048` с запасом; при неизвестном объёме ориентируйтесь на 2048 текстов ≤ 2 КБ каждый — это ровно потолок формулы.
- Получив 400 с `code: "too_much"`, не ретрайте тот же payload — дробите ([`error-codes.md`](./error-codes.md): `too_much` не retryable).
- Для `/rerank` следите за суммой кандидатов по всем группам батча, а не за размером каждой группы.
- Не отправляйте сжатие на `/encode*`: gzip принимается только `/rerank` ([`body_json`](../../../onesmcp_embeddings_linux/protocol.py:152)); на `/encode` заголовок `Content-Encoding` игнорируется ([`parse_json`](../../../onesmcp_embeddings_linux/protocol.py:172)).

## Открытые вопросы

- Реализовать ли фактическую проверку `MAX_TEXT_BYTES` на каждый элемент `texts` (сейчас — только декларация в [`README.md:144`](../../../README.md:144)), или признать константу внутренним множителем `MAX_PLAIN_BODY` и убрать обещание из README?
- Нужна ли настройка лимитов через окружение для башен с малыми GPU (сейчас значения жёстко зашиты)?

## См. также

- [./error-codes.md](./error-codes.md) — коды отказов, включая `too_much`.
- [`read_raw` и `body_json`](../../../onesmcp_embeddings_linux/protocol.py:111) — чтение тела с потолком `MAX_PLAIN_BODY`.
- [./encode-request.md](./encode-request.md) — парсер `/encode`, где проверяется `MAX_TEXTS`.
- [./rerank-request.md](./rerank-request.md) — суммарная проверка кандидатов `/rerank`.
- [../../../README.md](../../../README.md) — «Ограничения протокола» ([`:340-346`](../../../README.md:340)).
- [../../README.md](../../README.md) — обзор архитектуры и правила навигации.
