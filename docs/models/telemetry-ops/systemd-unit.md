# SystemdUnit

> **Категория:** гибрид · **Слой:** телеметрия и операции · **Исходник:** [`onesmcp-embeddings.service`](../../../onesmcp-embeddings.service:1)

## Назначение

Пример пользовательского юнита systemd, запускающего службу эмбеддингов как сервис текущего пользователя: 3 заголовка секций `[Unit]`/`[Service]`/`[Install]` и 10 директив, из них `Environment=` — трижды ([`onesmcp-embeddings.service:3-20`](../../../onesmcp-embeddings.service:3)); строки 1–2 — комментарий-инструкция с командой включения ([`onesmcp-embeddings.service:1-2`](../../../onesmcp-embeddings.service:1)). Юнит фиксирует адрес слушателя (`127.0.0.1:60174`), устройство (`cuda`), команду старта через установленный бинарь и политику рестартов. Это документ-образец: сам по себе он ничего не исполняет, пока не скопирован в `~/.config/systemd/user/` и не включён командами `systemctl --user` ([`onesmcp-embeddings.service:1-2`](../../../onesmcp-embeddings.service:1), [`README.md:202-210`](../../../README.md:202)).

## Область применения

- Постоянная служба на Linux-машине с GPU: установка описана в разделе «systemd (пользовательская служба)» ([`README.md:198-216`](../../../README.md:198)).
- Альтернативы юниту: разовый запуск `uvx` ([`README.md:44-49`](../../../README.md:44)) и Docker-образ ([`README.md:261`](../../../README.md:261), [`Dockerfile`](../../../Dockerfile)); юнит — вариант «постоянно и нативно».
- Наблюдаемый объект — HTTP-служба ([`server.py`](../../../onesmcp_embeddings_linux/server.py)): состояние показывает [`DashboardClient`](./dashboard-client.md), а переменные юнита читает [`Settings`](../config-runtime/settings.md) при импорте [`config.py`](../../../onesmcp_embeddings_linux/config.py).

## Параметры

Все директивы юнита — построчно:

| Секция | Директива | Значение | Смысл |
| --- | --- | --- | --- |
| `[Unit]` | `Description` | `one-s-mcp embeddings (Linux GPU)` ([`:4`](../../../onesmcp-embeddings.service:4)) | подпись в `systemctl status` |
| `[Unit]` | `After` | `network-online.target` ([`:5`](../../../onesmcp-embeddings.service:5)) | порядок запуска после сети; зависимости не объявляет (см. ниже) |
| `[Service]` | `Type` | `simple` ([`:8`](../../../onesmcp-embeddings.service:8)) | systemd считает службу запущенной сразу после старта процесса |
| `[Service]` | `Environment` | `ONESMCP_EMBEDDINGS_HOST=127.0.0.1` ([`:10`](../../../onesmcp-embeddings.service:10)) | слушатель только localhost |
| `[Service]` | `Environment` | `ONESMCP_EMBEDDINGS_PORT=60174` ([`:11`](../../../onesmcp-embeddings.service:11)) | порт совпадает с дефолтом [`config.py:34`](../../../onesmcp_embeddings_linux/config.py:34) |
| `[Service]` | `Environment` | `MCP_EMBEDDINGS_DEVICE=cuda` ([`:12`](../../../onesmcp-embeddings.service:12)) | запрос GPU вместо `auto`; без доступного CUDA движок молча уйдёт на `cpu` ([`engine.py:59-66`](../../../onesmcp_embeddings_linux/engine.py:59)), жёсткий запрет CPU даёт только `ONESMCP_GPU_REQUIRED=1` ([`config.py:37`](../../../onesmcp_embeddings_linux/config.py:37)) |
| `[Service]` | `# Environment` (закомментировано) | `ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD=0` ([`:14`](../../../onesmcp-embeddings.service:14)) | заготовка drop-in: отключить скачивание весов |
| `[Service]` | `ExecStart` | `%h/.local/bin/onesmcp-embeddings-linux` ([`:15`](../../../onesmcp-embeddings.service:15)) | бинарь из `uv tool install`, `%h` — домашний каталог |
| `[Service]` | `Restart` | `on-failure` ([`:16`](../../../onesmcp-embeddings.service:16)) | рестарт при ненулевом выходе/сигнале |
| `[Service]` | `RestartSec` | `5` ([`:17`](../../../onesmcp-embeddings.service:17)) | пауза 5 с перед рестартом |
| `[Install]` | `WantedBy` | `default.target` ([`:20`](../../../onesmcp-embeddings.service:20)) | автозапуск при сессии пользователя (с linger — при загрузке) |

Отсутствуют в файле (в коде отсутствует): `Wants=`, `EnvironmentFile`, `WorkingDirectory`, `StandardOutput`/`SyslogIdentifier`, `TimeoutStartSec`, `MemoryMax`/`CPUQuota`, `KillSignal`, `ExecReload`.

## Валидация

- Юнит не валидируется ни пакетом, ни тестами (в [`tests/`](../../../tests/test_engine.py:1) нет обращений к `.service`); синтаксис проверяет systemd при `daemon-reload`/`enable`.
- Значения переменных проходят через [`_env`](../../../onesmcp_embeddings_linux/config.py:9) (пустая строка = default, [`config.py:9-11`](../../../onesmcp_embeddings_linux/config.py:9)) и [`_env_bool`](../../../onesmcp_embeddings_linux/config.py:14) (truthy — `{"1","true","yes","on"}`, [`config.py:14-18`](../../../onesmcp_embeddings_linux/config.py:14)); `device` нормализуется `.lower()` ([`config.py:24`](../../../onesmcp_embeddings_linux/config.py:24)).

## Жизненный цикл

1. **Установка** — выполняется командой `uv tool install` ([`README.md:54-57`](../../../README.md:54)); исполняемый файл попадает в `%h/.local/bin` ([`onesmcp-embeddings.service:15`](../../../onesmcp-embeddings.service:15), [`README.md:249`](../../../README.md:249)), файл юнита копируется в `~/.config/systemd/user/` ([`README.md:205-206`](../../../README.md:205)).
2. **Регистрация и старт** — `daemon-reload`, затем `enable --now` ([`README.md:207-208`](../../../README.md:207), [`onesmcp-embeddings.service:2`](../../../onesmcp-embeddings.service:2)); `WantedBy=default.target` ([`:20`](../../../onesmcp-embeddings.service:20)) связывает юнит с таргетом.
3. **Автозапуск без входа** — требует `loginctl enable-linger "$USER"` ([`README.md:214-216`](../../../README.md:214)).
4. **Исполнение** — systemd запускает [`ExecStart`](../../../onesmcp-embeddings.service:15); `Type=simple` ([`:8`](../../../onesmcp-embeddings.service:8)) помечает службу активной сразу после fork, НЕ дожидаясь готовности моделей — readiness виден только по `stats.model_loaded` ([`engine.py:146`](../../../onesmcp_embeddings_linux/engine.py:146)) через `/metrics`.
5. **Сбой** — ненулевой выход или сигнал → рестарт через 5 с (`Restart=on-failure`, `RestartSec=5`, [`:16-17`](../../../onesmcp-embeddings.service:16)).
6. **Остановка** — `systemctl --user stop`: `KillSignal` в коде отсутствует, действует сигнал по умолчанию (SIGTERM).

## Бизнес-правила и логика создания и изменения

### Соответствие переменных и Settings

| Переменная | Строка юнита | Поле Settings | Значение по умолчанию в config.py | Эффект |
| --- | --- | --- | --- | --- |
| `ONESMCP_EMBEDDINGS_HOST` | [`:10`](../../../onesmcp-embeddings.service:10) | `host` ([`config.py:33`](../../../onesmcp_embeddings_linux/config.py:33)) | `127.0.0.1` | безопасный локальный режим; наружу — только drop-in `0.0.0.0` ([`:9`](../../../onesmcp-embeddings.service:9), [`README.md:221-230`](../../../README.md:221)) без авторизации ([`README.md:239-241`](../../../README.md:239)) |
| `ONESMCP_EMBEDDINGS_PORT` | [`:11`](../../../onesmcp-embeddings.service:11) | `port` ([`config.py:34`](../../../onesmcp_embeddings_linux/config.py:34)) | `60174` | значение юнита совпадает с дефолтом |
| `MCP_EMBEDDINGS_DEVICE` | [`:12`](../../../onesmcp-embeddings.service:12) | `device` ([`config.py:24`](../../../onesmcp_embeddings_linux/config.py:24)) | `auto` (здесь явно `cuda`, нормализуется `.lower()`) | при отсутствии GPU `_resolve_device()` молча вернёт `cpu` ([`engine.py:59-66`](../../../onesmcp_embeddings_linux/engine.py:59)) |
| `ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD` | [`:14`](../../../onesmcp-embeddings.service:14) (закомментировано) | `auto_download` ([`config.py:41`](../../../onesmcp_embeddings_linux/config.py:41)) | `True` | раскомментировать при весах уже в кэше |

Прочие переменные Settings юнит не задаёт: `MCP_EMBEDDINGS_MODEL` ([`config.py:23`](../../../onesmcp_embeddings_linux/config.py:23)), `MCP_EMBEDDINGS_MAX_TOKENS` (`:25`), `MCP_EMBEDDINGS_FP16` (`:26`), `MCP_EMBEDDINGS_RERANK_*` (`:28-31`), `ONESMCP_GPU_REQUIRED` (`:37`), `ONESMCP_COMPUTE_PASS` (`:38`) — все берутся из дефолтов.

### Почему не `uvx` в `ExecStart`

Если uv установлен как snap, `uvx` создаёт transient scope `snap.astral-uv.uvx-*.scope`: логи приложения уходят в `journalctl --user -t uvx -f`, а не в `journalctl --user -u onesmcp-embeddings` ([`README.md:243-247`](../../../README.md:243)). Поэтому юнит запускает команду, установленную через `uv tool install`: `ExecStart=%h/.local/bin/onesmcp-embeddings-linux` ([`onesmcp-embeddings.service:15`](../../../onesmcp-embeddings.service:15)) — так логи, `MainPID` и `NRestarts` привязаны к юниту ([`README.md:248-250`](../../../README.md:248)). Исторически: в 0.1.0 пример юнита запускался через `uvx` ([`CHANGELOG.md:68`](../../../CHANGELOG.md:68)), в 0.1.2 пример обновлён на установленную команду ([`CHANGELOG.md:47-49`](../../../CHANGELOG.md:47)).

### Типовые отказы

| Симптом | Причина | Диагностика |
| --- | --- | --- |
| старт 203/EXEC | бинарь не установлен через `uv tool install` ([`README.md:54-57`](../../../README.md:54)) | `ls ~/.local/bin/onesmcp-embeddings-linux`; `systemctl --user status` |
| юнит активен, модель на CPU | GPU отсутствует, `_resolve_device()` молча вернул `cpu` ([`engine.py:59-66`](../../../onesmcp_embeddings_linux/engine.py:59)) | `stats.device` в `/metrics`; жёсткий запрет — `ONESMCP_GPU_REQUIRED=1` ([`config.py:37`](../../../onesmcp_embeddings_linux/config.py:37)) |
| модели никогда не готовы | раскомментирован `AUTO_DOWNLOAD=0` при пустом кэше ([`:14`](../../../onesmcp-embeddings.service:14), [`config.py:41`](../../../onesmcp_embeddings_linux/config.py:41)) | `journalctl --user -u onesmcp-embeddings`; прогресс — панель [`DashboardClient`](./dashboard-client.md) |
| цикл краш-рестарт | порт `60174` занят ([`config.py:34`](../../../onesmcp_embeddings_linux/config.py:34)) | `ss -ltnp \| grep 60174`; `NRestarts` в `status` |
| служба недоступна с других хостов | слушатель `127.0.0.1` ([`:10`](../../../onesmcp-embeddings.service:10)) | нужен drop-in `0.0.0.0` ([`README.md:221-230`](../../../README.md:221)) |
| запуск до подъёма сети | `After=` без `Wants=`/`Requires=` ([`:5`](../../../onesmcp-embeddings.service:5)) — таргет не тянется | добавить `Wants=network-online.target` (см. открытые вопросы) |
| логи не видны через `-u` | процесс запущен вне юнита (например, вручную через `uvx`) | сравнить `MainPID` юнита с фактическим PID |

## Связи

| Модель | Роль связи | Направление |
| --- | --- | --- |
| [`Settings`](../config-runtime/settings.md) | переменные `Environment` → поля конфигурации | юнит → настройки |
| [`EmbeddingsEngine`](../engine/embeddings-engine.md) | запускаемый процесс и его `snapshot()` | юнит → движок |
| [`MetricsPayload`](./metrics-payload.md) | наблюдаемое состояние службы | юнит → данные |
| [`DashboardClient`](./dashboard-client.md) | человеческий интерфейс к процессу юнита | потребитель |

## Примеры использования

Фрагмент юнита ([`onesmcp-embeddings.service:3-20`](../../../onesmcp-embeddings.service:3)):

```ini
[Unit]
Description=one-s-mcp embeddings (Linux GPU)
After=network-online.target
[Service]
Type=simple
Environment=ONESMCP_EMBEDDINGS_HOST=127.0.0.1
Environment=ONESMCP_EMBEDDINGS_PORT=60174
Environment=MCP_EMBEDDINGS_DEVICE=cuda
ExecStart=%h/.local/bin/onesmcp-embeddings-linux
Restart=on-failure
RestartSec=5
[Install]
WantedBy=default.target
```

Установка ([`README.md:202-216`](../../../README.md:202)):

```bash
uv tool install --from git+https://github.com/grevinden/onesmcp-embeddings@v0.1.5 \
    onesmcp-embeddings-linux
mkdir -p ~/.config/systemd/user
cp onesmcp-embeddings.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now onesmcp-embeddings.service
loginctl enable-linger "$USER"
journalctl --user -u onesmcp-embeddings -f
```

Проверка статуса и readiness:

```bash
systemctl --user status onesmcp-embeddings --no-pager
curl -s http://127.0.0.1:60174/metrics | jq '.stats.model_loaded'
```

Drop-in на внешний адрес и отключённое скачивание ([`README.md:221-237`](../../../README.md:221)):

```bash
systemctl --user edit onesmcp-embeddings.service
# [Service]
# Environment=ONESMCP_EMBEDDINGS_HOST=0.0.0.0
# Environment=ONESMCP_EMBEDDINGS_AUTO_DOWNLOAD=0
systemctl --user daemon-reload
systemctl --user restart onesmcp-embeddings.service
```

## Известные ограничения и ловушки

- **`%h` разворачивает только systemd** ([`:15`](../../../onesmcp-embeddings.service:15)): скопировать `ExecStart` в shell-команду как есть нельзя.
- **`Type=simple` не ждёт готовности моделей** ([`:8`](../../../onesmcp-embeddings.service:8)): зависимые скрипты должны опрашивать `/health` и `/metrics`, а не `is-active`.
- **`After=` без `Wants=`** ([`:5`](../../../onesmcp-embeddings.service:5)): порядок гарантируется лишь если сеть поднята кем-то другим.
- **Нет `EnvironmentFile`, `WorkingDirectory` и лимитов ресурсов** (`MemoryMax`/`CPUQuota` отсутствуют): изменения — только drop-in'ами; кэш Hugging Face привязан к домашнему каталогу пользователя (`$HF_HOME` по умолчанию, [`README.md:59-60`](../../../README.md:59)) и не ограничен по памяти.
- **`Restart=on-failure` не лечит зависание** ([`:16`](../../../onesmcp-embeddings.service:16)): живой, но нерабочий процесс не перезапускается.
- **User-юнит требует linger** для старта без сессии ([`README.md:214-216`](../../../README.md:214)).
- **`0.0.0.0` открывает эндпоинты без авторизации** ([`README.md:239-241`](../../../README.md:239)); сервер — IPv4-сокет, IPv6 не слушается ([`README.md:239`](../../../README.md:239)).

## Рекомендации по интеграции

- Менять конфигурацию только drop-in'ами (`systemctl --user edit`, файлы в `~/.config/systemd/user/onesmcp-embeddings.service.d/`), не правя образец; после правки — `daemon-reload` и `restart` ([`README.md:234-237`](../../../README.md:234)).
- readiness-проверка: `stats.model_loaded == true` и `model_error == null` ([`engine.py:146`, `:151`](../../../onesmcp_embeddings_linux/engine.py:146)); для CI — цикл с таймаутом, самого таймаута прогрева в коде нет.
- При выделенном GPU-хосте держать `MCP_EMBEDDINGS_DEVICE=cuda` и добавить `ONESMCP_GPU_REQUIRED=1`, чтобы отсутствие GPU было падением, а не тихим `cpu` ([`config.py:37`](../../../onesmcp_embeddings_linux/config.py:37), [`engine.py:59-66`](../../../onesmcp_embeddings_linux/engine.py:59)).

## Открытые вопросы

- Добавить ли `Wants=network-online.target` — сейчас `After=` без объявления зависимости ([`:5`](../../../onesmcp-embeddings.service:5))?
- Нужны ли `EnvironmentFile` (секреты, шаблонизация порта), `WorkingDirectory`, лимиты памяти и `SyslogIdentifier` — всё это отсутствует?
- Нужен ли `ExecReload` для мягкого перезапуска без смены `MainPID`?
- Не перейти ли на `Restart=always` (сейчас после нулевого выхода служба не поднимается), и где документировать таймаут прогрева — в конфигурации он не задан?

## См. также

- [`../config-runtime/settings.md`](../config-runtime/settings.md) — поля `Settings` и имена переменных.
- [`./metrics-payload.md`](./metrics-payload.md) — что наблюдать у запущенной службы.
- [`./dashboard-client.md`](./dashboard-client.md) — человек-интерфейс того же процесса.
- [`../engine/embeddings-engine.md`](../engine/embeddings-engine.md) — движок внутри процесса.
- [`../protocol/health-response.md`](../protocol/health-response.md) — маршрут `/health`.
- [`docs/README.md`](../../README.md) — обзор архитектуры и реестр моделей.
