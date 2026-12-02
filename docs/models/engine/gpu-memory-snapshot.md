# GpuMemorySnapshot

> **Категория:** данные · **Слой:** движок · **Исходник:** [`EmbeddingsEngine._gpu_memory()`](../../../onesmcp_embeddings_linux/engine.py:233)

## Назначение

Четыре целых числа в байтах — `free`, `total`, `allocated`, `reserved`, — измеряемые на каждый снимок состояния: сколько видеопамяти свободно на устройстве и сколько из этого занимает PyTorch этой службы. Это «приборная панель» для дашборда и алертов: по ней видно, не сидит ли служба на грани OOM и не чужая ли нагрузка жрёт VRAM. Отказ измерения утончён в `None` — телеметрия не должна ронять `/stats`.

## Область применения

Вызывается ровно из одного места — [`snapshot()`](../../../onesmcp_embeddings_linux/engine.py:153), то есть на каждый [`/stats`](../../../onesmcp_embeddings_linux/server.py:75) и [`/metrics`](../../../onesmcp_embeddings_linux/server.py:60-74). Дашборд ([`dashboard-client.md`](../telemetry-ops/dashboard-client.md)) выводит блок как индикатор VRAM. Значения нигде не сохраняются и не агрегируются: ряд динамики строит потребитель по своим опросам.

## Атрибуты

| Поле | Тип | Обязательность | По умолчанию | Допустимые значения | Ограничения | Описание |
| --- | --- | --- | --- | --- | --- | --- |
| [`free`](../../../onesmcp_embeddings_linux/engine.py:241) | `int` | всегда | — | байты | уровень **всего устройства**: учитывает чужие процессы | свободно по [`torch.cuda.mem_get_info()`](../../../onesmcp_embeddings_linux/engine.py:239) |
| [`total`](../../../onesmcp_embeddings_linux/engine.py:242) | `int` | всегда | — | байты | константа устройства | весь VRAM GPU |
| [`allocated`](../../../onesmcp_embeddings_linux/engine.py:243) | `int` | всегда | — | байты | уровень **процесса PyTorch** | живые тензоры (веса моделей, батчи) |
| [`reserved`](../../../onesmcp_embeddings_linux/engine.py:244) | `int` | всегда | — | байты | `>= allocated` | кэш-пул allocator'а PyTorch |

Сам снимок — `dict[str, int]` или **`None`**: `None` без CUDA ([`:237-238`](../../../onesmcp_embeddings_linux/engine.py:237)) и при любом исключении внутри замера ([`:246-247`](../../../onesmcp_embeddings_linux/engine.py:246)).

## Валидация

Нет ни схем, ни проверок согласованности: `free + used == total` и `allocated <= reserved` обеспечиваются самим CUDA, не кодом. Ключевая валидационная логика — решение «не показывать ничего»: `torch.cuda.is_available() == False` → `None`, любое исключение (нет драйвера, CUDA в битом состоянии после OOM) → `None` ([`:246-247`](../../../onesmcp_embeddings_linux/engine.py:246)). Потребитель обязан обрабатывать `null`.

## Жизненный цикл

1. **Импорт** — `import torch` внутри метода ([`:235`](../../../onesmcp_embeddings_linux/engine.py:235)): без torch на CPU-развёртываниях это дешёвый `None`.
2. **Замер** — `mem_get_info()` даёт пару `(free, total)` устройства; `memory_allocated()`/`memory_reserved()` — счётчики allocator'а процесса ([`:239-244`](../../../onesmcp_embeddings_linux/engine.py:239)).
3. **Упаковка** — четыре `int()`-приведения в dict ([`:240-245`](../../../onesmcp_embeddings_linux/engine.py:240)).
4. **Смерть** — dict живёт до окончания сериализации ответа; следующий вызов измеряет заново, кэша нет.

## Бизнес-правила и логика создания и изменения

- **Два разных уровня в одном dict**: `free`/`total` — про всё GPU (разделяемый ресурс), `allocated`/`reserved` — только про эту службу. Смешивать их нельзя: `total - free` — это VRAM всех процессов на карте, а не только ours.
- **`reserved - allocated` — память, уже удержанная PyTorch «про запас»**: её можно считать доступной этой службе без нового `cudaMalloc`, но не доступной чужим процессам.
- **Измерение синхронно с запросом**: каждый `/stats` — реальный CUDA-вызов; частый опрос добавляет службе работы.
- **`None` — штатное значение на CPU**: отсутствие блока не авария, если `device == "cpu"`; авария — если `device == "cuda"` и вдруг `null` (CUDA умерла после загрузки моделей).
- **Никакой привязки к замку вычислений**: замер идёт из HTTP-потока параллельно расчёту, поэтому `allocated` во время `encode` включает рабочий батч.

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`EngineSnapshot`](./engine-snapshot.md) | единственный вызов — блок `gpu_memory` | данные ← данные |
| [`EmbeddingsEngine`](./embeddings-engine.md) | метод `_gpu_memory` | движок → данные |
| [`Settings`](../config-runtime/settings.md) | `device`/`fp16` определяют ожидаемый профиль памяти | конфигурация → данные |
| [`DashboardClient`](../telemetry-ops/dashboard-client.md) | индикатор VRAM из `/metrics` | данные → дашборд |
| [`MetricsPayload`](../telemetry-ops/metrics-payload.md) | транспорт блока в HTTP | данные → телеметрия |

## Примеры использования

```bash
curl -s http://127.0.0.1:60174/metrics | python3 -c '
import json, sys
gpu = json.load(sys.stdin)["stats"]["gpu_memory"]
if gpu:
    gib = 2**30
    print(f"занято всеми: {(gpu["total"] - gpu["free"]) / gib:.2f} GiB / {gpu["total"] / gib:.2f}")
    print(f"наша служба:  allocated {gpu["allocated"] / gib:.2f}, reserved {gpu["reserved"] / gib:.2f}")
else:
    print("CUDA недоступна — блок gpu_memory: null")
'
```

```json
{"gpu_memory": {"free": 6442450944, "total": 8589934592, "allocated": 1811939328, "reserved": 2147483648}}
```

Интерпретация для bge-m3 в fp16 + кросс-энкодер: `allocated` ≈ 2.3 GiB (веса) + батч; `reserved` обычно на 10–20 % выше из-за кэша allocator'а; `total - free - reserved` — чужие процессы.

## Известные ограничения и ловушки

- **`free` считает чужие процессы**: на разделяемой карте сосед-тренировка уронит `free` до нуля, и алерт «мало памяти» сработает на соседа, а не на службу.
- **`allocated` ≠ «нужно службе»**: после пикового батча allocator не возвращает память CUDA — `reserved` растёт ступенями и не уменьшается без перезапуска; пилить по нему утечки бессмысленно.
- **`None` неоднозначно**: CPU-развёртывание, отсутствие драйвера и сбой CUDA выглядят одинаково; различает только поле `device` снимка ([`engine-snapshot.md`](./engine-snapshot.md)).
- **Замер вне замка**: значения могут «прыгнуть» между двумя соседними `/stats` просто из-за идущего `encode` — это не шум датчика.
- **Одно GPU**: `mem_get_info()` без аргумента берёт текущее устройство процесса; при нескольких картах снимок молчит про остальные.

## Рекомендации по интеграции

- Порог OOM-алерта стройте по `free` с запасом на максимальный батч: `free < 1.5 GiB` при поисковом трафике — ранний сигнал; `bulk`-индексация поднимает пик.
- Для capacity-планирования сравнивайте `allocated` в простое и под нагрузкой — это реальный размер рабочего набора, а не `reserved`.
- На CPU-фермах не алертите на `gpu_memory == null` вовсе; условие аварии — `device == "cuda" && gpu_memory == null`.
- Частоту опроса держите на уровне 2–5 с (как дашборд): каждый опрос — CUDA-вызов в HTTP-потоке.

## Открытые вопросы

- Стоит ли возвращать `{}` вместо `None` на CPU, чтобы форма ответа была стабильной?
- Нужен ли номер CUDA-устройства в блоке для многотомных/многокарточных развёртываний?
- Не добавить ли `max_memory_allocated` (пик с момента старта) — он дешевле для детекции OOM-тенденций, чем ряд опросов?

## См. также

- [`./engine-snapshot.md`](./engine-snapshot.md) — носитель блока `gpu_memory`.
- [`./embeddings-engine.md`](./embeddings-engine.md) — владелица метода `_gpu_memory`.
- [`../telemetry-ops/metrics-payload.md`](../telemetry-ops/metrics-payload.md) — ответ `/metrics` целиком.
- [`../config-runtime/settings.md`](../config-runtime/settings.md) — `device`, `fp16` — профиль потребления.
- [`../../README.md`](../../README.md) — обзор архитектуры и реестр моделей.
