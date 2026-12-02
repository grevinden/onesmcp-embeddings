# DashboardClient

> **Категория:** бизнес · **Слой:** телеметрия и операции · **Исходник:** [`DASHBOARD_HTML`](../../../onesmcp_embeddings_linux/dashboard.py:4)

## Назначение

Браузерный клиент наблюдения за службой: одностраничный дашборд, зашитый в Python-строку [`DASHBOARD_HTML`](../../../onesmcp_embeddings_linux/dashboard.py:4) (литерал [`:4-272`](../../../onesmcp_embeddings_linux/dashboard.py:4)) и отдаваемый одним HTTP-ответом — без сборки, CDN и внешних библиотек ([`README.md:97`](../../../README.md:97)). JS страницы — IIFE ([`:92-268`](../../../onesmcp_embeddings_linux/dashboard.py:92)) — опрашивает `GET /metrics?window=<N>` каждые 2 с ([`:142`](../../../onesmcp_embeddings_linux/dashboard.py:142), [`:267`](../../../onesmcp_embeddings_linux/dashboard.py:267)) и обновляет статус-пилю, девять карточек, панель скачивания моделей, Canvas-график и таблицу маршрутов.

## Область применения

- Человек-оператор в браузере: `http://127.0.0.1:60174/` ([`README.md:91`](../../../README.md:91)); маршруты `GET /` и `/dashboard` отдают одну и ту же страницу ([`server.py:58-59`](../../../onesmcp_embeddings_linux/server.py:58), равенство проверено тестом [`test_telemetry.py:65-67`](../../../tests/test_telemetry.py:65)).
- Ответ формирует [`send_text`](../../../onesmcp_embeddings_linux/protocol.py:73) с `Content-Type: text/html; charset=utf-8` по умолчанию ([`protocol.py:78`](../../../onesmcp_embeddings_linux/protocol.py:78)).
- Единственный источник данных — [`MetricsPayload`](./metrics-payload.md) ([`server.py:60-74`](../../../onesmcp_embeddings_linux/server.py:60)); клиент ничего не считает, только форматирует.
- Машинному потребителю страница не предназначена: внешнему мониторингу — напрямую [`/metrics`](./metrics-payload.md).

## Атрибуты

Состояние замкнуто в IIFE и объявлено одной строкой [`let windowSec = 300, paused = false, history = [], lastPoint = null;`](../../../onesmcp_embeddings_linux/dashboard.py:97):

| Поле | Тип | По умолчанию | Изменяется | Назначение |
| --- | --- | --- | --- | --- |
| `windowSec` | `number` | `300` | кнопки `data-window` 60/300/900 ([`:72-74`](../../../onesmcp_embeddings_linux/dashboard.py:72), обработчик [`:255-260`](../../../onesmcp_embeddings_linux/dashboard.py:255)) | параметр `window` запроса |
| `paused` | `boolean` | `false` | кнопка «пауза» ([`:75`](../../../onesmcp_embeddings_linux/dashboard.py:75), [`:261-264`](../../../onesmcp_embeddings_linux/dashboard.py:261)) | пропуск `refresh()` в интервале |
| `history` | `array` | `[]` | `metrics.history \|\| []` ([`:185`](../../../onesmcp_embeddings_linux/dashboard.py:185)) | ряд точек графика |
| `lastPoint` | `object \| null` | `null` | `mousemove` по canvas ([`:246`](../../../onesmcp_embeddings_linux/dashboard.py:246)) | присваивается, но нигде не читается |

DOM-узлы страницы и код их наполнения:

| Узел | Разметка | Заполнение |
| --- | --- | --- |
| пилю `#status` | [`:49`](../../../onesmcp_embeddings_linux/dashboard.py:49) | таблица «Логика статус-пили» |
| карточки `#model`/`#reranker`/`#device`/`#busy` | [`:57-60`](../../../onesmcp_embeddings_linux/dashboard.py:57) | [`:161-164`](../../../onesmcp_embeddings_linux/dashboard.py:161) |
| карточки `#requests`/`#errors`/`#avg`/`#p95`/`#gpu` | [`:61-65`](../../../onesmcp_embeddings_linux/dashboard.py:61) | [`:165-170`](../../../onesmcp_embeddings_linux/dashboard.py:165) |
| панель `#download-panel` | [`:52-55`](../../../onesmcp_embeddings_linux/dashboard.py:52) | `renderDownloads()` ([`:113-138`](../../../onesmcp_embeddings_linux/dashboard.py:113)) |
| таблица `#routes` | [`:87`](../../../onesmcp_embeddings_linux/dashboard.py:87) | [`:173-184`](../../../onesmcp_embeddings_linux/dashboard.py:173) |
| `#chart` + `#tooltip` | [`:81`](../../../onesmcp_embeddings_linux/dashboard.py:81) | `draw()` ([`:194-237`](../../../onesmcp_embeddings_linux/dashboard.py:194)), tooltip ([`:239-253`](../../../onesmcp_embeddings_linux/dashboard.py:239)); серии: `requests` — `#58a6ff` ([`:231`](../../../onesmcp_embeddings_linux/dashboard.py:231)), `avg_ms` — `#d29922` ([`:232`](../../../onesmcp_embeddings_linux/dashboard.py:232)) |

Транспорт: [`fetch('/metrics?window=' + windowSec, {cache: 'no-store'})`](../../../onesmcp_embeddings_linux/dashboard.py:142); период жёстко `setInterval(..., 2000)` ([`:267`](../../../onesmcp_embeddings_linux/dashboard.py:267)); первый `refresh()` — сразу при загрузке ([`:266`](../../../onesmcp_embeddings_linux/dashboard.py:266)); `resize` перерисовывает график ([`:265`](../../../onesmcp_embeddings_linux/dashboard.py:265)).

## Валидация

- Клиент ничего не валидирует: блоки ответа подстрахованы значениями по умолчанию — `data.stats || {}` ([`:144`](../../../onesmcp_embeddings_linux/dashboard.py:144)), `data.telemetry || {}` ([`:145`](../../../onesmcp_embeddings_linux/dashboard.py:145)), `stats.gpu_memory || {}` ([`:146`](../../../onesmcp_embeddings_linux/dashboard.py:146)), `stats.download || []` ([`:147`](../../../onesmcp_embeddings_linux/dashboard.py:147)).
- HTTP-статус не проверяется (`response.ok` не читается, [`:142-143`](../../../onesmcp_embeddings_linux/dashboard.py:142)): 404/500 с не-JSON телом попадает в общий `catch` ([`:187-191`](../../../onesmcp_embeddings_linux/dashboard.py:187)) и отображается как «нет связи».
- Границы окна (1..3600) применяет сервер ([`telemetry.py:39`](../../../onesmcp_embeddings_linux/telemetry.py:39)); клиент их не знает и не ограничивает.
- Малоданные: при `history.length < 2` вместо графика рисуется подпись «данных пока мало» ([`:208-210`](../../../onesmcp_embeddings_linux/dashboard.py:208)).
- Форматтеры терпимы к `null`: `fmt` → «—» ([`:99`](../../../onesmcp_embeddings_linux/dashboard.py:99)); `mib(bytes)` = `(bytes / 1048576).toFixed(0) + ' MiB'`, при `null` → «—» ([`:100`](../../../onesmcp_embeddings_linux/dashboard.py:100)); применяется в подписи скачивания ([`:108`](../../../onesmcp_embeddings_linux/dashboard.py:108)) и в карточке видеопамяти ([`:170`](../../../onesmcp_embeddings_linux/dashboard.py:170)).

## Жизненный цикл

1. **Загрузка страницы** — браузер получает `DASHBOARD_HTML` одним ответом ([`server.py:58-59`](../../../onesmcp_embeddings_linux/server.py:58)); пилю статично показывает «подключение…» ([`:49`](../../../onesmcp_embeddings_linux/dashboard.py:49)).
2. **Первый опрос** — `refresh()` немедленно при старте скрипта ([`:266`](../../../onesmcp_embeddings_linux/dashboard.py:266)).
3. **Цикл** — `setInterval` каждые 2 с зовёт `refresh()`, если `paused === false` ([`:267`](../../../onesmcp_embeddings_linux/dashboard.py:267)).
4. **Смена окна** — клик по кнопке 1/5/15 мин меняет `windowSec` и сразу зовёт `refresh()` ([`:255-260`](../../../onesmcp_embeddings_linux/dashboard.py:255)).
5. **Пауза** — переключает `paused`, кнопка меняет подпись «пауза»/«продолжить» ([`:261-264`](../../../onesmcp_embeddings_linux/dashboard.py:261)); данные не замораживаются — `history` просто перестаёт обновляться.
6. **Ошибка** — сетевой сбой или не-JSON → `catch`: пилю «нет связи» (`pill bad`), текст исключения в `#error` ([`:187-191`](../../../onesmcp_embeddings_linux/dashboard.py:187)); цикл продолжается.
7. **Закрытие вкладки** — состояние живёт только в памяти страницы; после перезагрузки снова `windowSec = 300`, `paused = false`.

## Бизнес-правила и логика создания и изменения

- Клиент не является Python-классом: это текст внутри [`DASHBOARD_HTML`](../../../onesmcp_embeddings_linux/dashboard.py:4); любое изменение — правка строкового литерала, рестарт службы и пересборка пакета.
- `loading` — первый элемент `stats.download` со статусом `downloading`/`checking`/`pending` ([`:148-149`](../../../onesmcp_embeddings_linux/dashboard.py:148)); если такого нет — `undefined`, и пилю переходит к следующим условиям.
- Текст пили ([`:152-157`](../../../onesmcp_embeddings_linux/dashboard.py:152)) и её CSS-класс ([`:158-159`](../../../onesmcp_embeddings_linux/dashboard.py:158)) — две независимые цепочки тернарных операторов.

### Логика статус-пили

Приоритет сверху вниз; первое совпавшее условие задаёт текст и класс:

| Условие | Текст | CSS-класс | Источник полей | Строка кода |
| --- | --- | --- | --- | --- |
| 1. `stats.model_error` | «ошибка модели» | `pill bad` | [`engine.py:151`](../../../onesmcp_embeddings_linux/engine.py:151) | [`dashboard.py:152`, `:158`](../../../onesmcp_embeddings_linux/dashboard.py:152) |
| 2. `loading.status === 'downloading'` | «загрузка моделей N%» (`Math.round(loading.percent \|\| 0)`) | `pill warn` | [`engine.py:154`](../../../onesmcp_embeddings_linux/engine.py:154) | [`:148-149`, `:153-154`, `:159`](../../../onesmcp_embeddings_linux/dashboard.py:148) |
| 3. `loading.status` = `checking`/`pending` | «проверка моделей» | `pill warn` | [`engine.py:154`](../../../onesmcp_embeddings_linux/engine.py:154) | [`:148-149`, `:155`, `:159`](../../../onesmcp_embeddings_linux/dashboard.py:148) |
| 4. `stats.busy_with` | «занят: X» | `pill warn` | [`engine.py:150`](../../../onesmcp_embeddings_linux/engine.py:150) | [`:156`, `:159`](../../../onesmcp_embeddings_linux/dashboard.py:156) |
| 5. `stats.model_loaded` | «готов» | `pill` | [`engine.py:146`](../../../onesmcp_embeddings_linux/engine.py:146) | [`:157`, `:159`](../../../onesmcp_embeddings_linux/dashboard.py:157) |
| 6. иначе | «прогрев» | `pill` | — | [`:157`, `:159`](../../../onesmcp_embeddings_linux/dashboard.py:157) |
| 7. исключение в `refresh()` (сеть или JSON) | «нет связи» | `pill bad` | — | [`:187-190`](../../../onesmcp_embeddings_linux/dashboard.py:187) |
| 8. до первого ответа (статическая разметка) | «подключение…» | `pill` | — | [`:49`](../../../onesmcp_embeddings_linux/dashboard.py:49) |

- Панель скачивания скрыта, когда `stats.download` пуст ([`:116`](../../../onesmcp_embeddings_linux/dashboard.py:116)); заголовок «Загрузка моделей…» — пока есть активный статус, иначе «Модели» ([`:117-118`](../../../onesmcp_embeddings_linux/dashboard.py:117)); полоса краснеет при `status === 'error'` ([`:131`](../../../onesmcp_embeddings_linux/dashboard.py:131)), ширина зажимается 0..100 % ([`:133`](../../../onesmcp_embeddings_linux/dashboard.py:133)).
- Панель «Параметры модели» (`#params`) строится из `stats.model_parameters`: строки идут в фиксированном порядке `paramRows`, булевы значения выводятся как «да»/«нет», `null` — как «—». Если блока нет, показывается «нет данных».
- Подпись элемента скачивания, `downloadLabel()` ([`:102-111`](../../../onesmcp_embeddings_linux/dashboard.py:102)), по приоритету: `error` → «ошибка: …» ([`:104`](../../../onesmcp_embeddings_linux/dashboard.py:104)); `ready` → «уже в кэше»/«скачано» ([`:105`](../../../onesmcp_embeddings_linux/dashboard.py:105)); `local` → «локальный кэш» ([`:106`](../../../onesmcp_embeddings_linux/dashboard.py:106)); `downloading` → `percent%`, а при ненулевом `total` — ещё « · <скачано> / <всего>» в MiB через `mib()` ([`:107-108`](../../../onesmcp_embeddings_linux/dashboard.py:107)); иначе «проверка кэша…» ([`:110`](../../../onesmcp_embeddings_linux/dashboard.py:110)).
- Суффикс « мс» приклеивается даже к `null` ([`:167-168`](../../../onesmcp_embeddings_linux/dashboard.py:167)) — при пустой телеметрии видно «— мс».
- GPU: `gpu.allocated == null` → «нет GPU», иначе `mib(allocated) + ' / ' + mib(total)` ([`:169-170`](../../../onesmcp_embeddings_linux/dashboard.py:169)).

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`MetricsPayload`](./metrics-payload.md) | единственный источник данных | данные → клиент |
| [`EngineSnapshot`](../engine/engine-snapshot.md) | блок `stats` | данные → клиент |
| [`TelemetrySnapshot`](./telemetry-snapshot.md) | блок `telemetry` | данные → клиент |
| [`DownloadStatus`](../engine/download-status.md) | панель скачивания | данные → клиент |
| [`GpuMemorySnapshot`](../engine/gpu-memory-snapshot.md) | карточка «Видеопамять» | данные → клиент |
| [`SystemdUnit`](./systemd-unit.md) | способ запуска наблюдаемой службы | окружение |

## Примеры использования

```bash
# страница отдаётся как есть; 200 и text/html (server.py:58-59, protocol.py:78)
curl -s -o /dev/null -w '%{http_code} %{content_type}\n' http://127.0.0.1:60174/
# 200 text/html; charset=utf-8
```

`curl -sI` (HEAD) вернёт 501: у обработчика только `do_GET` ([`server.py:55`](../../../onesmcp_embeddings_linux/server.py:55)) и `do_POST` ([`:90`](../../../onesmcp_embeddings_linux/server.py:90)), `do_HEAD` в коде отсутствует.

Человеческий сценарий: открыть `http://127.0.0.1:60174/` ([`README.md:91`](../../../README.md:91)), дождаться пилю «готов», переключить период кнопкой «15 мин» ([`dashboard.py:74`](../../../onesmcp_embeddings_linux/dashboard.py:74)).

Фрагмент пили ([`dashboard.py:152-159`](../../../onesmcp_embeddings_linux/dashboard.py:152)):

```js
status.textContent = stats.model_error ? 'ошибка модели'
  : loading ? (loading.status === 'downloading'
      ? 'загрузка моделей ' + Math.round(loading.percent || 0) + '%'
      : 'проверка моделей')
  : stats.busy_with ? 'занят: ' + stats.busy_with
  : stats.model_loaded ? 'готов' : 'прогрев';
status.className = 'pill' + (stats.model_error ? ' bad'
  : (loading || stats.busy_with ? ' warn' : ''));
```

Минимальный ответ `/metrics`, достаточный для пили «прогрев» (полный формат — [`MetricsPayload`](./metrics-payload.md)): `{"stats": {"model_loaded": false}, "telemetry": {"history": []}}`.

## Известные ограничения и ловушки

- **HTML живёт в `.py`** ([`:4-272`](../../../onesmcp_embeddings_linux/dashboard.py:4)): правка страницы требует рестарта службы и пересборки пакета.
- **`innerHTML` с маршрутом без экранирования** ([`:181`](../../../onesmcp_embeddings_linux/dashboard.py:181)): значение из `by_route` вставляется в таблицу как есть — потенциальный XSS (маршрут произволен, его задаёт сам клиент).
- **`cache: 'no-store'` задан явно** ([`:142`](../../../onesmcp_embeddings_linux/dashboard.py:142)) — опрос не должен попадать в кэш браузера; убирать этот флаг при доработках нельзя.
- **Интервал жёстко 2 с** ([`:267`](../../../onesmcp_embeddings_linux/dashboard.py:267)): не настраивается ни переменной, ни параметром страницы.
- **Окно 900 при 30 бакетах**: сервер не передаёт `buckets` ([`server.py:72`](../../../onesmcp_embeddings_linux/server.py:72)), по умолчанию 30 ([`telemetry.py:38`](../../../onesmcp_embeddings_linux/telemetry.py:38)) — точка графика = 30 с, короткие пики сглаживаются.
- **Дашборд не видит собственную нагрузку**: `/`, `/dashboard`, `/metrics`, `/health`, `/stats`, `/favicon.ico` исключены из телеметрии ([`telemetry.py:12-14`](../../../onesmcp_embeddings_linux/telemetry.py:12), [`:31-32`](../../../onesmcp_embeddings_linux/telemetry.py:31)) — ни сама страница, ни её опросы не попадают в `requests` и `by_route`.
- **Тест проверяет только подстроки** (`"canvas" in page`, `"/metrics" in page`, [`test_telemetry.py:62-63`](../../../tests/test_telemetry.py:62)): поведение JS не тестировалось.
- **`model_error` не меняет HTTP-код**: `/metrics` остаётся 200 ([`server.py:67-69`](../../../onesmcp_embeddings_linux/server.py:67)) — красная пилю видна только человеку.

## Рекомендации по интеграции

- Держать дашборд на `127.0.0.1` (значение `host` по умолчанию, [`config.py:33`](../../../onesmcp_embeddings_linux/config.py:33)): страница раскрывает имена моделей и профиль нагрузки без авторизации.
- Внешнему мониторингу читать [`/metrics`](./metrics-payload.md) напрямую, а не парсить HTML страницы.
- Cold start: следить пилю «загрузка моделей N%» ([`:153-154`](../../../onesmcp_embeddings_linux/dashboard.py:153)) и панелью скачивания; «готов» наступает только после успешного прогрева ([`engine.py:146`](../../../onesmcp_embeddings_linux/engine.py:146)).
- Не снижать интервал опроса ниже 2 с — это штатный ритм, заложенный в [`:267`](../../../onesmcp_embeddings_linux/dashboard.py:267).

## Открытые вопросы

- Экранировать ли маршрут перед вставкой в `innerHTML` ([`:181`](../../../onesmcp_embeddings_linux/dashboard.py:181))?
- Сохранять ли `windowSec` и `paused` в `localStorage`, чтобы они переживали перезагрузку вкладки?
- Делать ли интервал опроса настраиваемым?
- Нужна ли отдельная пилю/карточка статуса кросс-энкодера (сейчас только «загружен/нет», [`:162`](../../../onesmcp_embeddings_linux/dashboard.py:162))?
- Проверять ли `response.ok` и различать HTTP-ошибку и потерю связи в `catch` ([`:187-191`](../../../onesmcp_embeddings_linux/dashboard.py:187))?

## См. также

- [`./metrics-payload.md`](./metrics-payload.md) — формат ответа `/metrics`.
- [`./telemetry-snapshot.md`](./telemetry-snapshot.md) — блок `telemetry` построчно.
- [`../engine/download-status.md`](../engine/download-status.md) — панель скачивания.
- [`../engine/engine-snapshot.md`](../engine/engine-snapshot.md) — блок `stats` построчно.
- [`../config-runtime/settings.md`](../config-runtime/settings.md) — `host`/`port` службы.
- [`docs/README.md`](../../README.md) — обзор архитектуры и реестр моделей.
