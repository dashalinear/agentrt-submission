"""Rebuild report, charts and A4 notes from the checked-in observations."""
from __future__ import annotations
from pathlib import Path
from collections import Counter
import argparse
import json
import re
import subprocess
import sys
import math
from experiments import part3_audit, report_data as data
from experiments.common import ROOT

BASE = Path(ROOT)
HERE = BASE / 'results'
RAW = HERE / 'verified'
TAB = HERE / 'tables'
PAGE = '\n\n<!-- page -->\n\n'
LABEL = {'fifo':'FIFO', 'drr':'DRR', 'drr_iso':'ISO'}
CASES = ['Контроль','S1 • между шагами','S2a • LLM, новое имя','S2b • LLM, то же имя',
         'S3a • после записи','S3b • потеря ACK','S4 • сбои подряд']


def js(file):
    return json.loads(file.read_text(encoding='utf-8'))


def grid(head, rows):
    head = head.split('/')
    def row(r):
        assert len(r) == len(head)
        return '| ' + ' | '.join(str(s) for s in r) + ' |'
    return '\n'.join([row(head), row(['---']*len(head)), *map(row, rows)])


def f(n, digits=2):
    if n is None or math.isnan(float(n)):
        return '–'
    return f'{float(n):.{digits}f}'


def col(rows, key):
    return [r[key] for r in rows if r[key] is not None]


def summary(rows, key):
    values = col(rows,key)
    return [f(data.q(values,50),3),f'{f(data.q(values,95),3)} ({len(values)})',
            f'{f(min(values),3)}–{f(max(values),3)}']


def real():
    out = []
    for folder in ('real_llm','real_llm_server'):
        base = HERE / folder
        s = js(base/'summary.json')
        llm = [json.loads(l) for l in (base/'calls.jsonl').read_text(encoding='utf-8').splitlines()]
        ok = [r for r in llm if r['provider']=='llm' and r['outcome']=='ok']
        assert len(ok)==s['llm_calls_ok']==s['llm_calls']
        assert {r['job_id'] for r in ok} == {j['job_id'] for j in s['jobs'] if j['state']=='SUCCEEDED'}
        counts = Counter(r['name'] for r in ok)
        dec = [d['llm_choice'] for j in s['jobs'] for d in j.get('decisions',[])]
        assert set(dec) <= {'request_approval'} and len(dec)==counts['decide']
        out.append([s['model'],len(s['jobs']),len(ok),counts['draft'],counts['decide'],
                    f'{len(dec)} × approval' if dec else 'нет записи'])
    return out


def read_tables(ds='current'):
    return [data.load_csv(n+'.csv',str(TAB/ds)) for n in ('groups','policies','by_seed','runs','matched')]


def read():
    rec = data.recovery(str(RAW))
    e = data.events(str(RAW))
    log = (RAW/'offline_tests.txt').read_text(encoding='utf-8')
    assert log.strip().endswith('OK')
    n = int(re.search(r'Ran (\d+) tests',log).group(1))
    groups, policies, seeds, runs, matched = read_tables()
    assert len(groups)==18 and len(seeds)==90 and len(runs)==15
    assert all(r['N_wait']==r['succeeded'] for r in groups+seeds)
    assert all(r['trace_matches'] and r['peak_global']<=r['limit'] and r['peak_tenant']<=r['tenant_limit'] for r in runs)
    return rec,e,n,groups,policies,seeds,runs,matched


def recovery_pages(rec):
    cases=rec['cases']
    assert len(cases)==len(CASES)
    dur=grid('Сценарий/N/Итог/p50, с/min–max, с/Δ p50, с/ready, с/spawn, с',
         ([label,r['n'],next(iter(r['final'])),f(r['total_p50'],3),f"{f(r['total_min'],3)}–{f(r['total_max'],3)}",
           f(r['overhead_p50'],3),f(r['resume_ready_p50'],3),f(r['resume_spawn_p50'],3)] for label,r in zip(CASES,cases)))
    ops=grid('Сценарий/LLM/tool/повт. LLM/повт. tool/?/POST/записей/дублей',
         ([label]+[r[k] for k in ('llm_calls','tool_calls','rep_llm','rep_tool','unknown','phys','logical','dups')]
          for label,r in zip(CASES,cases)))
    s=cases[2]
    pauses=cases[-1]['pauses']
    delays=' / '.join(f(data.q(list(x),50),3) for x in zip(*pauses))
    return f"""## 1. Восстановление после сбоя

В каждом варианте использованы seeds {min(rec['meta']['seeds'])}–{max(rec['meta']['seeds'])}. Длительность job включает простой. Δ сравнивает медиану с контролем. Последние столбцы дают медиану до первого возобновлённого шага от готовности нового worker и от запуска процесса. Прочерк означает отсутствие рестарта.

{dur}

![Время до финала по семи вариантам](charts/recovery.png)

S1 прерывает процесс после записи extract. Измеренное значение 0,000 с округлено до миллисекунд. Число повторных исполнений шагов с готовым checkpoint во всех сериях равно {sum(r['reexec'] for r in cases)}. В S2a и S2b lease равен {rec['meta']['config']['lease_timeout_s']} с. Совпадение имени не даёт права забрать активный шаг.

> Источники — `results/verified/recovery_runs.csv`, `recovery_meta.json` и `experiments/exp_recovery.py`. Малые N характеризуют этот стенд, устойчивый хвост по ним оценить нельзя.""" + PAGE + f"""## 1.1. Что повторяется после потери ACK

Здесь суммируются попытки по каждой серии. Знак «?» обозначает вызовы с неизвестным исходом. POST обозначает входы в обработчик тестовой публикации, включая локальный транспорт. Записи и дубли относятся к логическим публикациям.

{ops}

### Два способа потерять подтверждение

В S3a воркер аварийно завершается после ответа приёмника и до checkpoint. В S3b тест вводит ошибку после приёма данных. При повторе получатель сверяет ключ публикации и хеш содержимого. Одинаковое тело получает прежний ID. Конфликтующее содержимое отклоняется. Граница гарантии проходит через хранилище ключей этого приёмника. У другого сервиса может не быть такого контракта.

### Неопределённый исход и стоимость

В S2a зафиксировано {s['unknown']} незакрытых вызовов и {s['rep_llm']} повторов. В S2b соответствующие числа равны {cases[3]['unknown']} и {cases[3]['rep_llm']}. Для каждой серии учтено {s['extra_ok']} дополнительных подтверждённых токенов. Это не исключает удалённой работы после потери соединения.

Сценарная оценка для S2a составляет {s['extra_upper']} токена и {f(s['cost_extra_upper'],7)} USD, для S2b — {cases[3]['extra_upper']} и {f(cases[3]['cost_extra_upper'],7)} USD. В ней использованы оценка длины запроса и 200 токенов ответа на прерывание. Исторический суффикс upper не означает строгий предел. Цены учебные, фактического счёта нет.

### Когда повтор прекращается

S4 даёт {cases[-1]['transient_attempts']} временных ошибок на {len(pauses)} задач. Медианы трёх пауз в секундах составили {delays}. После исчерпания попыток job переходит в FAILED с причиной. Постоянная ошибка завершает шаг сразу. Данные не доказывают, что внешний провайдер соблюдает наш локальный лимит токенов.

> `recovery_calls.jsonl`, `recovery_step_runs.jsonl`, `recovery_runs.csv` в `results/verified/`. Расчёт — `experiments/exp_recovery.py`. Получатель — `src/agentrt/publisher.py`. Проверки — `tests/test_retry.py` и `tests/test_recovery.py`."""


def events_page(e):
    from agentrt.states import is_allowed, TERMINAL
    transitions=[json.loads(line) for line in (RAW/'events_transitions.jsonl').read_text(encoding='utf-8').splitlines()]
    invalid=sum(not is_allowed(t['src'],t['dst']) for t in transitions if t['src'])
    terminal=sum(t['src'] in TERMINAL for t in transitions)
    assert not invalid and not terminal
    e3,e4,e5,e6=e['e3'],e['e4'],e['e5'],e['e6']
    counts=Counter(col(e5,'final'))
    rows=[[label,*summary(e['e1'],key)] for label,key in [
        ('E1 • переход','event_to_transition_ms'),('E1 • возврат после commit','event_to_commit_return_ms'),
        ('E1 • старт следующего шага','event_to_next_step_start_ms')]]
    for state in ('QUEUED','RUNNING','WAITING_EVENT'):
        rows.append(['E7 • отмена из '+state,*summary([r for r in e['e7'] if r['cancel_in']==state],'stop_latency_ms')])
    return f"""## 2. События, гонки и отмена

{grid('Серия/Наблюдений/Что произошло',[
['E1 • вовремя',len(e['e1']),str(col(e['e1'],'final').count('SUCCEEDED'))+' успешных задач'],
['E2 • без ответа',len(e['e2']),str(e['summary']['e2']['final']['TIMED_OUT'])+' таймаутов'],
['E3 • дубли',sum(col(e3,'copies')),f"{sum(col(e3,'applied'))} применений, {sum(col(e3,'duplicates'))} дублей, {sum(col(e3,'logical_publications'))} публикаций"],
['E4 • позднее',len(e4),f"{col(e4,'event_outcome').count('ignored_terminal')} проигнорировано, {sum(col(e4,'version_changed'))} смен версий"],
['E5 • гонка',len(e5),f"{counts['SUCCEEDED']} успехов, {counts['CANCELLED']} отмен, {counts['TIMED_OUT']} таймаута"],
['E6 • рестарт',len(e6),f"{sum(r['deadline_before']==r['deadline_after'] and r['approval_id_before']==r['approval_id_after'] for r in e6)} сохранили deadline и approval_id"],
['E7 • остановка',len(e['e7']),'Группировка по фактическому состоянию при cancel']])}

### Границы измерений, мс

{grid('Отсчёт/p50/p95 (N)/min–max',rows)}

E1 измеряет локальное время от входа в Store до отметки перехода внутри транзакции. Отдельно измерен возврат после commit. Поле committed_at в receipts записывается внутри транзакции. В E7 отсчёт идёт от jobs.finished_at до окончания последней попытки. При отсутствии активного шага он равен нулю по определению. Один плановый queued попал в RUNNING. Хвост E7 ориентировочный.

E5 использует seed {e['summary']['seed']} и планирует cancel в T + U(−50, +50) мс. Фактическое время отправки может отличаться. Отозвано публикаций — {sum(col(e5,'publication_retracted'))}, оставшихся без успешной задачи — {sum(col(e5,'orphan_publication'))}. При повторе проверяем инварианты. Планировщик ОС меняет доли исходов.

В E6 проверены приход события во время простоя, истечение срока и продолжение ожидания. Всего проверено {len(transitions)} переходов E1–E7, включая создание. Недопустимых — {invalid}, изменений терминального состояния — {terminal}. Для E6 по {min(Counter(col(e6,'variant')).values())} повторов на вариант, оценка надёжности ограничена.

> `results/verified/events_e*.csv`, `events_summary.json` и `events_transitions.jsonl`. Проверки — `experiments/ci_check.py`, `tests/test_events.py`, `tests/test_races.py`, `tests/test_timers_and_slots.py`."""


def group(r):
    return f"{LABEL[r['policy']]} • {r['tenant']} {r['job_class']}"


def by_policy(policies):
    return grid('Режим/Вход/Принято/Успех/Отказ/Истёк/job в с/max wait, с/age, с',
        ([LABEL[r['policy']],r['offered'],r['admitted'],r['succeeded'],r['rejected'],r['expired'],
          f(r['jobs_per_v_s'],3),f(r['max_wait_success_v']),f(r['oldest_job_exit_v'])] for r in policies))


def load_pages(groups,policies,seeds,runs,matched):
    check=js(TAB/'current/checks.json')
    meta=js(RAW/'load_meta.json')
    main=grid('Политика и группа/p50/p95 (N)/max/95% интервал/p95 всех принятых (N)',
        ([group(r),f(r['p50_v']),f"{f(r['p95_v'])} ({r['N_wait']})",f(r['max_v']),
          f"{f(r['boot_lo_v'])}–{f(r['boot_hi_v'])}",f"{f(r['admitted_p95_v'])} ({r['N_admitted']})"] for r in groups))
    byseed=grid('Политика и группа/'+'/'.join(str(s) for s in meta['seeds']),
        ([group(r)]+[f"{f(a['p95_v'])} ({a['N_wait']})" for a in sorted(seeds,key=lambda w:w['seed']) if group(r)==group(a)]
         for r in groups))
    res=grid('Политика и группа/Успех/Отказ/Истёк/age, с/job в с/Q/A/P2, %/Все, %',
        ([group(r),r['succeeded'],r['rejected'],r['expired'],f(r['oldest_job_exit_v']),f(r['jobs_per_v_s'],3),
          r['max_queue_sampled'],r['peak_active'],f(r['work_burst_ok_pct']),f(r['work_full_ok_pct'])] for r in groups))
    shares=grid('Режим/heavy, %/light1, %/light2, %/Слоты P2, %/Пропало, %/P2 job в с',
        ([LABEL[r['policy']]]+[f(r[k]) for k in ('share_heavy_pct','share_light1_pct','share_light2_pct','util_pct',
        'slot_expired_pct')]+[f(r['burst_jobs_per_v_s'],3)] for r in policies))
    a,b,c=policies
    return [f"""## 3. Ожидание успешных задач

Пять парных потоков, seeds {', '.join(map(str,meta['seeds']))}. По {a['offered']} входов на политику. Каждый SUCCEEDED даёт ровно одно наблюдение wait_total_v, сумму ожиданий готовых шагов. Время в виртуальных секундах, 1 с соответствует {meta['time_scale']} с стенда. Последняя колонка отдельно показывает прежний способ отбора с просроченными задачами. Отказ на входе никогда не получает фиктивный ноль.

{main}

Квантиль вычисляется линейной интерполяцией в упорядоченном ряду на позиции (N−1)q с нулевой индексацией. N проверен по уникальным успехам. Для интервальной оценки p95 перебраны все 3125 выборок с возвращением целых seeds. В таблице показаны процентили 2,5 и 97,5%. Внутри потока задачи зависимы. Пять блоков дают только ориентир.

> `results/tables/current/groups.csv`, `ecdf.csv`. Исходные данные — `results/verified/load_jobs.csv`. Код — `experiments/part3_audit.py`. Независимая сверка — `tests/test_analysis.py`.""",
    f"""## 3.1. Насколько результат зависит от seed

Каждая ячейка даёт p95 (N) успешных job в виртуальных секундах. Сопоставлять режимы нужно внутри столбца. Частоты, классы, приоритеты, время входа и ключ симулятора воспроизводятся по seed. Порядок запуска политик фиксирован. Планирование ОС и конкуренция за диск остаются источниками шума.

{byseed}

В одном прогоне группы содержат от {check['min_seed_N']} до {check['max_seed_N']} успешных job. При N около 20 крайняя двадцатая доля выборки представлена примерно одним наблюдением. Поэтому хвост особенно нестабилен для long у лёгких пользователей. Даже объединение пяти потоков не гарантирует точную оценку редкого события.

> `results/tables/current/by_seed.csv` содержит также p50, max и потери. `runs.csv` сверяет фактические поступления и лимиты. В `charts/part3.html` доступны эмпирические распределения и временные ряды для каждого сочетания.""",
    f"""## 3.2. Как распределены работа и потери

Age — максимальный возраст job от создания до последнего выхода из очереди, включая уже выполненные шаги. Для истёкшей в очереди job берётся фактический момент завершения. Q — максимум длины очереди по снимкам. A — максимум пересечений интервалов попыток. Их пики могут приходиться на разное время.

{res}

Job в с — число успехов, делённое на сумму длительностей пяти прогонов в виртуальных секундах. Последние столбцы дают доли времени шагов с outcome=ok во время всплеска и за весь опыт. Шаг учитывается даже при последующем истечении job. Окно всплеска обрезает длительность с двух сторон.

> `results/tables/current/groups.csv` и `timeseries.csv`, `results/verified/load_step_runs.csv`, `load_rejections.csv`, `load_timeseries.csv`. Возраст готового шага от ready_at сбрасывается и не равен возрасту задачи.""",
    f"""## 3.3. Перегрузка и восстановление

Пуассоновский поток в jobs за виртуальную секунду. Для heavy интенсивность 0,5 в [0,150), 3 в [150,240), 0,3 в [240,480). Для каждого light неизменно 0,2. Вероятности long и повышенного приоритета равны 30% и 10%. Номинальная работа short и long равна 1 и 9,5 с, deadlines — 60 и 200 с. Ресурс общий — 6 слотов и 150 принятых задач. ISO дополнительно ограничивает tenant тремя слотами и 100 задачами.

{by_policy(policies)}

![Очередь и занятые слоты, seed 11](charts/queue_and_active.png)

{shares}

Слоты P2 учитывают все попытки в период всплеска. «Пропало» — доля за весь опыт, потраченная на задачи, у которых истёк срок. При общей очереди DRR отклонил {b['rejected_light1']} заявок light1 и {b['rejected_light2']} light2. У ISO эти числа равны {c['rejected_light1']} и {c['rejected_light2']}. Свободные слоты при очереди одного tenant возможны из-за квоты.

> `experiments/exp_load.py`, `results/tables/current/policies.csv`. Снимки не доказывают мгновенный максимум. Проверены интервалы всех попыток в `runs.csv`."""]


def interpretations(groups,policies,matched):
    d=next(x for x in matched if x['policy_vs_fifo']=='drr' and x['job_class']=='short' and x['tenant']=='heavy')
    pri=[r for r in data.load_csv('by_priority.csv',str(TAB/'current')) if
         (r['policy'],r['tenant'],r['job_class'],r['phase'])==('drr','heavy','short','P2_burst')]
    a,b,c=policies
    return f"""## 3.4. Кому помогает DRR

![Хвост ожидания в каждой группе](charts/waits.png)

У обоих light хвост стал короче в обоих классах. При этом медиана short выросла у обоих, а медиана long выросла у light1 и снизилась у light2. Среди heavy long и медиана, и хвост выросли. Максимальное ожидание по всем успехам выросло с {f(a['max_wait_success_v'])} до {f(b['max_wait_success_v'])} с. DRR выполнил на {b['succeeded']-a['succeeded']} задач больше, но просрочил на {b['expired']-a['expired']} больше. По пяти потокам нельзя обещать постоянный выигрыш в throughput.

### Как отбор по успеху меняет вывод

У heavy short общий p95 снизился с {f(d['fifo_p95_v'])} (N={d['fifo_N']}) до {f(d['policy_p95_v'])} (N={d['policy_N']}) с. Интервал разности [{f(d['diff_p95_boot_lo_v'])}, {f(d['diff_p95_boot_hi_v'])}] включает ноль. Если оставить одинаковые успешные поступления, p95 растёт с {f(d['matched_fifo_p95_v'])} (N={d['matched_N_fifo']}) до {f(d['matched_other_p95_v'])} (N={d['matched_N_other']}) с. Обе оценки условные. Для отклонённых job потенциальное ожидание неизвестно.

Во всплеске DRR у heavy short с приоритетами 0 и 1 истекло {pri[0]['expired']} из {pri[0]['admitted']} и {pri[1]['expired']} из {pri[1]['admitted']} соответственно. FIFO игнорирует приоритет. DRR меняет сразу два правила отбора. ISO дополнительно меняет две квоты и снижает throughput. Эти данные не разделяют эффекты каждой настройки.

> `results/tables/current/matched.csv` и `by_priority.csv`. Сопоставление по seed, времени прихода, tenant, классу, приоритету и фазе с проверкой уникальности."""


def intro(rec,e,n,groups,policies,seeds,runs,matched):
    env=rec['meta']['env']
    now=js(TAB/'current/checks.json')
    return f"""# AgentRT

## Как агент продолжает работу после сбоя

Задача агента — собрать документы, написать черновик, выбрать следующее действие, дождаться согласования при необходимости и зарегистрировать отчёт. Модель или правила предлагают действие. Код ограничивает число шагов, попыток, обращений к инструментам, доработок и учтённых токенов.

**Результат.** После аварийного завершения воркера агент продолжает работу по сохранённому шагу. При потере ACK приёмник вернул прежнюю публикацию. Распределение времени между пользователями изменилось при DRR. Наибольшая задержка выросла у отправителя основной нагрузки.

### Что и где проверено

{grid('Раздел/Объём/Проверка',[
['Recovery',f"{len(rec['rows'])} запусков",'Контроль и четыре вида сбоев, локальный приёмник'],
['Lifecycle',f"{len(e['e5'])} гонок",'E1–E7, журнал переходов, фактическое состояние при отмене'],
['Scheduling',f"{len(runs)} запусков",f"{now['sum_succeeded']} успехов в {len(groups)} отдельных группах"],
['Approval','5 запусков','Отдельная нагрузка с ожиданием ответа'],
['Автотесты',f"{n} проверка",'Автономная часть набора. Полный pytest здесь недоступен']])}

### Стенд и область применимости

Основные измерения в `results/verified/` используют симуляторы. Система {env['os']}, {env['cpu_count']} логических CPU, {env['ram_gb']} ГБ RAM, Python {env['python']}, SQLite {env['sqlite']}. Во время части опытов на машине выполнялись другие проверки. Время зависит от ОС и конкуренции за ресурсы. Сравнение использует одинаковый вход и одинаковые вычислительные лимиты FIFO и DRR.

Реальные LLM выделены в разделе 4. Архив Windows и Linux относится к предыдущей реализации. Целевой Python 3.13.7 закреплён в .python-version, Dockerfile и CI. Автономный запуск на другом интерпретаторе не подтверждает полную установку или HTTP-путь. Проверки в GitHub Actions для этой версии ещё не подтверждены.

> Все численные таблицы создаёт `python -m experiments.make_report`. Репликация и проверка данных описаны в разделе 6. Для отдельной сверки доступны `docs/audit/` и `ACCEPTANCE_AUDIT.md`."""


def approval_and_models(policies):
    ap=read_tables('current_approval')[1][0]
    meta=js(RAW/'loadappr_meta.json')
    t=data.load_csv('loadappr_timeseries.csv',str(RAW))
    jobs=data.load_csv('loadappr_jobs.csv',str(RAW))
    nw=sum(r['approval_wait_start_v'] is not None for r in jobs)
    return f"""## 3.5. Ожидание согласования под нагрузкой

Отдельный прогон DRR повторяет те же seeds, вероятность запроса approval — {meta['approval_share']*100:.0f}%, плановая задержка — {meta['approval_delay_v']:.0f} виртуальных секунд. В WAITING_EVENT вошли {nw} задач. Максимум одновременно ожидавших по снимкам — {max(col(t,'waiting_total'))}. Пик принятых задач с ожиданием — {max(col(t,'admitted_total'))} при лимите {meta['config_example']['max_queue_size']}.

{by_policy([policies[1],ap]).replace('DRR |','DRR без ожидания |',1).replace('DRR |','DRR с ожиданием |',1)}

Ожидание сохраняет место в admission, поскольку ответ может вернуть job в очередь сразу. Запись исполняемой попытки закрывается. При единственном слоте следующая job того же tenant может завершиться до approval первой. Тест с одним слотом проверяет причинную связь лучше общего графика загрузки. На нагрузке добавляется работа по обработке ответа и сокращается оставшееся время до deadline.

> `tests/test_timers_and_slots.py`, `tests/test_admission.py`, `results/verified/loadappr_*.csv`. Все шесть групп и их seeds доступны в `results/tables/current_approval/`.

## 4. Реальные модели, архивные наблюдения

{grid('Модель/Job/Вызовы/draft/decide/Выбор модели',real())}

Обе выборки получены до изменения runtime. В первой модель всегда выбрала request_approval. Во второй журнал подтверждает только вызовы draft. Наличие этапа decide в списке шагов само по себе не доказывает вызов модели. Ветка call_tool проверена тестами и правилами. Расширить выборку без доступной модели не удалось.

Отдельные файлы recovery_runs_real.csv описывают другие сценарии с авариями. Их нельзя прибавлять к этим двум демонстрациям. Отсутствие зафиксированного ответа не позволяет вывести число оплаченных токенов. Гарантии симулятора о задержке не распространяются на HTTP.

> Для каждой модели независимо сопоставлены `summary.json` и `calls.jsonl` в `results/real_llm/` и `results/real_llm_server/`. Тесты выбора — `tests/test_decide.py`."""


QUESTIONS = """## 5. Шесть вопросов задания

### Q1. Где сохраняется состояние job?

Файловая SQLite в режиме WAL хранит jobs, версию, следующий шаг, сроки, лимиты и lease. Результаты закрепляются в step_results по job_id и step_key. В step_runs остаётся история попыток. Переход, checkpoint и соответствующие служебные записи фиксируются одной транзакцией BEGIN IMMEDIATE. Следующий worker читает сохранённое продолжение. При истечении lease reaper закрывает зависшую попытку и применяет политику повторов.

> `src/agentrt/db.py`, `store.py` — claim_next, complete_step и reap_expired. Проверка — `tests/test_recovery.py`.

### Q2. Что произойдёт при падении между обновлением и отправкой события?

Следующий шаг доступен из самой БД. Для уведомлений и компенсаций запись outbox создаётся вместе с переходом. До commit изменения откатятся. После commit запись доступна relay даже после перезапуска. Relay резервирует попытку перед отправкой. При потере ACK отправка может повториться. Получатель хранит message_id, устаревший delivery_id не подтверждает новую попытку. После восьми неудачных попыток по умолчанию запись доступна в DLQ для разбора и явного повтора.

Входящий event_id уникален для всей БД. Inbox, переход и квитанция обработки записываются атомарно. Повторный event_id оставляет квитанцию duplicate. Неподходящее состояние и устаревший approval_id дают явный результат. Для исправленного события нужен новый ID.

> `src/agentrt/store.py` — _cas, submit_event, claim_outbox. `src/agentrt/worker.py` — _outbox_loop. Проверки — `tests/test_relay.py` и `tests/test_events.py`.

### Q3. Какие операции можно повторять?

Повтор create с тем же ключом в том же tenant возвращает прежнюю job. Расчёт без checkpoint и LLM или tool вызов могут повторяться. Попытки ограничены, задержка растёт с jitter. Fencing проверяет действующий lease и идентичность попытки перед записью. Уже отправленный сетевой запрос это не останавливает.

Публикация идёт отдельным шагом с ключом job_id:publish. Дедупликация находится у получателя. В тесте один логический эффект наблюдается после двух физических попыток. Обобщать это на произвольный API или весь workflow нельзя.

> `src/agentrt/agent.py`, `publisher.py`, `tests/test_idempotency.py` и `tests/test_ownership.py`.""" + PAGE + """## 5.1. Конфликты и границы гарантий

### Q4. Как разрешаются гонки cancel, deadline и completion?

SQLite сериализует записи. Переход сравнивает версию и проверяет, что job ещё активна. Первый зафиксированный терминальный переход окончателен. Допустимое approval, успешное завершение, ошибка и обработка потерянного lease проверяют deadline внутри транзакции. Cancel может выиграть и после времени deadline, если таймер ещё не зафиксировал TIMED_OUT. Решает порядок транзакций и проверок времени, а не время отправки пакета.

После cancel нельзя захватить новый шаг. Поздний результат не продвигает job. Уже начатый HTTP-вызов может закончиться. Для начатой публикации сохраняется компенсация. Получатель хранит отметку отзыва даже при приходе DELETE раньше POST. Необратимые операции требуют иного контракта.

> `src/agentrt/store.py` — cancel, _apply_event, complete_step, fail_step. `tests/test_races.py`, `tests/test_relay.py` и E5.

### Q5. Как обеспечивается fairness при перегрузке?

FIFO выбирает первый готовый шаг. DRR хранит в БД остаток бюджета каждого tenant и позицию обхода. Квант умножается на вес, стоимость шага оценивается по классу. Внутри tenant к приоритету добавляется время ожидания, делённое на интервал aging. При постоянном спросе и ограниченных приоритетах это сокращает риск вытеснения. Гарантированной верхней границы ожидания нет. Долгий шаг не вытесняется, а короткая job конкурирует повторно на каждой границе.

Глобальная и персональная квоты ограничивают открытые попытки. Общий предел принятых job включает ожидание события. При переполнении API возвращает 429. Для изоляции на входе нужен также max_queue_per_tenant. Квоты могут оставлять слоты свободными. При длительной перегрузке возможны отказы и истечение срока.

> `src/agentrt/scheduler.py`, `store.py` — create_job и claim_next. `tests/test_admission.py`, `tests/test_scheduling.py`, `results/tables/current/`.

### Q6. Где проходит граница ответственности инфраструктуры?

SQLite обеспечивает атомарность, ограничения уникальности и исполнение заданных приложением триггеров. WAL с synchronous=NORMAL рассчитан на рестарт процесса. При потере питания последние транзакции могут быть потеряны. Писатель один. Внешнего брокера нет. HTTP переносит запрос, Docker запускает процессы и подключает тома. Приложение определяет допустимые переходы, таймеры, владение попыткой, outbox, DLQ и планирование. Дедупликация удалённых эффектов зависит от приёмника.

> `src/agentrt/db.py`, `states.py`, `publisher.py`, `docker-compose.yml`, `tests/test_states.py`. Устная версия — `docs/answers.md`."""



def repeat(n):
    stats=js(TAB/'current/checks.json')
    ap=js(TAB/'current_approval/checks.json')
    return f"""## 6. Воспроизведение и приёмка

Из корня репозитория в виртуальном окружении Python 3.13.7 установите `python -m pip install -r requirements.txt -r requirements-report.txt`. Для Bash задайте `export PYTHONPATH=src`, для Windows PowerShell — `$env:PYTHONPATH = "src"`. Запустите `python -m pytest -q`. Автономная проверка — `python scripts/test_offline.py`.

### Новый набор измерений

Используйте свободную папку results/work/recheck. Команды для локального receiver повторяют этот опыт. Для отдельной проверки HTTP поменяйте транспорт на http в другой папке.

`python -m experiments.exp_recovery --publisher local --reps 10 --out results/work/recheck`

`python -m experiments.exp_events --race-reps 300 --seed 7 --out results/work/recheck`

`python -m experiments.exp_load --seeds 11,12,13,14,15 --policies fifo,drr,drr_iso --scale 0.1 --out results/work/recheck`

`python -m experiments.exp_load --seeds 11,12,13,14,15 --policies drr --scale 0.1 --approval-share 0.5 --approval-delay 20 --prefix loadappr_ --out results/work/recheck`

`python -m experiments.ci_check results/work/recheck --reps 10 --race-reps 300 --with-load --approval`

Сумма длительностей нагрузочных запусков — {stats['total_recorded_real_seconds']} и {ap['total_recorded_real_seconds']} реальных секунд для основного и дополнительного опытов. Прогон с одним seed лежит в results/smoke и не входит в итоговые таблицы.

### Повторная сборка опубликованных данных

`python -m experiments.make_report` сначала проверяет `results/verified/`. Пересчитываются таблицы, графики, интерактивный файл, этот отчёт и памятка. Для сравнения с новым прогоном используйте `python -m experiments.part3_audit --source results/work/recheck --output results/work/comparison`. Сохранённые данные при этом остаются прежними.

{grid('Критерий/Вес/Доказательство и граница',[
['Recovery',30,'S1–S4 и tests/test_ownership.py. Транспорт HTTP требует отдельного прогона.'],
['Lifecycle',25,'E1–E7 и tests/test_relay.py. Физическая отмена внешнего вызова не доказана.'],
['Scheduling',25,'Парные трассы и измерения слотов. Пять seeds, ускоренный стенд.'],
['Analysis',20,f'Raw, скрипты, {n} автономная проверка. Полная CI-сборка не подтверждена.']])}

> Вес задаёт преподаватель. Итоговый балл не присваивается. Полная матрица и ограничения — `ACCEPTANCE_AUDIT.md` и `FIXES_AND_LIMITATIONS.md`."""


def aide(rec,e,n,groups,policies,seeds,runs,matched):
    cases=rec['cases']
    run=[r for r in e['e7'] if r['cancel_in']=='RUNNING']
    ins=summary(e['e1'],'event_to_transition_ms')
    stop=summary(run,'stop_latency_ms')
    def key(r):
        return r['tenant'],r['job_class']
    def waits(r):
        return f"{f(r['p50_v'])} / {f(r['p95_v'])} ({r['N_wait']})"
    table=grid('Группа/FIFO/DRR/DRR ISO',([r['tenant']+' '+r['job_class']]+
        [waits(t) for t in groups if key(t)==key(r)] for r in groups if r['policy']=='fifo'))
    a,b,c=policies
    return f"""# AgentRT  /  защита за одну страницу

## От документа до публикации

API или CLI → Store → SQLite WAL. Worker берёт один шаг, агент вызывает tool или LLM, сохраняет результат и выбирает действие. WAITING_EVENT держит место приёма без слота. После approval → save → publish. Отдельная БД приёмника. См. `docs/architecture.md`, `src/agentrt/store.py` и `publisher.py`.

**ACK потерян?** Create защищён парой tenant и key. Получатель сравнивает job_id:publish и содержимое. S3a и S3b дают по {cases[4]['phys']} попыток и {cases[4]['logical']} записей, дублей {cases[4]['dups']}. У LLM возможен повтор. S2a дал {cases[2]['unknown']} неизвестных исходов. Медиана возобновления от ready — {f(cases[2]['resume_ready_p50'],3)} с. S4 исчерпал четыре попытки. Seeds 1000–1009.

**Два одинаковых имени?** Проверяются incarnation, открытая попытка, токен и срок lease. Обычные настройки — 3 с, heartbeat 0,25 с, backoff с базой 0,5 с и потолком 8 с. В Part 1 lease 2 с. Outbox фиксируется с переходом, relay повторяет отправку, после восьми неудачных попыток — DLQ. См. `config.py`, `tests/test_ownership.py`, `tests/test_relay.py`.

**Гонка?** Первый terminal commit окончателен. Approval проверяет approval_id и время. Cancel может опередить таймер. Поздний результат отбрасывается, публикацию можно отозвать. E5, seed 7, ±50 мс, {len(e['e5'])} гонок. E3 — {sum(col(e['e3'],'duplicates'))} дублей. E1 p50 / p95 (N) — {ins[0]} / {ins[1]} мс. E7 RUNNING — {stop[0]} / {stop[1]} мс, хвост ориентировочный.

> `results/verified/recovery_runs.csv`, `events_e*.csv`. Архив реальных LLM отдельно — `results/real_llm/summary.json` и `real_llm_server/summary.json`. По 3 job, соответственно 9 и 6 вызовов. Решения модели зафиксированы лишь в первой серии, все request_approval.

## Ожидание p50 / p95 (N) в виртуальных секундах

{table}

{by_policy(policies)}

Seeds 11–15, масштаб 0,1. Фазы 0–150, 150–240, 240–480. Лимиты 6 слотов и 150 принятых. ISO добавляет 3 и 100 на tenant. Число N — успешные job, одна сумма ожиданий на job. У heavy long хвост вырос. DRR отклонил {b['rejected_light1']} и {b['rejected_light2']} у light, ISO — {c['rejected_light1']} и {c['rejected_light2']}. DRR тратит бюджет по стоимости шага. Aging снижает риск вытеснения. Длинный шаг не прерывается.

> `results/tables/current/groups.csv`, `policies.csv` и `experiments/exp_load.py`. Пять seeds дают ориентировочный bootstrap. Один writer, NORMAL, нет гарантии сохранения последнего commit при потере питания.

## Запуск из корня с PYTHONPATH=src

`bash demo.sh` или `.\\demo.ps1` • `python -m pytest -q` • `python -m experiments.make_report`

`python -m experiments.ci_check results/verified --reps 10 --race-reps 300 --with-load --approval`

Автономный набор — {n} успешная проверка на Python 3.12.16 (`results/verified/offline_tests.txt`). Полный pytest на 3.13.7, Docker и Windows здесь не проверены. Резерв — `demo_recorded_output.txt`.
"""


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-pdf',action='store_true')
    args=parser.parse_args()
    subprocess.run([sys.executable,'-m','experiments.ci_check',str(RAW),'--reps','10','--race-reps','300',
                    '--with-load','--approval'],check=True,cwd=BASE)
    part3_audit.build()
    args_data=read()
    rec,e,n,groups,policies,seeds,runs,matched=args_data
    from charts.build import build
    build(rec['cases'])
    subprocess.run([sys.executable,str(BASE/'charts/explore.py'),str(TAB),str(BASE/'charts/part3.html')],check=True)
    sections=[intro(*args_data),recovery_pages(rec),events_page(e),*load_pages(*args_data[3:]),
              interpretations(groups,policies,matched),approval_and_models(policies),QUESTIONS,repeat(n)]
    for name,md in [('REPORT',PAGE.join(sections)),('one_page_cheatsheet',aide(*args_data))]:
        (BASE/(name+'.md')).write_text(md.strip()+'\n',encoding='utf-8')
        if not args.no_pdf:
            from experiments.defence_pdf import write_pdf
            write_pdf(md,BASE/(name+'.pdf'),small=name!='REPORT')
        print(name,md.count('<!-- page -->')+1,'pages')


if __name__=='__main__':
    main()
