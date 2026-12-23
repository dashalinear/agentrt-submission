# AgentRT  /  защита за одну страницу

## От документа до публикации

API или CLI → Store → SQLite WAL. Worker берёт один шаг, агент вызывает tool или LLM, сохраняет результат и выбирает действие. WAITING_EVENT держит место приёма без слота. После approval → save → publish. Отдельная БД приёмника. См. `docs/architecture.md`, `src/agentrt/store.py` и `publisher.py`.

**ACK потерян?** Create защищён парой tenant и key. Получатель сравнивает job_id:publish и содержимое. S3a и S3b дают по 20 попыток и 10 записей, дублей 0. У LLM возможен повтор. S2a дал 10 неизвестных исходов. Медиана возобновления от ready — 2.007 с. S4 исчерпал четыре попытки. Seeds 1000–1009.

**Два одинаковых имени?** Проверяются incarnation, открытая попытка, токен и срок lease. Обычные настройки — 3 с, heartbeat 0,25 с, backoff с базой 0,5 с и потолком 8 с. В Part 1 lease 2 с. Outbox фиксируется с переходом, relay повторяет отправку, после восьми неудачных попыток — DLQ. См. `config.py`, `tests/test_ownership.py`, `tests/test_relay.py`.

**Гонка?** Первый terminal commit окончателен. Approval проверяет approval_id и время. Cancel может опередить таймер. Поздний результат отбрасывается, публикацию можно отозвать. E5, seed 7, ±50 мс, 300 гонок. E3 — 200 дублей. E1 p50 / p95 (N) — 0.035 / 1.312 (100) мс. E7 RUNNING — 47.545 / 94.945 (16) мс, хвост ориентировочный.

> `results/verified/recovery_runs.csv`, `events_e*.csv`. Архив реальных LLM отдельно — `results/real_llm/summary.json` и `real_llm_server/summary.json`. По 3 job, соответственно 9 и 6 вызовов. Решения модели зафиксированы лишь в первой серии, все request_approval.

## Ожидание p50 / p95 (N) в виртуальных секундах

| Группа | FIFO | DRR | DRR ISO |
| --- | --- | --- | --- |
| heavy short | 0.46 / 53.92 (730) | 0.06 / 53.53 (629) | 0.24 / 45.36 (463) |
| heavy long | 64.25 / 107.15 (533) | 88.31 / 145.66 (572) | 103.48 / 181.73 (466) |
| light1 short | 0.04 / 47.80 (301) | 0.06 / 1.19 (345) | 0.03 / 1.01 (362) |
| light1 long | 0.14 / 100.15 (127) | 0.40 / 3.67 (129) | 0.08 / 1.80 (132) |
| light2 short | 0.04 / 49.37 (277) | 0.06 / 1.42 (320) | 0.03 / 0.79 (332) |
| light2 long | 1.03 / 101.07 (140) | 0.91 / 4.11 (140) | 0.06 / 2.45 (147) |

| Режим | Вход | Принято | Успех | Отказ | Истёк | job в с | max wait, с | age, с |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FIFO | 2994 | 2640 | 2108 | 354 | 532 | 0.870 | 111.06 | 120.24 |
| DRR | 2994 | 2766 | 2135 | 228 | 631 | 0.882 | 152.58 | 161.71 |
| ISO | 2994 | 2489 | 1902 | 505 | 587 | 0.785 | 190.11 | 200.04 |

Seeds 11–15, масштаб 0,1. Фазы 0–150, 150–240, 240–480. Лимиты 6 слотов и 150 принятых. ISO добавляет 3 и 100 на tenant. Число N — успешные job, одна сумма ожиданий на job. У heavy long хвост вырос. DRR отклонил 20 и 19 у light, ISO — 0 и 0. DRR тратит бюджет по стоимости шага. Aging снижает риск вытеснения. Длинный шаг не прерывается.

> `results/tables/current/groups.csv`, `policies.csv` и `experiments/exp_load.py`. Пять seeds дают ориентировочный bootstrap. Один writer, NORMAL, нет гарантии сохранения последнего commit при потере питания.

## Запуск из корня с PYTHONPATH=src

`bash demo.sh` или `.\demo.ps1` • `python -m pytest -q` • `python -m experiments.make_report`

`python -m experiments.ci_check results/verified --reps 10 --race-reps 300 --with-load --approval`

Автономный набор — 51 успешная проверка на Python 3.12.16 (`results/verified/offline_tests.txt`). Полный pytest на 3.13.7, Docker и Windows здесь не проверены. Резерв — `demo_recorded_output.txt`.
