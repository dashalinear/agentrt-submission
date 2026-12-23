"""Recompute the current report tables, selected README claims and local links.

Run with python scripts/check_report.py. Only stdlib; no generator imports or
derived tables. A nonzero exit indicates an unmatched row, field or link.
"""
import csv
import json
import math
import re
from collections import Counter, defaultdict
from itertools import combinations_with_replacement
from pathlib import Path
from statistics import median, quantiles

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'results/verified'
OUT = ROOT / 'docs/audit/current_crosscheck.csv'
REPORT = 'REPORT.md'
DOCS = {p: (ROOT / p).read_text(encoding='utf-8').splitlines()
        for p in (REPORT, 'README.md', 'README.en.md')}
records = []


def read(name):
    with (RAW / name).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def rows(prefix, doc=REPORT):
    return [(n, line) for n, line in enumerate(DOCS[doc], 1) if line.startswith(prefix)]


def check(doc, n, field, actual, expected, source):
    match = str(actual) == str(expected)
    if isinstance(expected, float) and re.fullmatch(r'-?\d+\.\d+', str(actual)):
        # Allow half a displayed unit, including exact ties rounded via CSV.
        match = abs(float(actual) - expected) <= .5 * 10**-len(actual.split('.')[1]) + 1e-10
    # Stabilize the exported CSV across Python versions with different summation algorithms.
    if isinstance(expected, float):
        expected = round(expected, 9)
    records.append((doc, n, field, actual, expected, source, 'OK' if match else 'FAIL'))


def table(label, occurrence, values, source):
    n, line = rows('| ' + label)[occurrence]
    fields = [x.strip() for x in line.strip('|').split('|')]
    head = n - 1
    while head > 0 and DOCS[REPORT][head - 1].startswith('|'):
        head -= 1
    names = [x.strip() for x in DOCS[REPORT][head].strip('|').split('|')]
    if len(fields) != len(values) + 1 or len(fields) != len(names):
        raise ValueError(f'Unexpected table structure at {n}')
    for col, field, want in zip(names[1:], fields[1:], values):
        parts = re.findall(r'\d+(?:\.\d+)?', field) or [field]
        numbers = want if isinstance(want, tuple) else (want,)
        key = fields[0] + ' / ' + col
        if len(parts) != len(numbers):
            raise ValueError(f'Unexpected values in {key}: {field}')
        for i, (actual, expected) in enumerate(zip(parts, numbers)):
            check(REPORT, n, key + (f' [{i+1}]' if len(parts) > 1 else ''),
                  actual, expected, source)


def phrase(doc, pattern, expected, source):
    found = [(n, m.group(1)) for n, line in enumerate(DOCS[doc], 1)
             if (m := re.search(pattern, line))]
    n, actual = found[0] if len(found) == 1 else (0, 'missing or ambiguous')
    check(doc, n, pattern, actual.replace(',', '.'), expected, source)


def numbers(prefix, expected, source):
    """Check all numbers (excluding identifiers like S2a, p95) in one paragraph."""
    ((n, line),) = rows(prefix)
    found = re.findall(r'(?<![\w.])-?\d+(?:\.\d+)?', line)
    if len(found) != len(expected):
        raise ValueError(f'Unexpected paragraph values at {n}: {found}')
    for i, (actual, value) in enumerate(zip(found, expected), 1):
        check(REPORT, n, f'{prefix} [{i}]', actual, value, source)


def nums(data, key):
    return [float(r[key]) for r in data if r[key]]


def tail(values):
    return quantiles(values, n=20, method='inclusive')[-1]


def recovery():
    source = 'results/verified/recovery_runs.csv'
    data = read('recovery_runs.csv')
    table('Recovery |', 0, [len(data), 'Baseline and four failure types with a local receiver'], source)
    base = median(nums([r for r in data if r['case'] == 'baseline'], 'total_time_s'))
    cols = ('llm_calls', 'tool_calls', 'repeated_llm_calls', 'repeated_tool_calls',
            'unknown_outcome_calls', 'publish_physical', 'publish_logical', 'logical_duplicates')
    estimates = []
    for scenario in sorted({r['case'] for r in data}):
        label = 'Baseline' if scenario == 'baseline' else scenario.split('_')[0].capitalize() + ' •'
        group = [r for r in data if r['case'] == scenario]
        elapsed = nums(group, 'total_time_s')
        resume = [median(v) if v else '–' for v in
                  (nums(group, 'resume_after_ready_s'), nums(group, 'resume_after_spawn_s'))]
        states = ','.join(sorted({r['final_state'] for r in group}))
        table(label, 0, [len(group), states, median(elapsed), (min(elapsed), max(elapsed)),
                         median(elapsed) - base, *resume], source)
        table(label, 1, [sum(int(r[col]) for r in group) for col in cols], source)
        phrase('README.md', r'(\d+) repetitions', len(group), source + '/' + scenario)
        if label.startswith('S2'):
            estimates.extend([sum(int(r['extra_tokens_estimate']) for r in group),
                              sum(nums(group, 'cost_extra_estimate_usd'))])
        if label.startswith('S4'):
            pauses = zip(*(json.loads(r['retry_pauses_s']) for r in group))
            numbers('S4 recorded', [sum(int(r['transient_attempts']) for r in group), len(group),
                                *map(median, pauses)], source)
    numbers('The cost estimate', [*estimates, 200], source + ' + experiments/exp_recovery.py')


def events():
    files = sorted(RAW.glob('events_e*.csv'))
    a, b, c, d, e, f, g = [read(p.name) for p in files]
    def total(col):
        return sum(int(r[col]) for r in c)
    outcomes = Counter(r['final'] for r in e)
    metrics = [
        [len(a), sum(r['final'] == 'SUCCEEDED' for r in a)],
        [len(b), sum(r['final'] == 'TIMED_OUT' for r in b)],
        [total('copies'), (total('applied'), total('duplicates'), total('logical_publications'))],
        [len(d), (sum(r['event_outcome'] == 'ignored_terminal' for r in d),
                  sum(r['version_changed'] == 'True' for r in d))],
        [len(e), tuple(outcomes[s] for s in ('SUCCEEDED', 'CANCELLED', 'TIMED_OUT'))],
        [len(f), sum(r['deadline_before'] == r['deadline_after'] and
                     r['approval_id_before'] == r['approval_id_persisted'] == r['approval_id_after']
                     for r in f)],
        [len(g), 'Grouped by actual state at cancellation']]
    for i, (file, values) in enumerate(zip(files, metrics), 1):
        table(f'E{i} •', 0, values, str(file.relative_to(ROOT)))
    measurements = [(1, 'Transition', nums(a, 'event_to_transition_ms')),
                    (1, 'Return after commit', nums(a, 'event_to_commit_return_ms')),
                    (1, 'Next step starts', nums(a, 'event_to_next_step_start_ms'))]
    for state in ('QUEUED', 'RUNNING', 'WAITING_EVENT'):
        measurements.append((7, 'Cancel from ' + state,
                             nums([r for r in g if r['cancel_in'] == state], 'stop_latency_ms')))
    for i, label, v in measurements:
        table(f'E{i} • {label}', 0, [median(v), (tail(v), len(v)), (min(v), max(v))],
              str(files[i-1].relative_to(ROOT)))
    phrase(REPORT, r'The receiver retracted (\d+) publications', sum(r['publication_retracted'] == 'True' for r in e),
           str(files[4].relative_to(ROOT)))
    history = RAW / 'events_transitions.jsonl'
    changes = [json.loads(row) for row in history.read_text().splitlines()]
    allowed = {
        None: {'QUEUED'},
        'QUEUED': {'RUNNING', 'CANCELLED', 'TIMED_OUT'},
        'RUNNING': {'QUEUED', 'WAITING_EVENT', 'SUCCEEDED', 'FAILED', 'TIMED_OUT', 'CANCELLED'},
        'WAITING_EVENT': {'QUEUED', 'FAILED', 'CANCELLED', 'TIMED_OUT'},
    }
    trace = str(history.relative_to(ROOT)) + ' + src/agentrt/states.py'
    phrase(REPORT, r'We checked (\d+) transitions', len(changes), trace)
    phrase(REPORT, r'(\d+) invalid transitions',
           sum(row['dst'] not in allowed.get(row['src'], set()) for row in changes), trace)
    phrase(REPORT, r'(\d+) changes from terminal states',
           sum(row['src'] not in allowed for row in changes), trace)
    phrase(REPORT, r'Lifecycle \| (\d+) races', len(e), str(files[4].relative_to(ROOT)))


def bootstrap(blocks):
    draws = []
    for selection in combinations_with_replacement(range(len(blocks)), len(blocks)):
        weight = math.factorial(len(blocks))
        for count in Counter(selection).values():
            weight //= math.factorial(count)
        draws.extend([tail([x for k in selection for x in blocks[k]])] * weight)
    return draws


def interval(draws):
    cuts = quantiles(draws, n=40, method='inclusive')
    return cuts[0], cuts[-1]


def peak(steps):
    changes = defaultdict(int)
    for r in steps:
        changes[r['seed'], float(r['start_v'])] += 1
        changes[r['seed'], float(r['end_v'])] -= 1
    count = high = 0
    for t in sorted(changes):
        count += changes[t]
        high = max(count, high)
    return high


def load(prefix):
    source = 'results/verified/' + prefix + '_{jobs,rejections,step_runs,timeseries}.csv + meta.json'
    meta = json.loads((RAW / (prefix + '_meta.json')).read_text())
    fields = ('jobs', 'rejections', 'step_runs', 'timeseries')
    data = [read(prefix + '_' + k + '.csv') for k in fields]
    totals = {}
    matched, distributions, priority = [], [], []
    seeds = meta['seeds']
    start, end = meta['phases'][1][1:3]
    window = (end - start) * len(seeds)
    for policy, name in [('fifo', 'FIFO'), ('drr', 'DRR'), ('drr_iso', 'ISO')]:
        if prefix == 'loadappr' and name != 'DRR':
            continue
        jobs, rejected, steps, samples = [[r for r in dataset if r['policy'] == policy]
                                          for dataset in data]
        duration = sum(r['makespan_v'] for r in meta['runs'] if r['policy'] == policy)
        last = defaultdict(float)
        for r in steps:
            last[r['job_id']] = max(last[r['job_id']], float(r['start_v']))
            r['work'] = float(r['end_v']) - float(r['start_v'])
            r['burst'] = max(0, min(end, float(r['end_v'])) - max(start, float(r['start_v'])))
        def age(group):
            return max(float(r['e2e_v']) if r['expired_in'] == 'QUEUED' else
                       last[r['job_id']] - float(r['created_v']) for r in group)
        done = [r for r in jobs if r['state'] == 'SUCCEEDED']
        expired = {r['job_id'] for r in jobs if r['state'] == 'TIMED_OUT'}
        if len({r['job_id'] for r in done}) != len(done) or len(done) + len(expired) != len(jobs):
            raise ValueError('Non-unique success or unexpected terminal state')
        summary = [len(jobs) + len(rejected), len(jobs), len(done), len(rejected), len(expired),
                   len(done)/duration, max(nums(done, 'wait_total_v')), age(jobs)]
        totals[name] = summary
        if name == 'DRR':
            table('DRR with approval' if prefix == 'loadappr' else 'DRR without approval', 0, summary, source)
        if prefix == 'loadappr':
            numbers('A separate DRR experiment', [int(100 * meta['approval_share']), int(meta['approval_delay_v']),
                    len(nums(jobs, 'approval_wait_start_v')), int(max(nums(samples, 'waiting_total'))),
                    int(max(nums(samples, 'admitted_total'))), meta['config_example']['max_queue_size']], source)
            phrase(REPORT, r'Approval \| (\d+) runs', len(meta['runs']), source)
            continue
        table(name + ' |', 0, summary, source)
        ok = [r for r in steps if r['outcome'] == 'ok']
        burst = sum(r['burst'] for r in ok)
        work = sum(r['work'] for r in ok)
        shares = []
        for tenant in ('heavy', 'light1', 'light2'):
            shares.append(100 * sum(r['burst'] for r in ok if r['tenant'] == tenant) / burst)
            for kind in ('short', 'long'):
                label = f'{name} • {tenant} {kind}'
                def group(rs):
                    return [r for r in rs if r['tenant'] == tenant and r['job_class'] == kind]
                complete = group(done)
                admitted = group(jobs)
                waits = nums(complete, 'wait_total_v')
                if len(waits) != len(complete):
                    raise ValueError('Missing successful wait')
                blocks = [nums([r for r in complete if int(r['seed']) == s], 'wait_total_v') for s in seeds]
                draws = bootstrap(blocks)
                if (tenant, kind) == ('heavy', 'short') and name != 'ISO':
                    matched.append({(r['seed'], r['arrival_id']): float(r['wait_total_v']) for r in complete})
                    distributions.append(draws)
                    if name == 'DRR':
                        for level in ('0', '1'):
                            subgroup = [r for r in admitted if r['priority'] == level and r['phase'] == 'P2_burst']
                            priority.extend([sum(r['state'] == 'TIMED_OUT' for r in subgroup), len(subgroup)])
                table(label, 0, [median(waits), (tail(waits), len(waits)), max(waits),
                                 interval(draws),
                                 (tail(nums(admitted, 'wait_total_v')), len(admitted))], source)
                table(label, 1, [(tail(b), len(b)) for b in blocks], source)
                table(label, 2, [len(complete), len(group(rejected)), len(admitted)-len(complete),
                                 age(admitted), len(complete)/duration,
                                 max(int(r[f'queued_{tenant}_{kind}']) for r in samples),
                                 peak(group(steps)), 100 * sum(r['burst'] for r in group(ok))/burst,
                                 100 * sum(r['work'] for r in group(ok))/work], source)
        table(name + ' |', 1, [*shares, 100 * sum(r['burst'] for r in steps)/(window * meta['global_concurrency']),
                               100 * sum(r['work'] for r in steps if r['job_id'] in expired)/sum(r['work'] for r in steps),
                               sum(start <= float(r['created_v']) + float(r['e2e_v']) < end for r in done)/window], source)
    if prefix == 'load':
        d, f, i = (totals[n] for n in ('DRR', 'FIFO', 'ISO'))
        table('Scheduling |', 0, [len(meta['runs']), (sum(v[2] for v in totals.values()),
              len({(r['policy'], r['tenant'], r['job_class']) for r in data[0]}))], source)
        numbers('Both light tenants', [f[6], d[6], d[2]-f[2], d[4]-f[4]], source)
        common = set(matched[0]) & set(matched[1])
        limits = interval([b-a for a, b in zip(*distributions)])
        numbers('For heavy short jobs', [tail(matched[0].values()), len(matched[0]),
                tail(matched[1].values()), len(matched[1]), *limits,
                tail([matched[0][k] for k in common]), len(common),
                tail([matched[1][k] for k in common]), len(common)], source)
        loss = [r for r in data[0] if r['tenant'] == 'heavy' and r['job_class'] == 'short'
                and r['policy'] == 'drr' and r['state'] == 'TIMED_OUT']
        end_times = [(float(r['created_v']) + float(r['e2e_v']), r['phase']) for r in loss]
        during = len([1 for t, _ in end_times if start <= t < end])
        late = len([1 for t, phase in end_times if phase == 'P2_burst' and t >= end])
        numbers('Of the heavy short jobs', [*priority[:2], 0, *priority[2:], 1, during, late], source)
        for regex, value in [(r'DRR completed (\d+) jobs', d[2]), (r'compared with (\d+) under FIFO', f[2]),
                             (r'(\d+) expired under DRR', d[4]), (r'expired under DRR and (\d+) under FIFO', f[4]),
                             (r'(\d+\.\d+) jobs per virtual second under ISO', i[5]), (r'(\d+\.\d+) under DRR', d[5])]:
            phrase('README.md', regex, value, source)


def references():
    for doc, lines in DOCS.items():
        for n, line in enumerate(lines, 1):
            for target in re.findall(r'\]\(([^)]+)\)', line):
                if '://' not in target:
                    path = ROOT / target.split('#')[0]
                    check(doc, n, 'local link', target, target if path.exists() else 'missing', 'working tree')
    tests = RAW / 'offline_tests.txt'
    log = tests.read_text(encoding='utf-8')
    if not log.strip().endswith('OK'):
        raise ValueError('Offline test log does not show a successful run')
    passed = int(re.search(r'Ran (\d+) tests', log).group(1))
    ci = ROOT / 'results/ci-57499ee/linux-checks.txt'
    included = [line for line in ci.read_text(encoding='utf-8').splitlines()
                if line.startswith('tests/') and ' PASSED ' in line]
    phrase(REPORT, r'commit 57499ee passed (\d+) pytest tests', len(included), str(ci.relative_to(ROOT)))
    assert any('test_http_concurrent_create_cancel_and_approval' in line for line in included)
    offline_python = log.splitlines()[0].split()[-1]
    measured = json.loads((RAW / 'recovery_meta.json').read_text())['env']['python']
    phrase(REPORT, r'Offline tests \| (\d+)', passed, str(tests.relative_to(ROOT)))
    for doc in ('README.md', 'README.en.md'):
        phrase(doc, r'(\d+) checks on Python', passed, str(tests.relative_to(ROOT)))
        phrase(doc, r'Python (\d+\.\d+\.\d+)\]', (ROOT / '.python-version').read_text().strip(), '.python-version')
        phrase(doc, r'macOS.*Python (\d+\.\d+\.\d+)', measured, 'results/verified/recovery_meta.json')
        phrase(doc, r'checks on Python (\d+\.\d+\.\d+)', offline_python, str(tests.relative_to(ROOT)))
    for folder, pattern in [('real_llm', r'(\d+) model calls'), ('real_llm_server', r'(\d+) draft calls')]:
        path = ROOT / 'results' / folder
        calls = [json.loads(s) for s in (path / 'calls.jsonl').read_text().splitlines()]
        ok = [r for r in calls if r['provider'] == 'llm' and r['outcome'] == 'ok']
        counts = Counter(r['name'] for r in ok)
        metadata = json.loads((path / 'summary.json').read_text())
        decisions = [d for j in metadata['jobs'] for d in j.get('decisions', [])]
        approval = sum(d['llm_choice'] == 'request_approval' for d in decisions)
        source = f'results/{folder}/calls.jsonl + summary.json'
        table(metadata['model'], 0, [len({r['job_id'] for r in ok}), len(ok),
                                     counts['draft'], counts['decide'], approval or 'No record'], source)
        for doc in ('README.md', 'README.en.md'):
            phrase(doc, pattern, len(ok), source)


if __name__ == '__main__':
    recovery()
    events()
    load('load')
    load('loadappr')
    references()
    with OUT.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(['document', 'line', 'metric', 'published', 'independent', 'source', 'status'])
        writer.writerows(records)
    failed = [r for r in records if r[-1] == 'FAIL']
    for row in failed:
        print(row)
    print(f'{len(records)} checks, {len(failed)} mismatches')
    raise SystemExit(bool(failed))
