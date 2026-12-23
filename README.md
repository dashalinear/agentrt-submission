# AgentRT · выполнение долгих задач с восстановлением

[English](README.en.md) · [Отчёт](REPORT.md) · [PDF](REPORT.pdf) · [Архитектура и схема БД](docs/architecture.md) · [Демо](demo_script.md) · [30 вопросов](qa_cheatsheet.md) · [Ограничения](FIXES_AND_LIMITATIONS.md)

Проект курса **Long-Running Agent Tasks and an Event-Driven Harness**. Агент получает документы, извлекает факты и составляет черновик. На шаге `decide` он выбирает дополнительный вызов инструмента, запрос согласования или сохранение результата. Тестовый сервис регистрирует публикацию. Цель экспериментов — проверить, что останется после падения процесса, как обрабатываются события и кто получит ресурс при перегрузке.

**С чего начать на защите.** Запустить демо с симулятором. В журнале сравнить число запросов и число сохранённых публикаций. Затем открыть [результаты по tenant и классу](results/tables/current/groups.csv) и проверить, какой ценой изменилось ожидание. Записанный [вывод Bash](demo_recorded_output.txt) служит резервом. Живой сценарий создаёт новую БД при каждом запуске.

## Установка и проверка

Рабочий каталог — корень репозитория. Целевая версия [Python 3.13.7](.python-version) закреплена также в [Dockerfile](Dockerfile) и [CI](.github/workflows/ci.yml). Перед установкой проверьте patch-версию в выводе `python --version`. Используются [зависимости проекта](requirements.txt) и [пакеты для отчёта](requirements-report.txt). Сценарий с симулятором не требует ключа, Docker или отдельного сервера модели.

**Bash · Linux или macOS**

```bash
python3.13 -m venv .venv
source .venv/bin/activate
export PYTHONPATH=src
export PYTHONUTF8=1
python --version
python -m pip install -r requirements.txt -r requirements-report.txt
python -m pytest -v -p no:cacheprovider
bash demo.sh --auto
```

**Windows PowerShell**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "src"
$env:PYTHONUTF8 = "1"
python --version
python -m pip install -r requirements.txt -r requirements-report.txt
python -m pytest -v -p no:cacheprovider
.\demo.ps1 -Auto
```

Для выступления запустите `bash demo.sh` или `.\demo.ps1`. Enter продолжает показ между этапами. [Сценарий](demo_script.md) содержит отдельные команды, ожидаемые результаты и резервные кадры. [Оркестратор](demo/run.py) запускает CLI и дочерние процессы, принудительно завершает свой worker, проверяет сохранённые шаги, дубли и поздние события, потерянный ACK и перегрузку. Скрипты используют отдельные [демо-конфиги](configs) и каталоги `results/work`.

Без установки сторонних пакетов доступна ограниченная проверка `python scripts/test_offline.py`. [Записанный проход](results/verified/offline_tests.txt) охватывает 51 проверку. Полный pytest и проверка на целевой версии — отдельные этапы. [Workflow](.github/workflows/ci.yml) задаёт Linux pytest, HTTP recovery, E1–E7, smoke нагрузки на seed 11, Bash и сборку отчёта. Отдельная задача Windows запускает PowerShell. Успех конкретной ревизии сверяют в [Actions](https://github.com/dashalinear/agentrt-submission/actions) по её SHA. Артефакт Linux называется `ci-results`.

## Почему свой runtime

Python и asyncio позволяют контролировать каждый шаг, остановить процесс в точке сбоя и проверить состояние обычным SQL-запросом. Для эксперимента на одной машине SQLite WAL даёт транзакции, уникальные ключи и триггеры без отдельного брокера. Один писатель упрощает атомарную проверку квот и выдачу аренды, но ограничивает пропускную способность. Режим `synchronous=NORMAL` оставляет риск потери последних записей при отключении питания.

[API](src/agentrt/api.py) и [CLI](src/agentrt/cli.py) работают через [Store](src/agentrt/store.py). [Worker](src/agentrt/worker.py) исполняет шаги, обслуживает таймеры, истёкшие аренды и outbox. [Агент](src/agentrt/agent.py) выполняет `decide` по правилам или с помощью модели, проверяя бюджет и обязательность согласования. [Publisher](src/agentrt/publisher.py) использует отдельную БД. [Диаграммы, все переходы и параметры доставки](docs/architecture.md) описывают границы транзакций.

| Событие | Изменение состояния и проверка |
|---|---|
| Приём | Генерируются job_id и created_at. В jobs записываются tenant_id, класс, priority, deadline и лимиты. В одной транзакции с QUEUED создаётся таймер. Повтор ключа внутри tenant возвращает ту же задачу |
| Выдача | QUEUED → RUNNING под арендой. После промежуточного шага сохраняются checkpoint и следующее действие, задача снова доступна планировщику |
| Согласование | RUNNING → WAITING_EVENT. Открытая попытка закрыта. Слот свободен, место в бюджете приёма остаётся занято. Одобрение либо разрешённая доработка возвращают задачу в QUEUED |
| Завершение | SUCCEEDED после публикации, FAILED при неисправимой ошибке или исчерпании бюджета, CANCELLED при отмене, TIMED_OUT при обработке срока. Терминальную строку защищает триггер |

**Доставка.** Внутреннее продолжение хранится как `next_step`. Изменение состояния и нужное уведомление outbox сохраняются в общей транзакции. Relay отправляет сообщение после COMMIT. При потере подтверждения он может повторить отправку. Бюджет по умолчанию — 8 попыток, затем [DLQ и ручной повтор](docs/architecture.md). Вызовы модели и инструмента могут повториться. Для публикации получатель сопоставляет ключ `<job_id>:publish` и хеш тела. При сохранении БД получателя повтор того же запроса возвращает прежнюю запись. Отзыв публикации тоже может потребовать повтора.

**Восстановление.** Новый worker продолжает с сохранённого шага. Для незакрытой попытки он ждёт истечения аренды. Имя процесса служит меткой. Право записать результат проверяется по инкарнации, токену, попытке и сроку. Внешний запрос при этом может ещё выполняться. В [Config](src/agentrt/config.py) заданы аренда 3 с, heartbeat 0,25 с, таймаут попытки 30 с, до 4 попыток на шаг, экспоненциальная задержка со случайной составляющей и верхней границей 8 с. По умолчанию у job приоритет 0, срок 600 с, до 30 шагов и бюджет 20 000 токенов. Утраченный ответ модели мешает точно учитывать расходы.

### Job

У job также есть лимиты на дополнительные вызовы инструмента (3) и доработку после отклонения (1). Явные параметры можно передать в `limits` тела POST /jobs.

## Самостоятельная проверка CLI и HTTP

В каждом терминале активируйте то же окружение и задайте `PYTHONPATH` как при установке. В первом терминале запустите worker.

```text
python -c "from pathlib import Path; Path('results/work/manual').mkdir(parents=True, exist_ok=True)"
python -m agentrt.cli worker --db results/work/manual/state.db --name w1 --llm sim --publisher-db results/work/manual/publisher.db --log-file results/work/manual/worker.jsonl
```

Во втором выполняйте команды по одной. Подставьте возвращённый JOB_ID и дождитесь WAITING_EVENT перед копированием APPROVAL_ID из статуса. Повторите create с прежним ключом и event с прежним ID, затем проверьте итоговый статус. Для нового опыта нужны новые ключ и event_id.

```text
python -m agentrt.cli create --db results/work/manual/state.db --tenant student --key exam-01
python -m agentrt.cli status --db results/work/manual/state.db JOB_ID
python -m agentrt.cli event --db results/work/manual/state.db JOB_ID --event-id event-1 --approval-id APPROVAL_ID --decision approve
python -m agentrt.cli status --db results/work/manual/state.db JOB_ID
```

Для отмены до завершения используйте `python -m agentrt.cli cancel --db results/work/manual/state.db JOB_ID`. Записи в `worker.jsonl` и журнал событий связываются через job_id, step, attempt и event_id. [Примеры корреляции](demo_recorded_output.txt) показывают разные строки одного процесса обработки.

Чтобы добавить HTTP API, запустите `python -m agentrt.cli serve --db results/work/manual/state.db --port 8000`. Отдельный получатель запускается командой `python -m agentrt.cli publisher --db results/work/manual/publisher.db --port 8765`. Для этого варианта перезапустите worker, заменив параметр `--publisher-db` с его значением на `--publisher-url http://127.0.0.1:8765`. При настройке лимитов передавайте один и тот же `--config` в worker, serve и create.

| Метод и путь | Назначение |
|---|---|
| `POST /jobs` | Тело `{"tenant_id":"student","job_class":"short","priority":0,"params":{"require_approval":true}}` и заголовок `Idempotency-Key: exam-01`. Ответ 201 при создании, 200 для существующего ключа без сверки нового тела, 429 при отказе |
| `GET /jobs/{job_id}` | Текущий статус, результаты шагов по ключам и история переходов |
| `POST /jobs/{job_id}/events` | Доставка события, результат обработки в поле `outcome` ответа 202 |
| `POST /jobs/{job_id}/cancel` | Запрос отмены |
| `GET /health`, `GET /metrics` | Доступность БД через API и текущие счётчики |

Идентификатор job передаётся в пути. Пример тела события согласования.

```json
{
  "event_id": "event-1",
  "type": "approval",
  "payload": {"approval_id": "APPROVAL_ID", "decision": "approve", "comment": "Reviewed"}
}
```

Допустимы также `decision=reject` либо `type=cancel` с пустым payload. Повтор глобального event_id даёт `duplicate`, событие в неверном состоянии — `ignored_state`, чужой approval_id — `ignored_stale_approval`, позднее событие в терминальном состоянии — `ignored_terminal`. Пропущенное событие не ждёт следующего согласования.

**В гонке выигрывает первый зафиксированный терминальный переход.** Подходящее approval и завершение шага проверяют дедлайн. Отмена может успеть даже после календарного срока до обработки таймера. Одобрение возвращает задачу в очередь, где её ещё можно отменить. После отмены новые шаги не выдаются, поздний результат не меняет терминальный статус. Прерывание локальной coroutine не доказывает остановку генерации на внешнем сервере. См. [гонки](tests/test_races.py) и [тесты отмены](tests/test_cancel.py).

## Контейнеры

[Compose](docker-compose.yml) запускает API, worker и тестовый HTTP publisher. В демонстрационном профиле есть явный конфиг и проверка готовности. API доступен на `http://127.0.0.1:8000/docs`. Локальные скрипты показа используют собственные процессы и БД независимо от Compose.

```text
docker compose -p agentrt-exam --env-file demo/simulator.env up -d --build --wait
docker compose -p agentrt-exam --env-file demo/simulator.env ps
```

Завершить без удаления томов можно командой `docker compose -p agentrt-exam --env-file demo/simulator.env down`. [Пример Kubernetes](k8s/agentrt.yaml) рассчитан на общий том одного узла для API и worker. В локальном кластере с доступным образом `agentrt:local` выполните `kubectl apply -f k8s/agentrt.yaml` и `kubectl -n agentrt port-forward svc/api 8000:8000`. Образ собирается командой `docker build -t agentrt:local .`. Старые демонстрационные скрипты Docker и режим `-Fresh` для Kubernetes могут удалять данные. Используйте их только в выделенном окружении.

## Эксперименты и проверяемые результаты

Полный сценарий с pytest и HTTP publisher — `bash scripts/run_all_experiments.sh` либо `.\scripts\run_all_experiments.ps1`. Он печатает путь к новому каталогу `results/work/full-*`. Для отдельного прогона нагрузки есть `bash scripts/exp_load.sh` и `.\scripts\exp_load.ps1`.

Ниже — команды для повторения варианта с локальным получателем. Выберите новый каталог для каждого комплекта. Параметры нагрузки и генерации событий фиксированы, длительности и порядок гонок зависят от машины.

```text
python -m experiments.exp_recovery --publisher local --reps 10 --out results/work/recheck
python -m experiments.exp_events --race-reps 300 --seed 7 --out results/work/recheck
python -m experiments.exp_load --seeds 11,12,13,14,15 --policies fifo,drr,drr_iso --scale 0.1 --out results/work/recheck
python -m experiments.exp_load --seeds 11,12,13,14,15 --policies drr --scale 0.1 --approval-share 0.5 --approval-delay 20 --prefix loadappr_ --out results/work/recheck
python -m experiments.ci_check results/work/recheck --with-load --approval --reps 10 --race-reps 300
```

| Часть | Что проверить в [новом прогоне](results/verified) на macOS, Python 3.12.16 |
|---|---|
| [1 · Recovery](experiments/exp_recovery.py) | [Окружение и конфиг](results/verified/recovery_meta.json), [измерения](results/verified/recovery_runs.csv), [вызовы](results/verified/recovery_calls.jsonl). Базовый путь, падение между шагами и во время вызова, потерянное подтверждение, исчерпание повторов. По 10 повторов, seeds 1000–1009 |
| [2 · Lifecycle](experiments/exp_events.py) | [Сводка E1–E7](results/verified/events_summary.json), [история переходов](results/verified/events_transitions.jsonl). Одобрение, таймаут, дубли, позднее событие, гонка, перезапуск, время остановки. E5 использует сдвиг отмены ±50 мс. Сравниваются инварианты, доли исходов меняются |
| [3 · Scheduling](experiments/exp_load.py) | [Параметры](results/verified/load_meta.json), [задачи](results/verified/load_jobs.csv), [шаги](results/verified/load_step_runs.csv), [отказы](results/verified/load_rejections.csv), [очередь и активность](results/verified/load_timeseries.csv). Seeds 11–15, time_scale 0,1. Отдельный DRR-прогон с согласованиями |

**Как читать Part 3.** Каждый seed задаёт одну входную трассу для FIFO, DRR и drr_iso. Три tenant (heavy, light1, light2) отправляют short и long в фазах обычной нагрузки, всплеска и восстановления. Время дано в виртуальных секундах. Сопоставимые FIFO и DRR имеют по 6 слотов и общий порог 150 принятых незавершённых задач. drr_iso дополнительно ограничивает tenant до 3 слотов и 100 задач. В [демо](configs/demo_overload.json) лимиты намеренно меньше. По умолчанию в приложении 4 слота, 2 на tenant, бюджет приёма 1000.

[Планировщик](src/agentrt/scheduler.py) FIFO смотрит на готовность допустимых шагов. DRR начисляет пользователям кванты и списывает оценочную длительность шага. Внутри пользователя ожидание повышает приоритет. Длинный шаг не вытесняется. Конечный прогон не доказывает отсутствие starvation. На входе возможен отказ и для редкого пользователя. Причина видна в HTTP 429 или CLI с кодом 2.

- [Группы](results/tables/current/groups.csv) показывают p50, p95 с N_wait и максимум отдельно по policy × tenant × class. Один успешный job даёт одно суммарное время ожидания. Число шагов больше. Для всех принятых задач приведён отдельный N_admitted.
- [Разброс по seed](results/tables/current/by_seed.csv), [эмпирические распределения](results/tables/current/ecdf.csv), [совпадающие задания](results/tables/current/matched.csv) и [динамика](results/tables/current/timeseries.csv) помогают проверить влияние отбора. Хвосты малых групп нестабильны. Bootstrap по пяти seed даёт ориентир.
- В [сводке по политикам](results/tables/current/policies.csv) DRR завершил 2135 задач против 2108 у FIFO, при этом срок истёк у 631 против 532. В drr_iso у обоих лёгких пользователей не было отказов, общий throughput снизился до 0,785 job/вирт. с против 0,882 у DRR. Доля работы во всплеске основана на времени успешных шагов. Она отличается от доли завершённых job.

**Пересчёт данных репозитория.** Сборка использует сохранённые измерения. Временный каталог `results/work` не заменяет их автоматически.

```text
python -m experiments.ci_check results/verified --with-load --approval --reps 10 --race-reps 300
python -m experiments.part3_audit
python -m experiments.make_report
```

[Старые измерения Windows](results/raw), [Linux](results/raw_linux), [исторические графики](results/figures), [прежний pytest](results/pytest_output.txt) и [журнал запуска](results/final_run_log.txt) оставлены для сверки. Они относятся к более ранним версиям. Их нельзя засчитывать как прохождение проверок нового кода.

Для тестов и основных экспериментов внутри отдельного Linux-контейнера используйте `bash scripts/run_linux.sh` либо `.\scripts\run_linux.ps1`. При подготовке архива из Git-коммита команда `python scripts/make_submission.py` создаёт `submission.zip` из HEAD без локальных незакоммиченных изменений.

## Реальная модель отдельно от симулятора

Два архивных запуска используют разные модели. В [локальном запуске qwen3.5:4b](results/real_llm/summary.json) для трёх обычных job записано 9 обращений к LLM, включая 3 решения `request_approval`. В [серверном запуске qwen3.8-27b](results/real_llm_server/summary.json) для трёх job записано 6 обращений для черновиков. Это независимые серии. Выбор `call_tool` проверяют [тесты](tests/test_decide.py). Данные этих трёх решений не подтверждают его частоту.

Для нового обращения к провайдеру задайте личные переменные по [.env.example](.env.example) локально. Не публикуйте `.env`, адрес сервера и ключ. Провайдер может тарифицировать вызовы. Команда `python -m experiments.real_llm_run --jobs 1 --decide-mode llm --skip-recovery` запускает отдельный опыт без принудительных падений. Для проверки восстановления у реального провайдера есть [специальный сценарий](experiments/real_llm_run.py).

## Материалы защиты

[Презентация](presentation.pptx) · [PDF слайдов](presentation.pdf) · [Заметки](speaker_notes.md) · [Карта источников](slide_source_map.md) · [Сборка](defence/README.md)

[Шпаргалка A4](one_page_cheatsheet.pdf) · [Исходник](one_page_cheatsheet.md) · [Шесть ответов](docs/answers.md) · [Интерактивные графики](charts/part3.html) · [Аудит](ACCEPTANCE_AUDIT.md) · [Сверка](docs/audit/current_crosscheck.csv)

Для просмотра HTML откройте файл из архива локально. Перепроверить численные таблицы можно командой `python scripts/check_report.py`. Данные разных поколений перечислены в [указателе результатов](results/README.md).
