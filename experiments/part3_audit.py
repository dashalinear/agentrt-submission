"""Reproduce the five-seed simulator study from immutable raw files.

Each successful job contributes one total ready wait. Matched comparisons
intersect the two success sets on (seed, arrival time, tenant, class,
priority, phase). We require this key to be unique in the incoming trace.
Times are virtual seconds unless annotated wall/real. The main and approval
workloads are separate. No results are pooled across releases or OSes.
"""
from pathlib import Path
from collections import Counter, defaultdict
from itertools import product
from bisect import bisect_left
import csv, json
from experiments.exp_load import make_trace
from experiments.common import ROOT
tenants = ['heavy', 'light1', 'light2']
classes = ['short', 'long']
groups = list(product(tenants, classes))


def read(p):
    with open(p, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def write(path, rows):
    if not rows:
        path.unlink(missing_ok=True)
        return
    with open(path, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator='\n')
        w.writeheader()
        for row in rows:
            w.writerow({k: round(x, 8) if isinstance(x, float) else x for k, x in row.items()})


def percentile(a, p=0.95):
    x = sorted(a)
    if not x:
        return None
    z = (len(x) - 1) * p
    i = int(z)
    return x[i] + (x[min(i + 1, len(x) - 1)] - x[i]) * (z - i)


def tracekey(a):
    return (float(a.get('t_v', a.get('arrival_v'))), a['tenant'], a['job_class'], int(a['priority']), a['phase'])


def maximum_overlap(runs):
    ev = sorted(((r[k], delta) for r in runs for k, delta in [('start_v', 1), ('end_v', -1)]))
    high = count = 0
    for _, d in ev:
        count += d
        high = max(count, high)
    assert count == 0
    return high


def key(a):
    return (a['tenant'], a['job_class'])


def waiting(rs):
    return [r['wait_total_v'] for r in rs if r['state'] == 'SUCCEEDED']


def stats(xs):
    return {'p50_v': percentile(xs, 0.5), 'p95_v': percentile(xs), 'N_wait': len(xs), 'max_v': max(xs, default=None)}


def burst(r):
    return max(0, min(r['end_v'], 240) - max(r['start_v'], 150))


def boot(x):
    """Enumerate all 3125 draws of five whole seeds with replacement.

 Sort only once for each distinct multiplicity vector. Identical vector
 order across policies is essential for the paired percentile differences.
 """
    dists = []
    for weights, k in weights_list:
        z = [v for n, vals in zip(weights, x) for v in vals for i in range(n)]
        dists.extend([percentile(z)] * k)
    assert len(dists) == 3125
    return dists
weights_list = list(Counter((tuple((a.count(i) for i in range(5))) for a in product(range(5), repeat=5))).items())


def interval(vs):
    return [percentile(vs, p) for p in (0.025, 0.975)]


def dynamics(jobs, runs, samples):
    """Use measured per-class samples where available, and reconstruct
 historical samples from half-open job and attempt intervals otherwise.
 Last exit age includes any time the job spent running or in approval.
 """
    rows = []
    times = [r['t_v'] for r in samples]
    assert times == sorted(times)
    seq = defaultdict(list)
    for r in runs:
        seq[r['job_id']].append(r)
    n = len(times)

    def accumulate(series, a, b, created=None, ages=None):
        i, j = (bisect_left(times, a), bisect_left(times, b))
        for m in range(i, j):
            series[m] += 1
            if ages is not None:
                ages[m] = max(ages[m], times[m] - created)
    for u, c in groups:
        active = [0] * n
        queued = [0] * n
        age = [0.0] * n
        for j in jobs:
            if key(j) != (u, c):
                continue
            at = created = j['created_v']
            end = created + j['e2e_v']
            latest = 0
            for r in sorted(seq[j['job_id']], key=lambda x: x['start_v']):
                start = r['start_v']
                finish = r['end_v']
                accumulate(active, start, finish)
                accumulate(queued, at, start, created, age)
                latest = start - created
                at = finish
                if r['step'] == 'decide' and j['approval_wait_start_v'] != '':
                    at = float(j['approval_wait_end_v'] or end)
            if j['expired_in'] == 'QUEUED':
                accumulate(queued, at, end, created, age)
                latest = j['e2e_v']
            j['age_last_exit_v'] = latest
        if f'queued_{u}_{c}' in samples[0]:
            queued = [int(s[f'queued_{u}_{c}']) for s in samples]
            active = [int(s[f'active_{u}_{c}']) for s in samples]
            age = [float(s[f'oldest_job_age_{u}_{c}_v']) for s in samples]
        for t, q, a, old in zip(times, queued, active, age):
            rows.append(dict(tenant=u, job_class=c, t_v=t, queued=q, active=a, oldest_queued_age_v=old))
    eq = Counter()
    ea = Counter()
    for row in rows:
        k = (row['tenant'], row['t_v'])
        eq[k] += row['queued']
        ea[k] += row['active']
    driftq = drifta = 0
    for s in samples:
        for u in tenants:
            k = (u, s['t_v'])
            driftq += eq[k] != int(s['queued_' + u])
            drifta += ea[k] != int(s['active_' + u])
    return (rows, driftq, drifta)


def analyze(label, base, prefix, dst):
    """Cross-check traces and slot intervals before writing tables."""
    if not __debug__:
        raise RuntimeError('Do not disable assertions for the acceptance checks')
    folder = dst / label
    folder.mkdir(parents=True, exist_ok=True)

    def table(n):
        return read(base / (prefix + n + '.csv'))
    meta = json.loads((base / (prefix + 'meta.json')).read_text())
    seeds = meta['seeds']
    assert seeds == [11, 12, 13, 14, 15] and meta['time_scale'] == 0.1
    assert meta['phases'][1][1:3] == [150, 240]
    policies = list(dict.fromkeys((r['policy'] for r in meta['runs'])))
    assert len(meta['runs']) == len(policies) * 5
    assert meta['config_example']['max_queue_size'] == 150
    js = table('jobs')
    rs = table('step_runs')
    samples = table('timeseries')
    rej = table('rejections')
    for a, cols in [(js, ('created_v', 'wait_total_v', 'e2e_v', 'arrival_v')), (rs, ('start_v', 'end_v')),
        (samples, ('t_v', 'oldest_queued_age_v'))]:
        for r in a:
            for col in cols:
                r[col] = float(r[col])
    for j in js:
        assert j['state'] in ('SUCCEEDED', 'TIMED_OUT')
    for r in rs:
        assert r['start_v'] <= r['end_v']
    traces = {s: read(base / f'load_arrivals_seed{s}.csv') for s in seeds}
    for seed in seeds:
        assert [(tracekey(x), int(x['arrival_id'])) for x in traces[seed]] == [(tracekey(x), x['arrival_id']) for x in make_trace(seed)]

    def filt(rows, p, s=None):
        return [r for r in rows if r['policy'] == p and (s is None or int(r['seed']) == s)]
    seedinfo = []
    dynamics_rows = []
    summary = []
    aggregates = []
    perseed = []
    bypri = []
    matched = []
    distributions = []
    incident = []
    seeds_all = defaultdict(list)
    draws = {}
    idx = {}
    for p in policies:
        J = filt(js, p)
        R = filt(rs, p)
        X = filt(rej, p)
        T = filt(samples, p)
        all_steps = [r for r in R if r['outcome'] == 'ok']
        for s in seeds:
            j = filt(J, p, s)
            r = filt(R, p, s)
            x = filt(X, p, s)
            t = filt(T, p, s)
            m, = [z for z in meta['runs'] if z['policy'] == p and z['seed'] == s]
            assert len(j) == m['admitted'] and len(x) == m['rejected'] and (len(j + x) == m['arrivals'])
            assert Counter(map(tracekey, j + x)) == Counter(map(tracekey, traces[s]))
            assert len(set(map(tracekey, j + x))) == len(j + x)
            assert all((tracekey(traces[s][int(xx['arrival_id'])]) == tracekey(xx) for xx in x))
            assert len(set((y['job_id'] for y in j))) == len(j)
            mapping = {y['job_id']: y for y in j}
            assert all((key(mapping[a['job_id']]) == key(a) for a in r))
            peak = maximum_overlap(r)
            cap = max((maximum_overlap([a for a in r if a['tenant'] == u]) for u in tenants))
            assert peak == m['max_global_concurrency_observed'] <= m['global_limit'] == 6 and cap == max(m['max_per_tenant_observed'].values()) <= m['per_tenant_limit']
            dyn, qd, ad = dynamics(j, r, t)
            assert qd == ad == 0, (p, s, qd, ad)
            if 'admitted_total' in t[0]:
                assert all((int(sample['admitted_total']) <= 150 for sample in t))
                for a in j:
                    assert tracekey(a) == tracekey(traces[s][int(a['arrival_id'])])
            dynamics_rows.extend((dict(policy=p, seed=s, **v) for v in dyn))
            info = dict(policy=p, seed=s, trace_matches=True, arrivals=len(j + x), admitted=len(j),
                rejected=len(x), expired=sum((v['state'] == 'TIMED_OUT' for v in j)),
                succeeded=len(waiting(j)), jobs_per_v_s=len(waiting(j)) / m['makespan_v'],
                makespan_v=m['makespan_v'], wall_s=m['real_seconds'], peak_global=peak, limit=6,
                peak_tenant=cap, tenant_limit=m['per_tenant_limit'],
                max_queue_sampled=max((int(a['queued_total']) for a in t)), tenant_sample_cells=3 * len(t),
                queue_mismatches=qd, active_mismatches=ad)
            seedinfo.append(info)
            for a in t:
                q = int(a['queued_total'])
                act = int(a['active_total'])
                w = int(a['waiting_total'])
                assert sum((int(a['active_' + u]) for u in tenants)) == act
                assert sum((int(a['queued_' + u]) for u in tenants)) == q
                if q + act > 150 or (w > 0 and act < 6 and (q >= 6)):
                    time = a['t_v']
                    outside = sum((b['created_v'] <= time < b['created_v'] + b['e2e_v'] and (not (b['approval_wait_start_v'] and float(b['approval_wait_start_v']) <= time < float(b['approval_wait_end_v'] or 1000000000.0))) for b in j))
                    incident.append(dict(policy=p, seed=s, t_v=time, queued=q, active=act, waiting=w,
                        above_threshold=q + act > 150, outside_wait_via_jobs=outside))
            tot = sum((burst(v) for v in r if v['outcome'] == 'ok'))
            for u, c in groups:
                sel = [a for a in j if key(a) == (u, c)]
                vals = waiting(sel)
                seeds_all[p, u, c].append(vals)
                sub = [a for a in dyn if key(a) == (u, c)]
                part = [a for a in r if key(a) == (u, c)]
                if not vals:
                    raise ValueError(f'No completed jobs: {p}/{u}/{c} seed {s}')
                n = sum((v['state'] == 'SUCCEEDED' for v in sel))
                assert n == len(vals)
                perseed.append(dict(policy=p, seed=s, tenant=u, job_class=c, **stats(vals), succeeded=n,
                    admitted=len(sel), rejected=sum((key(a) == (u, c) for a in x)), expired=len(sel) - n,
                    jobs_per_v_s=n / m['makespan_v'],
                    oldest_job_exit_v=max((a['age_last_exit_v'] for a in sel)),
                    max_queue_sampled=max((a['queued'] for a in sub)), peak_active=maximum_overlap(part),
                    share_burst_ok_pct=100 * sum((burst(q) for q in part if q['outcome'] == 'ok')) / tot))
        mk = sum((i['makespan_v'] for i in seedinfo if i['policy'] == p))
        work = sum((burst(a) for a in all_steps))
        busy = sum((burst(a) for a in R))
        fullwork = sum((a['end_v'] - a['start_v'] for a in all_steps))
        successful = waiting(J)
        expired_ids = {(a['seed'], a['job_id']) for a in J if a['state'] == 'TIMED_OUT'}
        share_exp = sum((a['end_v'] - a['start_v'] for a in R if (a['seed'], a['job_id']) in expired_ids)) / sum((a['end_v'] - a['start_v'] for a in R))
        done = [a for a in J if a['state'] == 'SUCCEEDED' and 150 <= a['created_v'] + a['e2e_v'] < 240]
        sumrow = dict(policy=p, offered=len(J + X), admitted=len(J), succeeded=len(successful),
            rejected=len(X), expired=len(J) - len(successful), jobs_per_v_s=len(successful) / mk,
            burst_jobs_per_v_s=len(done) / (90 * 5), burst_done=len(done),
            burst_long=sum((a['job_class'] == 'long' for a in done)), util_pct=100 * busy / (90 * 5 * 6),
            slot_expired_pct=share_exp * 100, max_wait_success_v=max(successful),
            max_wait_admitted_v=max((a['wait_total_v'] for a in J)),
            oldest_job_exit_v=max((a['age_last_exit_v'] for a in J)),
            oldest_ready_sample_v=max((a['oldest_queued_age_v'] for a in T)),
            queue_max_sample=max((int(a['queued_total']) for a in T)),
            max_step_ok_v=max((a['end_v'] - a['start_v'] for a in all_steps)), n_ok=len(all_steps),
            n_over_1_5=sum((a['end_v'] - a['start_v'] > 1.5 for a in all_steps)), samples=len(T),
            over_150=sum((int(a['queued_total']) + int(a['active_total']) > 150 for a in T)),
            peak_queued_plus_active=max((int(a['queued_total']) + int(a['active_total']) for a in T)),
            peak_admitted=max((int(a['admitted_total']) for a in T if 'admitted_total' in a), default=None))
        for u in tenants:
            mine = [a for a in all_steps if a['tenant'] == u]
            sumrow['share_' + u + '_pct'] = 100 * sum((burst(a) for a in mine)) / work
            sumrow['rejected_' + u] = sum((a['tenant'] == u for a in X))
            sumrow['expired_' + u] = sum((a['tenant'] == u and a['state'] == 'TIMED_OUT' for a in J))
        summary.append(sumrow)
        for u, c in groups:
            bucket = [a for a in J if key(a) == (u, c)]
            rejected = [a for a in X if key(a) == (u, c)]
            part = [a for a in all_steps if key(a) == (u, c)]
            ok = waiting(bucket)
            admit = [a['wait_total_v'] for a in bucket]
            N = sum((a['state'] == 'SUCCEEDED' for a in bucket))
            assert N == len(ok)
            mem = [a for a in perseed if (a['policy'], a['tenant'], a['job_class']) == (p, u, c)]
            bootvals = boot(seeds_all[p, u, c])
            draws[p, u, c] = bootvals
            ci = interval(bootvals)
            assert len(ok) == sum((v['succeeded'] for v in mem))
            idx[p, u, c] = {(a['seed'], tracekey(a)): a['wait_total_v'] for a in bucket if a['state'] == 'SUCCEEDED'}
            assert len(idx[p, u, c]) == N
            aggregated = dict(policy=p, tenant=u, job_class=c, **stats(ok), succeeded=N,
                seed_p95_min_v=min((v['p95_v'] for v in mem)),
                N_at_min=min(mem, key=lambda v: v['p95_v'])['N_wait'],
                seed_p95_max_v=max((v['p95_v'] for v in mem)),
                N_at_max=max(mem, key=lambda v: v['p95_v'])['N_wait'],
                seed_N_min=min((v['N_wait'] for v in mem)), seed_N_max=max((v['N_wait'] for v in mem)),
                boot_lo_v=ci[0], boot_hi_v=ci[1], admitted_p50_v=percentile(admit, 0.5),
                admitted_p95_v=percentile(admit), N_admitted=len(admit), admitted_max_v=max(admit),
                rejected=len(rejected), expired=len(admit) - N, jobs_per_v_s=N / mk,
                oldest_job_exit_v=max((a['age_last_exit_v'] for a in bucket)),
                max_queue_sampled=max((v['max_queue_sampled'] for v in mem)),
                peak_active=max((v['peak_active'] for v in mem)),
                work_burst_ok_pct=100 * sum((burst(a) for a in part)) / work,
                work_full_ok_pct=100 * sum((a['end_v'] - a['start_v'] for a in part)) / fullwork,
                tenant_burst_ok_pct=sumrow['share_' + u + '_pct'])
            aggregates.append(aggregated)
            for prior in (0, 1):
                for phase in ('all', 'P1_below', 'P2_burst', 'P3_recovery'):
                    rows = [a for a in bucket if int(a['priority']) == prior and (phase == 'all' or a['phase'] == phase)]
                    bypri.append(dict(policy=p, tenant=u, job_class=c, priority=prior, phase=phase,
                        **stats(waiting(rows)), admitted=len(rows), expired=len(rows) - len(waiting(rows)),
                        rejected=sum((int(a['priority']) == prior and (phase == 'all' or a['phase'] == phase) for a in rejected))))
            for i, x in enumerate(sorted(ok), 1):
                distributions.append(dict(policy=p, tenant=u, job_class=c, wait_v=x, rank=i, n=N, ecdf=i / N))
        assert sum((a['succeeded'] for a in aggregates if a['policy'] == p)) == len(successful)
        assert abs(sum((a['work_burst_ok_pct'] for a in aggregates if a['policy'] == p)) - 100) < 1e-06
    if 'fifo' in policies:
        for p in policies:
            if p == 'fifo':
                continue
            for u, c in groups:
                A, B = [idx[t, u, c] for t in ('fifo', p)]
                both = sorted(A.keys() & B.keys())
                diffs = [b - a for a, b in zip(draws['fifo', u, c], draws[p, u, c])]
                ci = interval(diffs)
                matched.append(dict(policy_vs_fifo=p, tenant=u, job_class=c, fifo_p95_v=percentile(A.values()),
                    fifo_N=len(A), policy_p95_v=percentile(B.values()), policy_N=len(B),
                    diff_p95_boot_lo_v=ci[0], diff_p95_boot_hi_v=ci[1],
                    matched_fifo_p50_v=percentile([A[k] for k in both], 0.5),
                    matched_other_p50_v=percentile([B[k] for k in both], 0.5),
                    matched_fifo_p95_v=percentile([A[k] for k in both]), matched_N_fifo=len(both),
                    matched_other_p95_v=percentile([B[k] for k in both]), matched_N_other=len(both)))
    sizes = [len(v) for v in traces.values()]
    checks = dict(label=label, direct_class_samples='queued_heavy_short' in samples[0],
        environment=meta['env'], seeds=seeds, inputs_per_seed=sizes,
        long=sum((a['job_class'] == 'long' for t in traces.values() for a in t)),
        priority_one=sum((a['priority'] == '1' for t in traces.values() for a in t)),
        seed_trace_checks=len(seedinfo),
        total_recorded_real_seconds=round(sum((x['wall_s'] for x in seedinfo)), 2),
        sum_succeeded=sum((x['succeeded'] for x in aggregates)), group_count=len(aggregates),
        seed_group_count=len(perseed), min_seed_N=min((v['N_wait'] for v in perseed)),
        max_seed_N=max((v['N_wait'] for v in perseed)), min_N=min((v['N_wait'] for v in aggregates)),
        max_N=max((v['N_wait'] for v in aggregates)),
        non_ok=dict(Counter((a['outcome'] for a in rs if a['outcome'] != 'ok'))),
        mismatched_queue_cells=sum((a['queue_mismatches'] for a in seedinfo)),
        mismatched_active_cells=sum((a['active_mismatches'] for a in seedinfo)),
        tenant_sample_cells=len(samples) * 3,
        approval_shortfall=sum((not a['above_threshold'] and a['waiting'] > 0 and (a['active'] < 6) and (a['queued'] >= 6) for a in incident)))
    for name, rows in [('groups', aggregates), ('by_seed', perseed), ('runs', seedinfo), ('policies', summary),
        ('matched', matched), ('ecdf', distributions), ('by_priority', bypri), ('timeseries', dynamics_rows),
        ('threshold_cases', incident)]:
        write(folder / (name + '.csv'), rows)
    (folder / 'checks.json').write_text(json.dumps(checks, indent=2, ensure_ascii=False) + '\n')
    print(label, checks['sum_succeeded'], 'successful jobs in', len(seedinfo), 'runs')
    return checks


def build():
    """Five independent tables, same method and never mixed populations."""
    location = Path(ROOT) / 'results'
    for label, group, prefix in [('current', 'verified', 'load_'),
        ('current_approval', 'verified', 'loadappr_'), ('windows', 'raw', 'load_'),
        ('linux', 'raw_linux', 'load_'), ('approval', 'raw', 'loadappr_')]:
        analyze(label, location / group, prefix, location / 'tables')


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if not args.source and not args.output:
        build()
    elif args.source and args.output and not args.output.exists():
        analyze('current', args.source, 'load_', args.output)
        if (args.source/'loadappr_meta.json').is_file():
            analyze('current_approval', args.source, 'loadappr_', args.output)
    else:
        parser.error('Provide both --source and a new --output folder.')
