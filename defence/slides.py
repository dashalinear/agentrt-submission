"""Assemble the slide data from the same raw cohorts as the report."""
from pathlib import Path
from statistics import mean
import json
import re
from experiments.make_report import BASE, RAW, TAB, read, real, js, data, f, summary

rec,e,n,g,p,seeds,runs,matched = read()
c=rec['cases']
a,b,iso=p
notes=js(BASE/'defence/notes.json')
slides=[]
series=data.load_csv('load_timeseries.csv',str(RAW))
def ts(k):
    return [[round(mean(r[k] for r in series if r['policy']==spec['policy'] and
        r['seed']==11 and i<=r['t_v']<i+5),3) for i in range(0,480,5)] for spec in p]


def add(title, sub='', body=None, footer='', refs=(), kind='rows', **kw):
    nd=notes[len(slides)]
    assert nd['n']==len(slides)+1
    refs=list(dict.fromkeys(nd['refs']+list(refs)))
    slides.append(dict(n=nd['n'],title=title,sub=sub.rstrip('.'),body=body,footer=footer,refs=refs,
                       speech=nd['speech'],kind=kind,**kw))


def tbl(title,sub,rows,widths,footer='',refs=(),**kw):
    add(title,sub,rows,footer,refs,kind='table',widths=widths,**kw)


add('AgentRT','How a report-writing agent recovers after a crash',
    footer='After losing an ACK, the worker can retry without publishing twice.',
    kind='cover',refs=['results/verified/recovery_runs.csv:52-61'])
add('What survives a worker crash?', 'A report can take longer to approve than the worker process lives.',[
   ['The agent','Retrieves documents, drafts a report and decides whether to fetch more evidence, ask for approval or finish.'],
   ['The harness','Saves each completed step, schedules the next attempt and limits retries, tokens and tool calls.'],
   ['After a restart','A new worker reads the pending step. An approval request keeps its original ID and deadline.']],
   refs=['src/agentrt/config.py:16-28','results/verified/events_e6_restart_wait.csv:1-16'])
add('Why I chose SQLite for a single host','One local transaction can save a checkpoint and the work it triggers.',[
   ['SQLite in WAL mode','Serializes writes, enforces unique keys and runs the transition triggers defined by the application.'],
   ['Python and asyncio','Workers claim a step, release the write lock and call the provider. The runtime manages timers, retries and quotas.'],
   ['Failure boundary','A committed step survives a process exit. With synchronous=NORMAL, a power loss can still erase recent commits.']],
   refs=['src/agentrt/db.py:1-36','src/agentrt/worker.py:56-137'])
add('The worker calls providers outside the transaction',
    'The API and worker share a state file. The receiver owns its publication records.',
    kind='architecture',footer='Compose uses HTTP. The recovery test uses a local client and a separate receiver database.',
    refs=['results/verified/recovery_meta.json:1-19','src/agentrt/publisher.py:194-250'])
add('The queue connects steps and retries',
    'Workers claim queued jobs. The four terminal states have no outgoing transitions.',
    [['From','Other allowed destinations'],['QUEUED','CANCELLED or TIMED_OUT'],
     ['RUNNING','SUCCEEDED, FAILED, CANCELLED or TIMED_OUT'],
     ['WAITING_EVENT','FAILED, CANCELLED or TIMED_OUT']],
    kind='states',refs=['src/agentrt/states.py:13-36'])
tbl('An approval has to match the current draft',
    'The job ID comes from the route. The event body carries event_id, type and payload.',
    [['Incoming event','Decision recorded in the same transaction'],
     ['Repeated event_id','Record a duplicate receipt. Skip the transition.'],
     ['Approval outside the wait','Record ignored_state for an active job in the wrong state.'],
     ['Old approval_id','Record ignored_stale_approval. Keep the current draft.'],
     ['Valid approval or rejection','Queue the next step or fail if revisions are exhausted.'],
     ['Job already terminal','Record ignored_terminal for a new event. Preserve the result.']],
    [370,798],'An approval must include the current approval_id. A corrected event needs a new ID.',
    refs=['src/agentrt/api.py:35-97','src/agentrt/store.py:175-240'])
add('The receiver makes publication retries safe',
    'A worker can crash after the external write but before saving its own checkpoint.',[
    ['Create once','A tenant and an idempotency key identify one job. A repeated create returns the original job ID.'],
    ['Publish again','The worker reuses the saved report body and the key job_id:publish. The receiver compares the content hash.'],
    ['Check the result','Matching content returns the original publication ID. A different body under the same key causes a conflict.']],
    footer='This guarantee depends on the receiver retaining the key.')
names=['Control','S1   Between steps','S2a  Mid-call, new name','S2b  Mid-call, same name',
       'S3a  After publishing','S3b  Lost ACK','S4   Retry limit']
durations=[float(f(r['total_p50'],3)) for r in c]
add('Recovery time depends on the failed step',
    'Simulator with a local receiver. Each case has 10 jobs. S4 ends in FAILED.',
    [['Case','Job p50 (s)','Ready p50 (s)']]+[[label,f(r['total_p50'],3),f(r['resume_ready_p50'],3)]
      for label,r in zip(names,c)],
    f"Each S3 case produced {c[4]['phys']} requests, {c[4]['logical']} publications and {c[4]['dups']} duplicates. Ready measures the delay to the next step.",
    refs=['results/verified/recovery_meta.json:1-80','experiments/report_data.py:53-94'],
    kind='recovery',durations=durations)
add('A lease cannot tell us what the model billed',
    'Both mid-call crashes leave an unfinished provider record.',[
     ['Uncertain outcome',f"Each variant has {c[2]['unknown']} calls with no recorded response and {c[2]['rep_llm']} repeated LLM calls. The provider may have processed both attempts."],
     ['Fencing','The database verifies the worker instance, lease token, open attempt and expiry before it accepts a result.'],
     ['Cost estimate',f"An assumed 200 output tokens per interruption gives {c[2]['extra_upper']:,} extra tokens per variant including prompts. Actual usage is unknown."]],
     refs=['results/verified/recovery_meta.json:82-96','src/agentrt/store.py:290-326'])
e5=e['summary']['e5']
add('The first valid terminal transition wins',
    'E1–E6 cover approval, timeout, duplicates, late replies, races and restart.',[
     ['Approval','The job must be waiting and the approval ID must match. If the deadline has passed, the job times out.'],
     ['Cancel or finish','Cancel can win before the timer commits, even past the deadline. Completion checks the deadline and the active lease.'],
     ['Late work','The worker discards a late result. If publication began, the outbox records a withdrawal. The receiver blocks a delayed write.']],
    f"E5 scheduled cancel at deadline ±50 ms. {e5['published_then_retracted']} publications were withdrawn across {e5['reps']} races.",
    refs=['tests/test_relay.py','src/agentrt/store.py:162-240','src/agentrt/store.py:353-394'])
lat=[]
for name,key in [('Receipt to transition','event_to_transition_ms'),('Receipt to commit return','event_to_commit_return_ms'),
                 ('Receipt to next step','event_to_next_step_start_ms')]:
    lat.append([name,*summary(e['e1'],key)])
for st in ('RUNNING','QUEUED','WAITING_EVENT'):
    lat.append(['Cancel in '+st,*summary([r for r in e['e7'] if r['cancel_in']==st],'stop_latency_ms')])
e3=e['summary']['e3']
tbl('Local cancellation can outlast the state change',
    f"E3 detected {e3['duplicates_detected']} duplicates. E4 ignored {len(e['e4'])} late approvals. No terminal state changed.",
    [['Local interval','p50 (ms)','p95 in ms (N)','Range (ms)']]+lat,[420,196,272,280],
    'The running sample is small. Zero means no step was active. A remote call may continue.',
    refs=['results/verified/events_e1_approval.csv:1-101','results/verified/events_e7_cancel_stop.csv:1-46',
          'results/verified/events_summary.json:86-121','results/verified/events_transitions.jsonl'])
ap=data.load_csv('loadappr_timeseries.csv',str(RAW))
add('Waiting for approval frees an execution slot',
    'Admission still counts the waiting job because it may return to the queue.',[
    ['One-slot test','Job A waits for approval. Job B belongs to the same tenant and finishes while A is still waiting.'],
    ['Restart test',f"All {len(e['e6'])} restart cases kept their deadline and approval ID. No execution attempt stayed open during the wait."],
    ['Under load',f"At most {max(r['waiting_total'] for r in ap)} jobs were waiting in a sample. Admitted jobs peaked at {max(r['admitted_total'] for r in ap)} with a limit of 150."]],
    refs=['results/verified/loadappr_timeseries.csv','results/verified/loadappr_meta.json','results/verified/events_e6_restart_wait.csv:1-16'])
tbl('Scheduling and admission solve different problems',
    'The scheduler chooses among eligible steps. Admission can reject a job before that choice.',
    [['Policy','Next step','Limits per tenant'],
     ['FIFO','The earliest ready step goes first. Priority has no effect.','6 slots and a shared queue'],
     ['DRR','Each tenant earns credit and spends the estimated cost of a step. Waiting raises priority.','6 slots and a shared queue'],
     ['DRR ISO','The same scheduler also enforces two tenant quotas.','3 slots and 100 admitted jobs']],
    [185,626,357],'Every policy has 6 global slots and an admission limit of 150. A full queue returns HTTP 429.',
    refs=['experiments/exp_load.py:27-78','src/agentrt/api.py'])
tbl('Five arrival traces drive all three policies',
    f"Seeds 11–15 give {a['offered']:,} arrivals per policy. One virtual second lasts 0.1 wall-clock seconds.",
    [['Phase','Virtual time (s)','heavy','light1','light2'],
     ['Steady load','0 to 150','0.5','0.2','0.2'],['Burst','150 to 240','3.0','0.2','0.2'],
     ['Recovery','240 to 480','0.3','0.2','0.2']],
    [300,250,206,206,206],
    'Rates are jobs per virtual second. Short and long jobs need about 1 and 9.5 seconds of work. Their deadlines are 60 and 200 seconds.',
    refs=['results/verified/load_meta.json:13-84','results/tables/current/runs.csv:1-16','results/tables/current/checks.json'])
jobg=[(u,k) for u in ['heavy','light1','light2'] for k in ('short','long')]
waits=[[u+' '+k]+[f"{f(r['p50_v'])} / {f(r['p95_v'])} ({r['N_wait']})" for r in g if (r['tenant'],r['job_class'])==(u,k)] for u,k in jobg]
tbl('DRR cuts tail waits for both smaller tenants',
    'Each cell shows p50 / p95 (N) in virtual seconds. Each successful job contributes one total wait.',
    [['Tenant and class','FIFO','DRR','DRR ISO']]+waits,[252,302,307,307],
    'Long jobs from heavy wait longer under DRR. Small samples make individual seed estimates uncertain.',
    refs=['results/tables/current/groups.csv:1-19','results/tables/current/by_seed.csv:1-91','results/verified/load_jobs.csv'])
compare=[['Across five traces','FIFO','DRR','DRR ISO']]
for key,label,dp in [('succeeded','Successful jobs',0),('jobs_per_v_s','Jobs per virtual second',3),
    ('rejected','Rejected at admission',0),('expired','Expired after admission',0),
    ('max_wait_success_v','Max successful wait (s)',2),('oldest_job_exit_v','Oldest queued job (s)',2)]:
    compare.append([label]+[f(r[key],dp) for r in p])
compare.append(['Burst work by tenant (%)']+[' / '.join(f(r['share_'+u+'_pct'],1) for u in ['heavy','light1','light2']) for r in p])
tbl('Tenant quotas protect admission at a cost',
    f"DRR rejected {b['rejected_light1']} jobs from light1 and {b['rejected_light2']} from light2. DRR ISO accepted every job from both.",
    compare,[353,270,270,275],'Burst shares list heavy, light1 and light2 in order. They measure time spent on successful steps.',
    refs=['results/tables/current/policies.csv:1-4','experiments/part3_audit.py:270-299'])
add('The queue drains as the burst subsides',
    'Seed 11, five-second means. The burst lasts from 150 to 240 virtual seconds.',
    kind='load',queue=ts('queued_total'),active=ts('active_total'),
    refs=['results/verified/load_timeseries.csv','results/tables/current/runs.csv:1-16','defence/slides.py'])
m=matched[0]
tbl('The comparison changes with the set of jobs',
    'A running step keeps its slot. A short job must also compete again after each step.',
    [['Heavy tenant, short jobs','FIFO p95 (N)','DRR p95 (N)'],
     ['All successful arrivals',f"{f(m['fifo_p95_v'])} ({m['fifo_N']})",f"{f(m['policy_p95_v'])} ({m['policy_N']})"],
     ['Same arrivals successful in both',f"{f(m['matched_fifo_p95_v'])} ({m['matched_N_fifo']})",f"{f(m['matched_other_p95_v'])} ({m['matched_N_other']})"]],
    [552,308,308],'Waits are in virtual seconds. Neither comparison includes rejected jobs. Aging reduces the risk of starvation but gives no fixed wait bound.',
    refs=['results/tables/current/matched.csv:1-2','results/tables/current/by_priority.csv','src/agentrt/scheduler.py:18-100'])
tbl('Six questions about the execution contract','',
    [['Course question','Answer for this implementation'],
     ['1   Where is state?','SQLite stores jobs, attempts, timers and step results.'],
     ['2   What if sending fails?','The outbox survives commit. A relay retries pending messages.'],
     ['3   What can repeat?','Model and tool calls can repeat. The receiver deduplicates writes.'],
     ['4   Which event wins?','The first valid terminal commit wins after the relevant time checks.'],
     ['5   What limits overload?','DRR shares work. Admission quotas reject excess demand.'],
     ['6   Who guarantees what?','SQLite commits atomically. Application code defines the policy.']],
    [374,794],refs=['docs/answers.md','REPORT.md'])
add('What I verified locally',
    f"Python 3.12.16 on macOS ran {n} offline checks. The target environment uses Python 3.13.7.",[
    ['Automated tests','python -m pytest -q\nThe complete dependency set still needs a run on the pinned version.'],
    ['Experiments',f"python -m experiments.exp_load\nThe 15 main runs took {f(sum(r['wall_s'] for r in runs),2)} wall-clock seconds in total."],
    ['Rebuild','python -m experiments.make_report\nThe report reads the versioned measurements and checks each cohort.']],
    'From the repo root, set PYTHONPATH to src. Start the demo with bash demo.sh.',
    refs=['results/verified/offline_tests.txt','results/tables/current/checks.json','README.md','.github/workflows/ci.yml','demo.sh'])
tbl('Two archived runs used real language models',
    'Failure injection and load testing used simulators. The model evidence comes from separate runs.',
    [['Model','Jobs','LLM calls','Draft calls','Decision calls']]+[r[:5] for r in real()],
    [350,150,194,214,260],
    'All three recorded model decisions requested approval. The server run has no recorded model decision. Tests exercise the tool branch.',
    refs=['tests/test_decide.py'])
add('What would change in production?',
    'The experiments cover process failure on a single host.',[
     ['Storage','Test a replicated store under failover. Recheck transaction isolation, lease ownership and recovery after power loss.'],
     ['External effects','Require durable receiver keys, audit unknown calls against provider records and alert on dead letters.'],
     ['Capacity','Repeat at real speed with more independent traces. Test sustained overload and measure provider cost separately.']],
    refs=['FIXES_AND_LIMITATIONS.md','src/agentrt/store.py:493-549'])
tbl('What the live demo can establish','The course assigns the weights below. Each claim has an observable check.',
    [['Assessment area','Weight','Evidence to inspect'],
     ['Recovery and idempotency','30','Kill the worker, then compare attempts with receiver records.'],
     ['Event lifecycle','25','Replay approval and send a late event after cancellation.'],
     ['Backpressure and fairness','25','Fill the queue and compare access for a second tenant.'],
     ['Reproducibility and analysis','20','Recompute wait times and counts from successful jobs.']],
    [370,154,644],'The receiver recorded one publication per key even when the worker sent the request twice.',
    refs=['demo_script.md','ACCEPTANCE_AUDIT.md','results/verified/recovery_runs.csv:42-61'])
tbl('Backup  /  How to trace a single job','Start with job_id. Follow the step key, attempt number and event ID across the two databases.',
    [['Record','What to inspect'],
     ['jobs','State, version, next step, deadline, approval ID and lease.'],
     ['step_results and step_runs','The saved result for each key and the history of physical attempts.'],
     ['transitions and timers','State changes and deadlines that survive a restart.'],
     ['events and event_receipts','One inbox record per event ID and a receipt for each delivery.'],
     ['outbox','Message ID, attempt count, delivery ID and final disposition.'],
     ['Receiver database','Publication key, content hash and record of any withdrawal.']],
    [380,788],refs=['src/agentrt/db.py','src/agentrt/publisher.py'])
tbl('Backup  /  Retries have separate limits','These are the normal runtime settings. The experiments override some timeouts.',
    [['Scope','Default','How the limit works'],
     ['Step','4 attempts','A permanent error fails immediately.'],
     ['Lease','3 seconds','A worker aims to renew every 250 ms.'],
     ['Retry delay','0.5 s base, 8 s cap','Exponential backoff with jitter uses a capped delay.'],
     ['Outbox','8 attempts','Missing ACKs can send a message to the DLQ.'],
     ['Operator replay','One message','A replay keeps the original message ID.']],
    [226,259,683],'Inspect dead letters with python -m agentrt.cli dlq --db state.db before replaying a message.',
    refs=['src/agentrt/config.py:16-64','src/agentrt/cli.py','tests/test_relay.py'])



slides[14]['speech'] = ('Я сравню лёгкую и тяжёлую нагрузку. У light1 для коротких задач p95 упал с 47,80 секунды при N=301 до 1,19 при N=345. '
    'При этом медиана немного выросла. У heavy для длинных задач хвост стал хуже. Здесь я учитываю только успешные задачи. Для каждой складываю все интервалы ожидания готового шага, поэтому одна задача даёт одно наблюдение. Разброс по запускам вынесен в отчёт. Для bootstrap я повторно выбирала целые потоки, сохраняя зависимости внутри них. При пяти исходных потоках интервал ориентировочный. В малых группах хвост чувствителен к отдельным задачам.')
slides[15]['speech'] = ('Обычный DRR дал 2135 успешных задач против 2108 у FIFO. Он принял больше работы, но и срок истёк у большего числа задач. Лёгкие пользователи получили двадцать и девятнадцать отказов. После включения персональных квот у них не было отказов, зато общая пропускная способность снизилась. Для неё я делю число успехов на суммарное время прогонов в виртуальных секундах. Доли вычислены иначе. Я учитываю занятое время успешных шагов в окне перегрузки. Сюда входят даже шаги задач, у которых потом истёк срок. Доля работы и число готовых отчётов могут различаться.')
slides[17]['speech'] = ('Короткая задача ждёт освобождения слота, когда все воркеры заняты длинными шагами. Планировщик решает, кому дать ресурс, только на границе шагов. Для heavy short по общим успешным выборкам разница p95 невелика. Но состав выборок различается. Я оставила 585 заявок, которые успешно завершились при обеих политиках. Для этих 585 задач p95 у FIFO равен 29,35 секунды, у DRR — 53,62. Меняется даже направление сравнения. Отбор по общему успеху тоже исключает просроченные и отклонённые заявки. Поэтому вместе с задержками я показываю потери и пропускную способность.')
spoken=['# AgentRT · речь к защите','Основные слайды 1–23. На каждый отведено 45–50 с при спокойном темпе около 110 слов в минуту. Расчётное время 17–19 минут. Слайды 24–25 оставлены для вопросов. Время выступления с человеком не измерялось.']
mapping=['# AgentRT · происхождение утверждений на слайдах',
 'Файлы внутри репозитория отсчитываются от его корня. Текст тезиса и все численные строки видны ниже вместе с основаниями. Расчёты выполняет `defence/slides.py`. Порядок чисел повторяет заголовки таблиц. Для результатов модели источники отделены от симулятора.']
for item in slides:
    title=f"## {item['n']:02d} · {item['title']}"
    links=[]
    for src in item['refs']:
        path,_,lines=src.partition(':')
        assert (BASE/path).is_file(),src
        if lines:
            assert int(lines.split('-')[-1])<=len((BASE/path).read_bytes().splitlines()),src
        links.append(f"[{src}]({path}"+('#L'+lines.replace('-','-L') if lines else '')+')')
    s='Основания — '+' · '.join(links)+'.'
    spoken.extend([title,item['speech'],s])
    mapping.extend([title])
    if item['sub']: mapping.append(item['sub'])
    if item['body']:
        mapping.append('\n'.join('- '+' · '.join(map(str,row)).replace('\n',' ') for row in item['body']))
    if item['footer']: mapping.append(item['footer'])
    if item['n']==4: mapping.append('Связи API/CLI, Store, SQLite, worker, tool/LLM и отдельного receiver — docs/architecture.md, раздел «Компоненты».')
    if item['n']==5: mapping.append('Стрелки для активных состояний и остальные переходы в таблице в сумме дают 13 пар из ALLOWED_TRANSITIONS.')
    if item['n']==17: mapping.append('Средние queued_total и active_total по seed 11, policy и 96 полуоткрытым интервалам шириной 5 виртуальных секунд. Последняя точка соответствует интервалу [475, 480).')
    mapping.append(s)
assert len(slides)==25
(BASE/'.build').mkdir(exist_ok=True)
(BASE/'.build/slides.json').write_text(json.dumps(slides,ensure_ascii=False,indent=2),encoding='utf-8')
for name,lines in [('speaker_notes',spoken),('slide_source_map',mapping)]:
    (BASE/(name+'.md')).write_text('\n\n'.join(lines)+'\n',encoding='utf-8')
