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
CASES = ['Baseline','S1 • Between steps','S2a • LLM, new name','S2b • LLM, same name',
         'S3a • After publish','S3b • Lost ACK','S4 • Retry limit']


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
                    f'{len(dec)} × approval' if dec else 'No record'])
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
    dur=grid('Scenario/N/Outcome/p50, s/min–max, s/Δ p50, s/Ready, s/Spawn, s',
         ([label,r['n'],next(iter(r['final'])),f(r['total_p50'],3),f"{f(r['total_min'],3)}–{f(r['total_max'],3)}",
           f(r['overhead_p50'],3),f(r['resume_ready_p50'],3),f(r['resume_spawn_p50'],3)] for label,r in zip(CASES,cases)))
    ops=grid('Scenario/LLM/Tool/LLM retries/Tool retries/?/POST/Records/Duplicates',
         ([label]+[r[k] for k in ('llm_calls','tool_calls','rep_llm','rep_tool','unknown','phys','logical','dups')]
          for label,r in zip(CASES,cases)))
    s=cases[2]
    pauses=cases[-1]['pauses']
    delays=' / '.join(f(data.q(list(x),50),3) for x in zip(*pauses))
    return f"""## 1. Recovery after a crash

Each scenario uses seeds {min(rec['meta']['seeds'])}–{max(rec['meta']['seeds'])}. Job duration includes downtime. Δ is the difference from the baseline median. Ready and Spawn give the median time to the first resumed step, measured from worker readiness and process launch, respectively. A dash means the worker did not restart.

{dur}

![Time to a terminal state in all seven scenarios](charts/recovery.png)

In S1 the worker stops after saving the `extract` result. The ready-to-resume time rounds to 0.000 s at millisecond precision. Across all scenarios, workers repeated {sum(r['reexec'] for r in cases)} steps that already had a checkpoint. In S2a and S2b the lease lasts {rec['meta']['config']['lease_timeout_s']} s. Reusing the worker name gives the new process no right to take over an active step.

> See `results/verified/recovery_runs.csv`, `recovery_meta.json` and `experiments/exp_recovery.py`. These small samples describe this machine and give limited information about rare delays.""" + PAGE + f"""## 1.1. What repeats after a lost ACK?

Each row totals all runs of one scenario. The question mark counts calls with unknown outcomes. POST counts requests that reached the test publisher, including local calls. Records and duplicates count logical publications.

{ops}

### Two ways to lose an acknowledgement

In S3a the worker crashes after the receiver replies but before the worker saves its checkpoint. In S3b the test injects an error after the receiver accepts the data. On retry the receiver compares the publication key and the body hash. It returns the existing ID if the body matches and rejects conflicting content. This guarantee depends on the receiver retaining its keys. Other services may offer different guarantees.

### Unknown outcomes and estimated costs

S2a recorded {s['unknown']} calls without a known outcome and {s['rep_llm']} repeats. S2b recorded {cases[3]['unknown']} and {cases[3]['rep_llm']}, respectively. Each series recorded {s['extra_ok']} confirmed extra tokens. A remote server may continue processing after the connection drops.

The cost estimate for S2a is {s['extra_upper']} tokens and USD {f(s['cost_extra_upper'],7)}. For S2b it is {cases[3]['extra_upper']} tokens and USD {f(cases[3]['cost_extra_upper'],7)}. The calculation uses an estimated prompt length and 200 output tokens per interrupted call. The legacy `upper` suffix implies no strict bound. Prices are illustrative and no bill was available.

### When retries stop

S4 recorded {cases[-1]['transient_attempts']} transient failures across {len(pauses)} jobs. Median pauses between attempts were {delays} seconds. Once attempts run out, the job enters FAILED with a reason. A permanent failure ends the step immediately. The experiment cannot establish whether an external provider respects the local token budget.

> See `recovery_calls.jsonl`, `recovery_step_runs.jsonl` and `recovery_runs.csv` in `results/verified/`. See also `experiments/exp_recovery.py`, `src/agentrt/publisher.py`, `tests/test_retry.py` and `tests/test_recovery.py`."""


def stop_population(rows):
    counts = Counter(r['cancel_in'] for r in rows)
    return 'Observed queued, running and waiting groups contain ' + ', '.join(
        str(counts[state]) for state in ('QUEUED', 'RUNNING', 'WAITING_EVENT')) + ' jobs respectively.'


def events_page(e):
    from agentrt.states import is_allowed, TERMINAL
    transitions=[json.loads(line) for line in (RAW/'events_transitions.jsonl').read_text(encoding='utf-8').splitlines()]
    invalid=sum(not is_allowed(t['src'],t['dst']) for t in transitions if t['src'])
    terminal=sum(t['src'] in TERMINAL for t in transitions)
    assert not invalid and not terminal
    e3,e4,e5,e6=e['e3'],e['e4'],e['e5'],e['e6']
    counts=Counter(col(e5,'final'))
    rows=[[label,*summary(e['e1'],key)] for label,key in [
        ('E1 • Transition','event_to_transition_ms'),('E1 • Return after commit','event_to_commit_return_ms'),
        ('E1 • Next step starts','event_to_next_step_start_ms')]]
    for state in ('QUEUED','RUNNING','WAITING_EVENT'):
        rows.append(['E7 • Cancel from '+state,*summary([r for r in e['e7'] if r['cancel_in']==state],'stop_latency_ms')])
    return f"""## 2. Events, races and cancellation

{grid('Scenario/Observations/Outcome',[
['E1 • On time',len(e['e1']),str(col(e['e1'],'final').count('SUCCEEDED'))+' jobs succeeded'],
['E2 • No response',len(e['e2']),str(e['summary']['e2']['final']['TIMED_OUT'])+' jobs timed out'],
['E3 • Duplicates',sum(col(e3,'copies')),f"{sum(col(e3,'applied'))} applied, {sum(col(e3,'duplicates'))} duplicates, {sum(col(e3,'logical_publications'))} publications"],
['E4 • Late event',len(e4),f"{col(e4,'event_outcome').count('ignored_terminal')} ignored, {sum(col(e4,'version_changed'))} version changes"],
['E5 • Race',len(e5),f"{counts['SUCCEEDED']} succeeded, {counts['CANCELLED']} cancelled, {counts['TIMED_OUT']} timed out"],
['E6 • Restart',len(e6),f"{sum(r['deadline_before']==r['deadline_after'] and r['approval_id_before']==r['approval_id_persisted']==r['approval_id_after'] for r in e6)} retained the deadline and approval_id"],
['E7 • Stop',len(e['e7']),'Grouped by actual state at cancellation']])}

### Latency in milliseconds

{grid('Measurement/p50/p95 (N)/min–max',rows)}

E1 starts when the event enters Store. It times the transition inside the transaction, return after commit and the start of the next step separately. Store writes the receipt's `committed_at` inside the transaction. E7 measures time from `jobs.finished_at` to the end of the last attempt. With no active step the delay is zero by definition. {stop_population(e['e7'])} The E7 tail estimate is tentative.

E5 uses seed {e['summary']['seed']} and schedules cancellation at T + U(−50, +50) ms. Actual dispatch times can vary. The receiver retracted {sum(col(e5,'publication_retracted'))} publications. There were {sum(col(e5,'orphan_publication'))} publications left without a successful job. Reruns check invariants because OS scheduling affects the outcome mix.

E6 covers events during downtime, deadline expiry and continued waiting. We checked {len(transitions)} transitions across E1–E7, including job creation. The log shows {invalid} invalid transitions and {terminal} changes from terminal states. E6 has only {min(Counter(col(e6,'variant')).values())} runs per variant, which limits reliability estimates.

> See `results/verified/events_e*.csv`, `events_summary.json`, `events_transitions.jsonl`, `experiments/ci_check.py`, `tests/test_events.py`, `tests/test_races.py` and `tests/test_timers_and_slots.py`."""


def group(r):
    return f"{LABEL[r['policy']]} • {r['tenant']} {r['job_class']}"


def by_policy(policies):
    return grid('Policy/Offered/Admitted/Success/Rejected/Expired/Jobs per s/Max wait, s/Age, s',
        ([LABEL[r['policy']],r['offered'],r['admitted'],r['succeeded'],r['rejected'],r['expired'],
          f(r['jobs_per_v_s'],3),f(r['max_wait_success_v']),f(r['oldest_job_exit_v'])] for r in policies))


def load_pages(groups,policies,seeds,runs,matched):
    check=js(TAB/'current/checks.json')
    meta=js(RAW/'load_meta.json')
    main=grid('Policy and group/p50/p95 (N)/Max/95% interval/Admitted p95 (N)',
        ([group(r),f(r['p50_v']),f"{f(r['p95_v'])} ({r['N_wait']})",f(r['max_v']),
          f"{f(r['boot_lo_v'])}–{f(r['boot_hi_v'])}",f"{f(r['admitted_p95_v'])} ({r['N_admitted']})"] for r in groups))
    byseed=grid('Policy and group/'+'/'.join(str(s) for s in meta['seeds']),
        ([group(r)]+[f"{f(a['p95_v'])} ({a['N_wait']})" for a in sorted(seeds,key=lambda w:w['seed']) if group(r)==group(a)]
         for r in groups))
    res=grid('Policy and group/Success/Rejected/Expired/Age, s/Jobs per s/Q/A/P2, %/All, %',
        ([group(r),r['succeeded'],r['rejected'],r['expired'],f(r['oldest_job_exit_v']),f(r['jobs_per_v_s'],3),
          r['max_queue_sampled'],r['peak_active'],f(r['work_burst_ok_pct']),f(r['work_full_ok_pct'])] for r in groups))
    shares=grid('Policy/heavy, %/light1, %/light2, %/P2 slots, %/Expired, %/P2 jobs per s',
        ([LABEL[r['policy']]]+[f(r[k]) for k in ('share_heavy_pct','share_light1_pct','share_light2_pct','util_pct',
        'slot_expired_pct')]+[f(r['burst_jobs_per_v_s'],3)] for r in policies))
    a,b,c=policies
    return [f"""## 3. Queueing time for successful jobs

Each policy received {a['offered']} arrivals across five paired traces with seeds {', '.join(map(str,meta['seeds']))}. Each SUCCEEDED job contributes one `wait_total_v`, the sum of its waits for ready steps. One virtual second equals {meta['time_scale']} real seconds. The final column retains the earlier definition, which includes expired jobs. Rejected arrivals receive no synthetic zero.

{main}

We interpolate linearly at zero-based position (N−1)q in the sorted sample. N matches the number of unique successful jobs. The p95 interval spans the 2.5th to 97.5th percentiles of all 3,125 resamples of whole seeds with replacement. Jobs within each trace are dependent. With only five blocks, the interval is exploratory.

> See `results/tables/current/groups.csv`, `ecdf.csv` and `results/verified/load_jobs.csv`. The calculation is in `experiments/part3_audit.py`. `scripts/check_report.py` checks current results independently. `tests/test_analysis.py` checks the historical sample.""",
    f"""## 3.1. How much does the seed matter?

Each cell shows p95 (N) for successful jobs in virtual seconds. Compare policies within a column. The seed fixes arrival rates, job classes, priorities, arrival times and the simulator key. Policies run in a fixed order. OS scheduling and disk contention still affect the measurements.

{byseed}

A group contains {check['min_seed_N']} to {check['max_seed_N']} successful jobs per run. At N near 20, about one observation falls in the top 5%. Long jobs from light tenants therefore have especially unstable tail estimates. Even pooling all five traces cannot guarantee an accurate estimate of a rare event.

> `results/tables/current/by_seed.csv` also reports p50, maxima and losses. `runs.csv` checks arrivals and limits. `charts/part3.html` shows empirical distributions and time series for each combination.""",
    f"""## 3.2. Work, rejections and expirations

Age is the maximum time from job creation to its last queue exit, including completed steps. For a job that expires in the queue, we use its actual finish time. Q is the highest sampled queue length. A is the maximum number of overlapping attempts. These peaks may occur at different times.

{res}

Throughput equals successful jobs divided by the combined duration of five runs in virtual seconds. The final columns give each group's share of step time with `outcome=ok` during the burst (P2) and the entire experiment (All). This includes steps of jobs that later expired. The burst calculation clips intervals at both boundaries.

> See `results/tables/current/groups.csv`, `timeseries.csv`, `results/verified/load_step_runs.csv`, `load_rejections.csv` and `load_timeseries.csv`. The step age resets at `ready_at`, while job age continues to increase.""",
    f"""## 3.3. Overload and recovery

Arrivals follow a Poisson process. The heavy tenant sends 0.5 jobs per virtual second in [0,150), 3 in [150,240) and 0.3 in [240,480). Each light tenant sends 0.2 throughout. Each arrival has a 30% chance of being long and a 10% chance of having high priority. Short and long jobs require a nominal 1 and 9.5 s of work, with deadlines of 60 and 200 s. Each policy allows 6 slots and 150 admitted jobs at a time. ISO (DRR with isolation) also limits each tenant to 3 slots and 100 jobs.

{by_policy(policies)}

![Queue length and active slots for seed 11](charts/queue_and_active.png)

{shares}

The tenant columns show shares of successful step time in the burst. P2 slot utilization counts all attempts. The Expired column gives the share of occupied slot time spent on expired jobs over the full run. DRR rejected {b['rejected_light1']} arrivals from light1 and {b['rejected_light2']} from light2. ISO rejected {c['rejected_light1']} and {c['rejected_light2']}, respectively. The tenant cap can leave slots idle when only one tenant has queued jobs.

> See `experiments/exp_load.py` and `results/tables/current/policies.csv`. Samples can miss instantaneous peaks. `runs.csv` checks all attempt intervals."""]


def expiry_window(rows, start, end):
    losses = [r for r in rows if (r['policy'], r['tenant'], r['job_class'], r['state']) ==
              ('drr', 'heavy', 'short', 'TIMED_OUT')]
    during = sum(start <= float(r['created_v']) + float(r['e2e_v']) < end for r in losses)
    later = sum(r['phase'] == 'P2_burst' and float(r['created_v']) + float(r['e2e_v']) >= end
                for r in losses)
    return during, later


def interpretations(groups,policies,matched):
    start, end = js(RAW/'load_meta.json')['phases'][1][1:3]
    during, later = expiry_window(data.load_csv('load_jobs.csv', str(RAW)), start, end)
    d=next(x for x in matched if x['policy_vs_fifo']=='drr' and x['job_class']=='short' and x['tenant']=='heavy')
    pri=[r for r in data.load_csv('by_priority.csv',str(TAB/'current')) if
         (r['policy'],r['tenant'],r['job_class'],r['phase'])==('drr','heavy','short','P2_burst')]
    a,b,c=policies
    return f"""## 3.4. Who benefits from DRR?

![Wait times at p95 with sample size by tenant and class](charts/waits.png)

Both light tenants saw shorter tails for both classes under DRR. Median waits for short jobs rose for both. For long jobs the median rose for light1 and fell for light2. For heavy long jobs both the median and the tail rose. The maximum wait across all successful jobs rose from {f(a['max_wait_success_v'])} to {f(b['max_wait_success_v'])} s. DRR completed {b['succeeded']-a['succeeded']} more jobs and let {b['expired']-a['expired']} more expire. Five traces cannot establish a lasting throughput gain.

### How selection affects the result

For heavy short jobs, pooled p95 fell from {f(d['fifo_p95_v'])} (N={d['fifo_N']}) to {f(d['policy_p95_v'])} (N={d['policy_N']}) s. The interval for the difference [{f(d['diff_p95_boot_lo_v'])}, {f(d['diff_p95_boot_hi_v'])}] includes zero. For arrivals that succeeded under both policies, p95 rose from {f(d['matched_fifo_p95_v'])} (N={d['matched_N_fifo']}) to {f(d['matched_other_p95_v'])} (N={d['matched_N_other']}) s. Both estimates depend on which jobs succeeded. Potential waits for rejected jobs are unknown.

Of the heavy short jobs DRR admitted from burst arrivals, {pri[0]['expired']} of {pri[0]['admitted']} at priority 0 and {pri[1]['expired']} of {pri[1]['admitted']} at priority 1 eventually expired. The burst itself saw {during} heavy short expirations under DRR. Another {later} burst arrivals expired later. ISO changes two quotas together, so we cannot separate their effects.

> See `results/tables/current/matched.csv` and `by_priority.csv`. Matching uses seed, arrival time, tenant, class, priority and phase, with a uniqueness check."""


def prior_ci():
    """Only count passes on the exact GitHub revision recorded in this snapshot."""
    folder = HERE / 'ci-276114c'
    run = js(folder/'actions.json')
    assert run['head_sha']=='276114cda61ec57f5b95a5a264949732a3441857'
    assert run['conclusion']=='success'
    assert {job['runner'] for job in run['jobs'] if job['conclusion']=='success'} == {'linux', 'windows-demo'}
    lines = (folder/'linux-checks.txt').read_text(encoding='utf-8')
    count = int(re.search(r'=+ (\d+) passed,',lines).group(1))
    assert count == len(re.findall(r'^tests/.* PASSED ', lines, re.M))
    for system in ('linux', 'windows'):
        log = (folder/f'{system}-demo.txt').read_text(encoding='utf-8')
        assert 'PASS | stage=all' in log and 'Python 3.13.7' in log
    return count


def intro(rec,e,n,groups,policies,seeds,runs,matched):
    env=rec['meta']['env']
    now=js(TAB/'current/checks.json')
    return f"""# AgentRT

## How an agent resumes after a crash

The agent collects documents, drafts a report, chooses the next action, waits for approval when required and registers the publication. A model or a set of rules proposes the action. The runtime limits steps, attempts, tool calls and revisions. It checks token estimates before sending. A provider can report higher usage.

**Findings.** After a worker crash, a replacement worker resumed from the saved step. When an acknowledgement (ACK) was lost, the receiver returned the existing publication on retry. Deficit round robin (DRR) changed how tenants shared execution time. Both light tenants saw shorter tail waits, while the largest wait increased for the heavy tenant.

### Experiment coverage

{grid('Experiment/Sample/Scope',[
['Recovery',f"{len(rec['rows'])} runs",'Baseline and four failure types with a local receiver'],
['Lifecycle',f"{len(e['e5'])} races",'E1–E7, transition log and actual state at cancellation'],
['Scheduling',f"{len(runs)} runs",f"{now['sum_succeeded']} successful jobs across {len(groups)} groups"],
['Approval',f"{len(js(RAW/'loadappr_meta.json')['runs'])} runs",'Separate workload with approval delays'],
['Offline tests',f"{n} checks",'Offline subset only. Full pytest was unavailable here.']])}

### Environment and scope

The primary measurements at commit 276114c in `results/verified/` use simulators on {env['os']} with {env['cpu_count']} logical CPUs, {env['ram_gb']} GB RAM, Python {env['python']} and SQLite {env['sqlite']}. Other checks ran concurrently during some experiments. Timing depends on OS scheduling and resource contention. First-in, first-out (FIFO) and DRR used identical arrivals and resource limits.

Section 4 covers real models separately. The original Windows and Linux experiments predate the fixes. On Python 3.13.7, commit 276114c passed {prior_ci()} pytest tests, including concurrent HTTP requests. Bash and Windows PowerShell demos passed. See `results/ci-276114c/`. Later revisions require their own CI. See `results/postfix/` for separate regression trials.

> `python -m experiments.make_report` generates the numerical tables. Section 6 explains reproduction and validation. See `docs/audit/` and `ACCEPTANCE_AUDIT.md` for independent checks."""


def approval_and_models(policies):
    ap=read_tables('current_approval')[1][0]
    meta=js(RAW/'loadappr_meta.json')
    t=data.load_csv('loadappr_timeseries.csv',str(RAW))
    jobs=data.load_csv('loadappr_jobs.csv',str(RAW))
    nw=sum(r['approval_wait_start_v'] is not None for r in jobs)
    return f"""## 3.5. Waiting for approval under load

A separate DRR experiment reused the same seeds with an approval probability of {meta['approval_share']*100:.0f}% and a scheduled delay of {meta['approval_delay_v']:.0f} virtual seconds. In total, {nw} jobs entered WAITING_EVENT. At most {max(col(t,'waiting_total'))} were waiting at any sample. Peak sampled admissions, including waiting jobs, reached {max(col(t,'admitted_total'))} against a limit of {meta['config_example']['max_queue_size']}.

{by_policy([policies[1],ap]).replace('DRR |','DRR without approval |',1).replace('DRR |','DRR with approval |',1)}

A waiting job retains admission capacity because a reply can return it to the queue immediately. The worker closes the active attempt and releases the slot. The single-slot test shows this directly. A second job from the same tenant can finish before the first receives approval. Under load, handling replies adds work, and waiting leaves less time before the deadline.

> See `tests/test_timers_and_slots.py`, `tests/test_admission.py` and `results/verified/loadappr_*.csv`. `results/tables/current_approval/` covers all six groups by seed.

## 4. Archived runs with real models

{grid('Model/Jobs/Calls/draft/decide/Model choice',real())}

Both samples predate the runtime changes. The first model always chose `request_approval`. The second log confirms only `draft` calls. A `decide` step alone does not establish that the model ran. Tests and rules cover the `call_tool` branch. No model was available to expand the sample.

The `recovery_runs_real.csv` files cover separate crash scenarios and are excluded from these totals. Missing responses prevent an accurate count of billed tokens. Simulated latency guarantees do not extend to HTTP.

> We checked `summary.json` against `calls.jsonl` separately in `results/real_llm/` and `results/real_llm_server/`. See also `tests/test_decide.py`."""


QUESTIONS = """## 5. Six assignment questions

### Q1. Where is job state stored?

A file-backed SQLite database in WAL mode stores each job's version, next step, deadline, limits and lease in `jobs`. The `step_results` table keys results by `job_id` and `step_key`. The `step_runs` table keeps the attempt history. A single `BEGIN IMMEDIATE` transaction commits a transition, its checkpoint and related records. The next worker reads the saved continuation. When a lease expires, the reaper closes the abandoned attempt and applies the retry policy.

> See `claim_next`, `complete_step` and `reap_expired` in `src/agentrt/store.py`, the schema in `src/agentrt/db.py` and `tests/test_recovery.py`.

### Q2. What happens if a failure occurs between a state update and publication of the next event?

The database stores the next step directly. For notifications and compensation, the runtime writes an outbox entry with the transition. A crash before commit rolls back both. After commit the relay can read the message even after restart. The relay reserves an attempt before sending and may resend after a lost ACK. The receiver stores `message_id`. A stale `delivery_id` cannot acknowledge a new attempt. By default, eight failed attempts send a message to the dead-letter queue (DLQ) for inspection and explicit retry.

Incoming `event_id` values are unique across the database. The runtime atomically records the inbox entry, any transition and the receipt. A repeated ID produces a `duplicate` receipt. The caller also receives an explicit outcome for a wrong state or stale `approval_id`. A corrected event needs a new ID.

> See `_cas`, `submit_event` and `claim_outbox` in `src/agentrt/store.py`, `_outbox_loop` in `src/agentrt/worker.py`, `tests/test_relay.py` and `tests/test_events.py`.

### Q3. Which operations may be repeated, and how do you limit the consequences of retries?

Repeating `create` with the same tenant and key returns the existing job. Work without a checkpoint may repeat, including LLM and tool calls. The runtime caps attempts and applies exponential backoff with jitter. Before accepting a write, it checks the lease and the identity of the current attempt. This check cannot stop an in-flight network request.

Publication is a separate step keyed by `job_id:publish`. The test receiver deduplicates requests. Two physical attempts produced one logical effect in the lost-ACK tests. This result applies only to receivers with that contract. The workflow as a whole offers no exactly-once guarantee.

> See `src/agentrt/agent.py`, `src/agentrt/publisher.py`, `tests/test_idempotency.py` and `tests/test_ownership.py`.""" + PAGE + """## 5.1. Races and limits of the guarantees

### Q4. How do you resolve races between cancellation, deadline expiry, and completion?

SQLite serializes writes. Each transition checks the job version and verifies that the job is still active. The first committed terminal transition wins. Valid approval, completion, failure and lease-loss handling check the deadline inside the transaction. Cancellation can win even after the deadline if the timer has yet to commit TIMED_OUT. The outcome depends on transaction order and time checks. Packet dispatch time alone cannot determine it.

After cancellation, workers cannot claim a new step and late results cannot advance the job. An HTTP call already in progress may finish. If publication started, the runtime records a compensating action. The receiver retains a retraction marker even if DELETE arrives before POST. Irreversible operations require a different contract.

> See `cancel`, `_apply_event`, `complete_step` and `fail_step` in `src/agentrt/store.py`, `tests/test_races.py`, `tests/test_relay.py` and experiment E5.

### Q5. What ensures fairness, and what happens during sustained overload?

FIFO picks the earliest ready eligible step. DRR persists each tenant's credit and the scheduling cursor. A tenant earns a weighted quantum and pays the estimated cost of a step based on its class. Within a tenant, effective priority increases with wait time divided by the aging interval. With sustained demand and bounded priorities, aging reduces the risk of starvation. Wait time has no guaranteed upper bound. Long steps run without preemption and short jobs compete again at every step boundary.

Global and per-tenant quotas cap open attempts. The admission limit includes jobs waiting for events. When capacity runs out, the API returns HTTP 429. Admission isolation also requires `max_queue_per_tenant`. Quotas can leave slots idle. Persistent overload can lead to rejections and missed deadlines.

> See `src/agentrt/scheduler.py`, `create_job` and `claim_next` in `src/agentrt/store.py`, `tests/test_admission.py`, `tests/test_scheduling.py` and `results/tables/current/`.

### Q6. Which guarantees come from your chosen infrastructure, and which do you implement in application code?

SQLite provides atomicity, unique constraints and enforcement of application-defined triggers. WAL with `synchronous=NORMAL` supports process restarts. A power loss can discard recent commits. SQLite allows one writer at a time. There is no external broker. HTTP carries requests and Docker runs processes and mounts volumes. The application defines legal transitions, timers, attempt ownership, outbox delivery, the DLQ and scheduling. The receiver must deduplicate remote effects.

> See `src/agentrt/db.py`, `states.py`, `publisher.py`, `docker-compose.yml` and `tests/test_states.py`. For the oral version see `docs/answers.md`."""



def repeat(n):
    stats=js(TAB/'current/checks.json')
    ap=js(TAB/'current_approval/checks.json')
    return f"""## 6. Reproduction and acceptance checks

From the repository root in a Python 3.13.7 virtual environment, run `python -m pip install -r requirements.txt -r requirements-report.txt`. Set `export PYTHONPATH=src` in Bash or `$env:PYTHONPATH = "src"` in Windows PowerShell. Run `python -m pytest -q`. The offline subset runs with `python scripts/test_offline.py`.

### Collect new measurements

Use a fresh `results/work/recheck` directory. These commands reproduce the local receiver experiment. To test HTTP separately, use `--publisher http` and a different output directory.

`python -m experiments.exp_recovery --publisher local --reps 10 --out results/work/recheck`

`python -m experiments.exp_events --race-reps 300 --seed 7 --out results/work/recheck`

`python -m experiments.exp_load --seeds 11,12,13,14,15 --policies fifo,drr,drr_iso --scale 0.1 --out results/work/recheck`

`python -m experiments.exp_load --seeds 11,12,13,14,15 --policies drr --scale 0.1 --approval-share 0.5 --approval-delay 20 --prefix loadappr_ --out results/work/recheck`

`python -m experiments.ci_check results/work/recheck --reps 10 --race-reps 300 --with-load --approval`

The main and approval load experiments took {stats['total_recorded_real_seconds']} and {ap['total_recorded_real_seconds']} real seconds, respectively. The single-seed run in `results/smoke` is excluded from the final tables.

### Rebuild from the published measurements

`python -m experiments.make_report` validates `results/verified/` and rebuilds the tables, figures, interactive page, report and one-page guide. Run `python scripts/check_report.py` for an independent check. To compare a new run without replacing the saved data, use `python -m experiments.part3_audit --source results/work/recheck --output results/work/comparison`.

{grid('Criterion/Weight/Evidence and limitations',[
['Recovery',30,'S1–S4 and tests/test_ownership.py. HTTP ran on 276114c.'],
['Lifecycle',25,'E1–E7 and tests/test_relay.py. Remote cancellation remains unverified.'],
['Scheduling',25,'Paired traces and slot measurements on five seeds at accelerated speed.'],
['Analysis',20,f'Raw data, scripts and {n} offline checks. Check CI for the exact revision.']])}

> The instructor assigns the weights. This report assigns no final grade. See `ACCEPTANCE_AUDIT.md` and `FIXES_AND_LIMITATIONS.md` for full coverage and limitations."""


def aide(rec,e,n,groups,policies,seeds,runs,matched):
    cases=rec['cases']
    run=[r for r in e['e7'] if r['cancel_in']=='RUNNING']
    ins=summary(e['e1'],'event_to_transition_ms')
    stop=summary(run,'stop_latency_ms')
    def key(r):
        return r['tenant'],r['job_class']
    def waits(r):
        return f"{f(r['p50_v'])} / {f(r['p95_v'])} ({r['N_wait']})"
    table=grid('Group/FIFO/DRR/DRR ISO',([r['tenant']+' '+r['job_class']]+
        [waits(t) for t in groups if key(t)==key(r)] for r in groups if r['policy']=='fifo'))
    a,b,c=policies
    return f"""# AgentRT  /  One-page exam guide

## From documents to publication

API or CLI → Store → SQLite WAL. The worker claims a step. The agent calls tools or an LLM, saves results and selects an action. WAITING_EVENT retains admission capacity and frees the slot. Approval leads to save and publish. The receiver has its own database. See `docs/architecture.md`, `src/agentrt/store.py` and `publisher.py`.

**Lost ACK?** Create uses a tenant and key. The receiver compares `job_id:publish` and content. S3a and S3b each had {cases[4]['phys']} attempts, {cases[4]['logical']} records and {cases[4]['dups']} duplicates. LLM calls can repeat. S2a had {cases[2]['unknown']} unknown outcomes. Median time to resume after readiness was {f(cases[2]['resume_ready_p50'],3)} s. S4 exhausted four attempts. Seeds 1000–1009.

**Same worker name?** Check incarnation, open attempt, token and lease expiry. Defaults are a 3 s lease, 0.25 s heartbeat and backoff from a 0.5 s base up to 8 s. Part 1 uses a 2 s lease. The outbox commits with the transition. The relay retries up to eight total attempts before the DLQ. See `config.py`, `tests/test_ownership.py` and `tests/test_relay.py`.

**Race?** The first terminal commit wins. Approval checks `approval_id` and time. Cancellation can beat the timer. Late results cannot advance a job. Publication can be retracted. E5 scheduled {len(e['e5'])} cancels within ±50 ms using seed 7. E3 detected {sum(col(e['e3'],'duplicates'))} duplicates. E1 transition p50 / p95 (N) was {ins[0]} / {ins[1]} ms. E7 RUNNING was {stop[0]} / {stop[1]} ms. The tail estimate is tentative.

> See `results/verified/recovery_runs.csv` and `events_e*.csv`. Archived real LLM runs in `results/real_llm/summary.json` and `real_llm_server/summary.json` had 3 jobs each, with 9 and 6 calls respectively. Only the first series recorded model decisions, all `request_approval`.

## Wait time in virtual seconds, p50 / p95 (N)

{table}

{by_policy(policies)}

Seeds 11–15, scale 0.1. Phases span 0–150, 150–240 and 240–480 s. Limits are 6 slots and 150 admissions. ISO adds caps of 3 and 100 per tenant. N counts successful jobs, one total wait per job. Long jobs from the heavy tenant saw longer tail waits. DRR rejected {b['rejected_light1']} light1 and {b['rejected_light2']} light2 jobs. ISO rejected {c['rejected_light1']} and {c['rejected_light2']}. DRR charges estimated step costs. Aging limits starvation risk. Long steps run without preemption.

> See `results/tables/current/groups.csv`, `policies.csv` and `experiments/exp_load.py`. Bootstrap estimates use only five seeds. SQLite has one writer. NORMAL can lose recent commits on power loss.

## Run from the repository root with PYTHONPATH=src

`bash demo.sh` or `.\\demo.ps1` • `python -m pytest -q` • `python -m experiments.make_report`

`python -m experiments.ci_check results/verified --reps 10 --race-reps 300 --with-load --approval`

Local subset on Python 3.12.16 · {n} checks (`results/verified/offline_tests.txt`). CI for 276114c on Python 3.13.7 · {prior_ci()} pytest tests and both demos passed (`results/ci-276114c/`). Check new commits separately. Fallback in `demo_recorded_output.txt`.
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
