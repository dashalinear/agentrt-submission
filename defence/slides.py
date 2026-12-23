"""Single content model for the PowerPoint, HTML and source index."""
import json
from pathlib import Path
import re
from collections import Counter
from statistics import mean, median
from experiments.make_report import BASE, RAW, TAB, read, real, js, data, f, summary, prior_ci

rec, e, offline, g, p, seeds, runs, matched = read()
c = rec['cases']
a, b, iso = p
notes = js(BASE / 'defence/notes.json')
slides = []
series = data.load_csv('load_timeseries.csv', str(RAW))
pnames = ['FIFO', 'DRR', 'ISO']
cases = ['Control', 'S1', 'S2a', 'S2b', 'S3a', 'S3b', 'S4']
groups = [(t, k) for t in ('heavy', 'light1', 'light2') for k in ('short', 'long')]
cohorts = [[r for r in g if (r['tenant'],r['job_class']) == pair] for pair in groups]
assert all([r['policy'] for r in cohort] == ['fifo','drr','drr_iso'] for cohort in cohorts)


def ts(k):
    return [[round(mean(r[k] for r in series if r['policy'] == spec['policy'] and
        r['seed'] == 11 and i <= r['t_v'] < i+5), 3) for i in range(0,480,5)] for spec in p]


def add(title, sub, body, footer, refs, kind='table', widths=None, **kw):
    n = len(slides)+1
    assert not title.endswith('.') and not sub.endswith('.')
    if widths:
        assert sum(widths) == 1408 and all(len(row) == len(widths) for row in body), n
    slides.append(dict(n=n,title=title,sub=sub,body=body,footer=footer,refs=refs,
                       kind=kind,widths=widths,speech=notes[n-1],**kw))


recovery = ['results/verified/recovery_runs.csv, grouped by case. N counts jobs. Repeats sum repeated_llm_calls and repeated_tool_calls separately.',
            'REPORT.md, sections 1 and 1.1. Recovery starts at worker readiness. results/verified/recovery_calls.jsonl and recovery_step_runs.jsonl.']
events = ['REPORT.md, section 2. results/verified/events_e1_approval.csv through events_e7_cancel_stop.csv. experiments/exp_events.py, e1_approval_on_time through e7_cancel_stop.',
          'results/verified/events_transitions.jsonl, src/agentrt/store.py, cancel, _apply_event and complete_step.']
load = ['results/verified/load_jobs.csv, wait_total_v by policy, tenant and job_class. results/tables/current/groups.csv, p50_v, p95_v, N_wait, max_v and admitted_* with N_admitted.',
        'REPORT.md, sections 3 and 3.1. experiments/part3_audit.py. One observation per job. Time unit is the virtual second.']
pol = ['results/tables/current/policies.csv, jobs_per_v_s, max_wait_success_v, oldest_job_exit_v, rejected, expired, share_*_pct. REPORT.md, sections 3.2 to 3.4.',
       'results/verified/load_meta.json, load_jobs.csv, load_rejections.csv and load_step_runs.csv. experiments/exp_load.py, PHASES and POLICIES.']
llm = ['results/real_llm/summary.json and calls.jsonl, results/real_llm_server/summary.json and calls.jsonl. Count ordinary draft and decide calls only. REPORT.md, section 4.']
race = Counter(r['final'] for r in e['e5'])
dup = sum(r['duplicates'] for r in e['e3'])
published = sum(r['logical_publications'] for r in e['e3'])
retract = sum(r['publication_retracted'] for r in e['e5'])
terminal = [json.loads(v) for v in (RAW/'events_transitions.jsonl').read_text().splitlines()]
from agentrt.states import is_allowed, TERMINAL
assert all(not t['src'] or (is_allowed(t['src'], t['dst']) and t['src'] not in TERMINAL) for t in terminal)

add('AgentRT','Long-running agent tasks and an event-driven harness',
    [['Recovery','A new worker resumes from a durable checkpoint.'],
     ['Redelivery','The test receiver records one publication after a lost reply.'],
     ['Scheduling','DRR shortens the longest waits for light tenants at a cost to heavy jobs.']],
    '', recovery+load, 'cover')
add('Why run the agent on SQLite?',
    'A report can outlive its worker, its approval request or the connection to the publisher',
    [['Report agent','Fetch documents and draft a report. A decision step can request more evidence, ask for approval or finish.'],
     ['SQLite WAL','Transactions commit a step and its checkpoint together. Database triggers reject illegal transitions. One writer serializes changes.'],
     ['AgentRT','The harness decides when to retry, which worker may write and who gets the next execution slot.']],
    'A single host makes process failures easy to reproduce. Losing the host is outside this experiment.',
    ['README.md, Why build a runtime? src/agentrt/agent.py, decision and publication steps.','src/agentrt/db.py, connection and triggers. src/agentrt/store.py, _cas and complete_step.'], 'rows')
add('What survives a worker restart?',
    'The store records the next step, completed results, deadlines and approval identity',
    [],'Any active job can cancel or time out. Running and waiting jobs can fail. Only a running job can succeed.',
    ['src/agentrt/states.py, ALLOWED_TRANSITIONS. src/agentrt/db.py, jobs and step_results.','src/agentrt/store.py, claim_next, _apply_event and complete_step. src/agentrt/worker.py, outbox relay. src/agentrt/publisher.py, receiver storage.'],
    'architecture')
add('Which retries can change the result?',
    'An approval carries event_id, job_id, type and payload. The payload identifies the approval request',
    [['Boundary','Identity','What happens on replay'],
     ['Create','Tenant and key','The same key returns the existing job within that tenant.'],
     ['Approval','event_id and approval_id','The inbox detects duplicates. A wrong state or stale approval cannot advance the job.'],
     ['Notification','Outbox message ID','One transaction writes the state and outbox row. A relay retries delivery.'],
     ['Publication','Idempotency-Key','After a lost ACK, the receiver returns the existing record for job_id:publish.']],
    'LLM and tool attempts can repeat. The receiver’s durable key limits the logical publication to one.',
    ['src/agentrt/api.py, EventIn and routes. src/agentrt/store.py, create_job, submit_event and _outbox.','src/agentrt/publisher.py, publish and notify. tests/test_idempotency.py, tests/test_relay.py.']+recovery,
    widths=[254,350,804])
faults = ['Between steps','LLM call, new worker label','LLM call, same label','After publisher commit','Lost ACK, worker alive','Repeated transient errors']
add('A retry can repeat work without a second publication',
    'Simulator, 10 jobs per row. Resume time is the median from worker readiness to the next step',
    [['Failure scenario','N','LLM repeats','Tool repeats','Duplicates','Resume (s)']]+
    [[cases[i]+'   '+faults[i-1], r['n'],r['rep_llm'],r['rep_tool'],r['dups'], f(r['resume_ready_p50'],3)] for i,r in enumerate(c) if i],
    'Each interrupted-call group had 10 unknown outcomes. Each lost-reply group sent 20 requests for 10 records.',
    recovery+['experiments/exp_recovery.py, CASES. S4 exhausted all four attempts. A dash means no replacement worker.'],
    widths=[464,79,224,210,195,236])
add('When cancellation and completion race',
    'The first terminal transaction wins. Approval and completion also check the deadline inside the transaction',
    [['E1 and E2','A matching approval resumes work. Without a reply, the deadline covers both queueing and waiting.'],
     ['E3 and E4','The inbox filters a repeated event. A late approval leaves a cancelled or timed-out job unchanged.'],
     ['E5 and E6','Cancel can win after the deadline if the timer has yet to commit. Restart preserves the approval ID and deadline.']],
    'After cancel, new claims stop. A remote call may finish. The receiver can retract a publication and reject a late POST.',
    events+['tests/test_races.py and tests/test_relay.py. src/agentrt/publisher.py, retract and publish.'],'rows')
lat=[['Measured interval','p50 (ms)','p95 (ms) and N','Range (ms)']]
for title,rows,field in [('E1   Event to transition',e['e1'],'event_to_transition_ms'),
        ('E1   Return after commit',e['e1'],'event_to_commit_return_ms'),
        ('E1   Next step starts',e['e1'],'event_to_next_step_start_ms'),
        ('E7   Running attempt stops',[r for r in e['e7'] if r['cancel_in']=='RUNNING'],'stop_latency_ms')]:
    lat.append([title,*summary(rows,field)])
add('An approval changes state before work resumes',
    f'{dup} duplicate and {len(e["e4"])} late deliveries. No illegal transitions or terminal changes in {len(terminal):,} records',
    lat,'The stop-time tail is indicative. WAITING_EVENT reserves admission capacity and releases the execution slot.',
    events+['tests/test_timers_and_slots.py, tests/test_admission.py. E7 measures local closure after jobs.finished_at.'],
    widths=[546,230,349,283])
add('What changes between FIFO and DRR?',
    'Three tenants submit short and long jobs. Five seeds (11–15) generate 2,994 arrivals per policy',
    [['Policy','Which ready step runs next?','Limits per tenant'],
     ['FIFO','The oldest eligible ready step goes first.','6 slots, shared admission'],
     ['DRR','Tenants earn credit and pay estimated step costs. Waiting raises priority within a tenant.','6 slots, shared admission'],
     ['DRR ISO','DRR with two additional quotas. This comparison measures isolation as well as scheduling.','3 slots, 100 admissions']],
    'All policies allow 6 slots and 150 unfinished jobs. Full capacity returns HTTP 429. Scale 0.1 means 1 virtual second takes 0.1 real seconds.',
    pol+['src/agentrt/scheduler.py, DRR. src/agentrt/api.py, HTTP 429. src/agentrt/store.py, create_job.'],
    'phases',[236,711,461])
def tail(r,all_jobs=False):
    return f"{f(r['admitted_p95_v' if all_jobs else 'p95_v'])} ({r['N_admitted' if all_jobs else 'N_wait']})"
add('DRR cuts tail waits for both light tenants',
    'Waiting time in virtual seconds, p95 (N). Success counts completed jobs. All includes admitted jobs that expired',
    [['Tenant / class','FIFO success','FIFO all','DRR success','DRR all','ISO success','ISO all']]+
    [[' / '.join(k)]+[tail(r,flag) for r in trip for flag in (False,True)] for k,trip in zip(groups,cohorts)],
    'Heavy long jobs wait longer. Each job contributes one total wait across its steps. Rejected arrivals have no wait measurement.',
    load,widths=[244,211,177,206,177,201,192])
mins=[]
for os,folder in [('Windows archive','windows'),('Linux archive','linux'),('macOS study','current')]:
    rows=data.load_csv('groups.csv',str(TAB/folder))
    mins.append([os]+[min(r['N_wait'] for r in rows if r['policy']==spec['policy']) for spec in p])
add('Stricter isolation costs throughput',
    'Smallest successful group across six tenant and class pairs per policy. The three datasets stay separate',
    [['Minimum N','FIFO','DRR','ISO']]+mins,
    'Five runs per policy. ISO admitted every light arrival. A running step keeps its slot until it yields, so short jobs can still wait.',
    pol+['results/tables/{windows,linux,current}/groups.csv, minimum N_wait over tenant and class, each policy separately. src/agentrt/scheduler.py.'],
    'throughput',values=[round(r['jobs_per_v_s'],3) for r in p])
add('Which results can we reproduce?',
    'The open PR and the default branch have different code. These checks belong to commit 57499ee',
    [['Recovery checks','Tests cover stale worker writes, duplicate publication and admission during approval. The PR remains open.'],
     ['Pinned CI',f'Python 3.13.7 ran {prior_ci()} tests on Linux. Windows ran the PowerShell demo. The main simulator study used Python 3.12.16 on macOS.'],
     ['Reproduce','python -m pytest -q\npython -m experiments.make_report\nbash demo.sh --auto']],
    'Simulator recovery, N=70 jobs. Real models, 3 jobs each, with 9 local calls and 6 server calls.',
    ['results/ci-57499ee/linux-checks.txt and windows-demo.txt. .github/workflows/ci.yml, .python-version. tests/test_ownership.py, test_admission.py.','results/verified/recovery_meta.json and recovery_runs.csv. README.md, setup.']+llm,'rows')
add('What the evidence supports',
    'One SQLite host, simulated load and two small model samples limit what these results can establish',
    [['Assessment area','Points','Evidence'],
     ['Recovery and idempotency',30,'Process kills, checkpoint reuse and receiver records after ACK loss'],
     ['Event-driven lifecycle',25,'Correlated approvals, deadlines, cancellation and terminal-state checks'],
     ['Backpressure and scheduling',25,'Matched FIFO and DRR arrivals, admission limits and isolation costs'],
     ['Reproducibility and analysis',20,'Raw observations, test logs and separate model runs with sample sizes']],
    'Now the demo. I will stop a worker, replay an approval and fill the queue.',
    ['Course acceptance criteria as supplied, REPORT.md, section 6. demo/run.py, demo_script.md.']+recovery+events+pol,
    widths=[488,130,790])
add('Where each record lives',
    'SQLite holds the workflow state. A separate database holds the test publisher’s records',
    [['Tables','What the runtime can recover'],
     ['jobs, transitions','State, version, next step, lease, deadline and transition history'],
     ['step_results, step_runs','Checkpoint by job and step, plus an attempt history with ownership'],
     ['events, event_receipts, timers','An event ID, the processing outcome and a durable deadline'],
     ['outbox, compensations','Pending notifications, retry state and publication withdrawals'],
     ['scheduler, scheduler_meta','Tenant credit, weight and the next scheduling position'],
     ['reports, publications','The report lives in the runtime. The receiver stores the keyed publication.']],
    'A write transaction commits state and its outbox row together. A receiver call crosses the transaction boundary.',
    ['src/agentrt/db.py, schema and tx. src/agentrt/store.py, _cas and complete_step. src/agentrt/publisher.py, receiver schema.'],
    widths=[506,902])
add('How retries stop',
    'Default configuration, before any experimental overrides',
    [['Control','Value','Boundary'],
     ['Lease and heartbeat','3 s and 0.25 s','Renewal requires a live attempt. Expiry permits recovery.'],
     ['Step budget','30 s, 4 attempts','Transient failures retry. A permanent failure ends the job.'],
     ['Backoff with jitter','0.5 s base, 8 s cap','The scheduler waits before another eligible attempt.'],
     ['Outbox','8 claims per cycle','A dead letter needs manual replay with the same ID.'],
     ['Job budget','30 steps, 600 s','The deadline includes time in the queue and approval wait.']],
    'Default capacity is 4 global slots, 2 per tenant and 1,000 unfinished jobs. Load tests and the demo supply separate configurations.',
    ['src/agentrt/config.py, JobLimits and Config. src/agentrt/store.py, backoff, fail_step and outbox methods. tests/test_relay.py.'],
    widths=[345,315,748])
add('How long recovery takes',
    'Job duration in real seconds, 10 jobs per row. The total includes worker downtime',
    [['Case','p50 (s)','Range (s)','Sends / records']]+
    [[cases[i],f(r['total_p50'],3),f(r['total_min'],3)+'–'+f(r['total_max'],3),f"{r['phys']} / {r['logical']}"] for i,r in enumerate(c)],
    'S4 exhausted four attempts per job. The interrupted groups each recorded zero confirmed extra tokens, with remote usage still unknown.',
    recovery,'recovery',durations=[float(f(r['total_p50'],3)) for r in c])
variants=[]
for var in dict.fromkeys(r['variant'] for r in e['e6']):
    vals=[r['worker_ready_to_terminal_ms'] for r in e['e6'] if r['variant']==var]
    variants.append((var, f"{median(vals):.2f} [{min(vals):.2f}, {max(vals):.2f}]"))
add('What happened in the event trials?',
    'E5 schedules cancel within 50 ms on either side of the deadline. The operating system affects the outcome mix',
    [['Series','Jobs','Observed outcome'],
     ['E1   Approval',len(e['e1']),'All jobs resumed and succeeded.'],
     ['E2   No response',len(e['e2']),'All jobs timed out while waiting.'],
     ['E3   Replays',len(e['e3']),f'{published} applied, {dup} duplicates and {published} publications.'],
     ['E4   Late events',len(e['e4']),'No terminal job changed its version.'],
     ['E5   Race',len(e['e5']),f"{race['SUCCEEDED']} successes, {race['CANCELLED']} cancellations, {race['TIMED_OUT']} timeouts and {retract} retractions."],
     ['E6   Restart',len(e['e6']),'All jobs retained their deadline and approval ID.'],
     ['E7   Cancel',len(e['e7']),f"{sum(r['cancel_in']=='QUEUED' for r in e['e7'])} queued, {sum(r['cancel_in']=='RUNNING' for r in e['e7'])} running and {sum(r['cancel_in']=='WAITING_EVENT' for r in e['e7'])} waiting at cancellation."]],
    'E6 ready to terminal in ms, median [range], N=5 each. '+'. '.join(k+' '+v for k,(_,v) in zip(['Approval during outage','Expiry','Approval after restart'],variants))+'.',
    events+['results/verified/events_e6_restart_wait.csv, worker_ready_to_terminal_ms by variant. Ready to terminal median [min, max], ms, N=5 each. '+str(variants)])
slides[-1]['widths']=[394,130,884]
for idx,policy in enumerate(p):
    rows=[trip[idx] for trip in cohorts]
    def vals(r,prefix=''):
        return f"{f(r[prefix+'p50_v'])} / {tail(r,bool(prefix))}"
    add(pnames[idx]+' waiting times by tenant and class',
        'Each cell shows p50 / p95 (N) in virtual seconds. The maximum covers successful jobs',
        [['Tenant / class','Success','All admitted','Max (s)','Rejected','Expired']]+
        [[' / '.join(k),vals(r),vals(r,'admitted_'),f(r['max_v']),r['rejected'],r['expired']] for k,r in zip(groups,rows)],
        f"Across five traces, {policy['succeeded']:,} jobs succeeded out of {policy['admitted']:,} admissions. The oldest job left the queue at age {f(policy['oldest_job_exit_v'])} virtual seconds.",
        load+pol,widths=[245,310,340,155,185,173])
add('How the queue drains after the burst',
    'Seed 11, 607 arrivals per policy. Each point averages observations in a five-second window of virtual time',
    [],'The burst ends at 240 virtual seconds. ISO leaves slots idle when only one tenant has eligible work.',
    ['results/verified/load_timeseries.csv, queued_total and active_total where seed=11. Mean by policy in [t, t+5) at t=0,5,…,475.','results/verified/load_arrivals_seed11.csv. experiments/exp_load.py, PHASES and POLICIES.'],'load',
    queue=ts('queued_total'),active=ts('active_total'),
    counts=[[sum(r['policy']==spec['policy'] and r['seed']==11 and i<=r['t_v']<i+5 for r in series)
             for i in range(0,480,5)] for spec in p])
add('Who receives execution time?',
    'Shares use successful step duration inside the burst, including steps of jobs that expired later',
    [['Policy','Heavy','Light 1','Light 2','Rejected','Expired','Max wait (s)']]+
    [[pnames[j]]+[f(x['share_'+key+'_pct'])+'%' for key in ('heavy','light1','light2')]+
    [x['rejected'],x['expired'],f(x['max_wait_success_v'])] for j,x in enumerate(p)],
    'Maximum wait covers successful jobs in virtual seconds. DRR completed 27 more jobs than FIFO, while 99 more expired.',
    pol,widths=[184,190,186,186,204,196,262])
models=[]
for row,folder in zip(real(),['real_llm','real_llm_server']):
    v=js(BASE/'results'/folder/'summary.json')
    secs=[j['e2e_s'] for j in v['jobs']]
    models.append([row[0],len(secs),row[3],row[4],row[2],f(median(secs),3),f(min(secs),3)+'–'+f(max(secs),3)])
add('What the real models actually did',
    'Ordinary jobs only. Each archive contains three jobs and separate failure trials',
    [['Model','Jobs','Draft','Decide','Calls','p50 (s)','Job range (s)']]+models,
    'The local model requested approval in all three decisions. The server log contains draft calls only. Tests exercise the tool branch.',
    llm+['summary.json, jobs[].e2e_s. tests/test_decide.py. No pricing or load inference from these small samples.'],
    widths=[263,116,122,151,134,173,449])
add('Which denominator answers the question?',
    'One job can have several attempts and several waits',
    [['Wait','Add each ready interval for one job. An expiry in the queue includes the last unclaimed interval. Rejected arrivals have no observed wait.'],
    ['Tail uncertainty','Interpolate at (N−1)q. Resample five whole seeds together across policies. The 3,125 ordered draws describe sensitivity to those seeds.'],
    ['Throughput','Divide total successes by summed makespans, including drain time. Queue snapshots may miss peaks. Attempt intervals establish concurrency.']],
    'For the same 585 heavy short successes, p95 rose from 29.35 s (N=585) under FIFO to 53.62 s (N=585) under DRR.',
    load+['results/tables/current/matched.csv, DRR heavy short. REPORT.md, section 3.4. tests/test_analysis.py.'], 'rows')
add('Which changes have regression tests?',
    'Implementation history on the feature branch. These commits have not merged into main',
    [['Commit','Behavior under test','Test file'],
     ['1df096d','Same-name workers cannot take a live claim.','test_ownership.py'],
     ['1df096d','A waiting job keeps its admission place.','test_admission.py'],
     ['1df096d','Withdrawal survives a late publication request.','test_relay.py'],
     ['b0ce695','The checker rejects inconsistent evidence.','test_submission.py'],
     ['df8adc4','The worker rechecks ownership before sending.','test_defense_regressions.py'],
     ['5e405d5','An over-budget reply stops further work.','test_defense_regressions.py'],
     ['b45db3f','Status reads share a snapshot.','test_defense_regressions.py']],
    'The 95-test GitHub run covers 57499ee. Later local commits require their own CI result.',
    ['Git history, feature/agentrt-exam-ready. tests/test_ownership.py, test_admission.py, test_relay.py, test_submission.py and test_defense_regressions.py.',
     'results/ci-57499ee/linux-checks.txt. FIXES_AND_LIMITATIONS.md.'],widths=[184,762,462])
add('Six questions about the design',
    'The transaction boundary determines which guarantees the harness can offer',
    [['Question','Answer'],
     ['1   Where is state?','SQLite holds the job, step checkpoints, attempt history and deadline.'],
     ['2   Crash before delivery?','The outbox commits with state. A relay retries the stable message ID.'],
     ['3   What can repeat?','LLM and tool calls can repeat. The receiver deduplicates publication.'],
     ['4   Which terminal action wins?','The first valid terminal commit wins. Approval and completion check expiry.'],
     ['5   What keeps scheduling fair?','DRR and aging reduce displacement. Hard quotas reject excess arrivals.'],
     ['6   Who provides each guarantee?','SQLite serializes writes. AgentRT implements leases, retries, deduplication and scheduling.']],
    'An external request can outlive a worker lease. Correctness still depends on the receiver’s contract.',
    ['REPORT.md, sections 5 and 5.1, Q1–Q6. docs/answers.md. tests/test_recovery.py, test_events.py, test_scheduling.py and test_relay.py.'],
    widths=[509,899])
assert len(slides)==len(notes)==25
dest=BASE/'.build'
dest.mkdir(exist_ok=True)
(dest/'slides.json').write_text(json.dumps(slides,ensure_ascii=False,indent=2),encoding='utf-8')
