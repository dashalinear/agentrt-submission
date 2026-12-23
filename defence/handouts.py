"""Generate the English rehearsal script and the slide-by-slide evidence index."""
import csv
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
WPM = 130
MAIN = 12
WINDOW = 50
STUDY = 'results/verified/'
TABLES = 'results/tables/current/'
SRC = 'src/agentrt/'
EVENTS = [p.relative_to(ROOT).as_posix() for p in sorted((ROOT / STUDY).glob('events_e*.csv'))]
GROUPS = TABLES + 'groups.csv'
POLICIES = TABLES + 'policies.csv'
RECOVERY = STUDY + 'recovery_runs.csv'
MODELS = [f'results/{d}/{f}' for d in ('real_llm', 'real_llm_server') for f in ('summary.json', 'calls.jsonl')]
CI = ['results/ci-57499ee/linux-checks.txt', 'results/ci-57499ee/windows-demo.txt']
WAIT = ('Each job contributes one `wait_total_v` across its ready intervals. '
        'Use `policy`, `tenant` and `job_class` to locate the row. '
        'Successful jobs use `p50_v`, `p95_v`, `N_wait` and `max_v`. '
        'All admitted jobs use `admitted_p50_v`, `admitted_p95_v` and `N_admitted`. '
        'The last unclaimed interval counts when a queued job expires. Rejected arrivals have no observed wait.')
GROUP = (WAIT + ' Counts of `rejected` and `expired` are group totals. The footer uses '
         '`succeeded`, `admitted` and `oldest_job_exit_v` for the entire policy. '
         'Age starts at creation and ends at the last queue exit. It differs from cumulative wait.')
GROUP_PATHS = [GROUPS, POLICIES, STUDY+'load_jobs.csv', STUDY+'load_rejections.csv', 'experiments/part3_audit.py']
DETAILS = {
    1: ('S1 checks checkpoint reuse. S3b compares requests with logical receiver records. Compare successful waits by tenant and class for FIFO and DRR.', [RECOVERY, GROUPS, 'tests/test_recovery.py']),
    2: ('The agent chooses actions in `step_decide`. Database triggers validate transitions. The store claims and commits steps, while the worker coordinates execution.', [SRC+'agent.py', SRC+'db.py', SRC+'store.py', SRC+'worker.py']),
    3: ('The HTTP API and CLI enter the store. A worker calls tools, the model and the separate test publisher. The diagram shows QUEUED to RUNNING and back, RUNNING to WAITING_EVENT and WAITING_EVENT back to QUEUED. Repeated QUEUED labels denote one state. See `ALLOWED_TRANSITIONS` for terminal edges, including failure on rejection after the revision budget runs out.', [SRC+f+'.py' for f in ('api','cli','runtime','states','store','db','publisher')]),
    4: ('`create_job` looks up the tenant and key. `submit_event` records an event and its receipt. `_apply_event` checks `approval_id`. `_cas` inserts outbox messages. The test receiver checks the key and request body before replay.', [SRC+'store.py',SRC+'publisher.py','tests/test_events.py','tests/test_idempotency.py','tests/test_relay.py']),
    5: ('For each `case`, count jobs and sum `repeated_llm_calls`, `repeated_tool_calls`, `logical_duplicates`, `unknown_outcome_calls`, `publish_physical` and `publish_logical`. Take the median of recorded `resume_after_ready_s`. A displayed zero may reflect rounding. A dash means no replacement worker. S4 counts retries following the first failure.', [RECOVERY,STUDY+'recovery_calls.jsonl', STUDY+'recovery_step_runs.jsonl','experiments/exp_recovery.py']),
    6: ('E1 to E6 map to driver functions for timely approval, no reply, duplication, late delivery, races and restart. For E5 inspect `terminal_from`, `final` and `terminal_ts_minus_deadline_ms`. Check the withdrawal marker independently of job state.', [*EVENTS[:6], 'tests/test_races.py','tests/test_relay.py',SRC+'store.py']),
    7: ('For E1 use `event_to_transition_ms`, `event_to_commit_return_ms` and `event_to_next_step_start_ms`. Take E7 `stop_latency_ms` where `cancel_in=RUNNING`. Each row gives the median, interpolated 95th percentile, sample count and extremes. Sum E3 `duplicates`, count E4 late rows and inspect `version_changed`. Count all transition records including creation and check edges and terminal states.', [EVENTS[0],EVENTS[2],EVENTS[3],EVENTS[6],STUDY+'events_transitions.jsonl','tests/test_timers_and_slots.py','tests/test_admission.py']),
    8: ('`PHASES` defines steady load 0–150 s, burst 150–240 s and recovery 240–480 s. `GLOBAL_CONC`, `MAX_QUEUE` and `POLICIES` set the limits. Compare `offered` with the sum of the five arrival traces. `load_meta.json` supplies `seeds` and `time_scale`. The HTTP response is in the create route.', ['experiments/exp_load.py',STUDY+'load_meta.json',POLICIES,SRC+'scheduler.py',SRC+'api.py']),
    9: (WAIT + ' Each displayed pair is p95 (N). Read FIFO, DRR and ISO success and admitted columns independently.', GROUP_PATHS),
    10: ('Take the minimum `N_wait` over six tenant/class pairs within each policy and each operating system. The bar heights are `jobs_per_v_s` from the current macOS series. Check `succeeded`, `expired`, `rejected_light1` and `rejected_light2` before comparing rates.', ['results/tables/'+k+'/groups.csv' for k in ('windows','linux','current')]+[POLICIES,TABLES+'runs.csv','experiments/part3_audit.py']),
    11: ('The test count and Python patch version come from the Linux job summary for 57499ee. Windows supplied demo evidence only. Simulator details come from `env` and the recovery row count. The two real-model samples count ordinary jobs and call records only. Reproduction commands assume the environment in the README.', [*CI,'.github/workflows/ci.yml','.python-version','Dockerfile',STUDY+'recovery_meta.json',RECOVERY,*MODELS,'README.md']),
    12: ('The four point weights come from the supplied course assignment, Acceptance and Grading Criteria. They are rubric weights. The evidence corresponds to the listed experiments and the live demo driver.', ['REPORT.md','ACCEPTANCE_AUDIT.md','demo/run.py','demo_script.md']),
    13: ('Runtime schema, transactions and receiver tables are in the source files below. The receiver has its own database.', [SRC+'db.py',SRC+'store.py',SRC+'publisher.py']),
    14: ('Read `JobLimits` and `Config` for default step, job, lease, retry and capacity limits. `claim_outbox` reserves a delivery attempt before I/O. `retry_dead_letter` preserves its message ID.', [SRC+'config.py',SRC+'store.py','tests/test_relay.py']),
    15: ('Group `total_time_s` by `case` and report median, minimum and maximum. The bars use the same medians. Sum `publish_physical` and `publish_logical`. `extra_tokens_ok` describes confirmed additional usage only.', [RECOVERY,STUDY+'recovery_calls.jsonl','experiments/exp_recovery.py']),
    16: ('Count rows per series. E3 sums `applied`, `duplicates` and `logical_publications`. E4 compares versions. E5 groups by `final` and sums `publication_retracted`. The scheduled jitter is in `e5_races`. E6 groups `worker_ready_to_terminal_ms` by `variant` and compares approval IDs and deadlines. E7 uses actual `cancel_in`.', [*EVENTS,'experiments/exp_events.py']),
    17: ('FIFO. ' + GROUP, GROUP_PATHS),
    18: ('DRR. ' + GROUP, GROUP_PATHS),
    19: ('DRR ISO. ' + GROUP, GROUP_PATHS),
    20: ('Count rows in the seed 11 arrival file. Each point below is the mean of `queued_total` or `active_total` for one policy in [t, t+5), rounded to three decimals. The three sample columns count time-series readings in each window for hover labels, distinct from completed jobs. The time column is `t_v`, the left edge in virtual seconds. The windows cover the planned trace through 480 s and exclude subsequent drain. The planner sets the burst end at 240 s.', [STUDY+'load_arrivals_seed11.csv',STUDY+'load_timeseries.csv','experiments/exp_load.py','defence/slides.py']),
    21: ('`share_heavy_pct`, `share_light1_pct` and `share_light2_pct` use successful step time clipped to the burst. `rejected`, `expired`, `succeeded` and `max_wait_success_v` cover full runs. Subtract FIFO from DRR for the two footer differences.', [POLICIES,STUDY+'load_step_runs.csv','experiments/part3_audit.py']),
    22: ('The model name and ordinary `jobs[].e2e_s` give sample size, median and range. Count `draft` and `decide` in each ordinary call ledger. Exclude all separate recovery trials.', [*MODELS, 'tests/test_decide.py']),
    23: ('`percentile` interpolates at (N−1)q. `boot` enumerates 5⁵ whole-seed resamples with replacement. Read `matched_fifo_p95_v`, `matched_other_p95_v` and both matched Ns in the DRR versus FIFO heavy/short row. Divide total successes by summed run durations including drain.', ['experiments/part3_audit.py',TABLES+'matched.csv',TABLES+'runs.csv','tests/test_analysis.py']),
    24: ('Compare each short commit ID with its test via `git show <sha> -- tests`. Later local changes require their own verification. The archived CI evidence covers 57499ee only.', ['tests/'+p+'.py' for p in ('test_ownership','test_admission','test_relay','test_submission','test_defense_regressions')]+CI),
    25: ('Question numbers follow the instructor’s six prompts in order. Match Q1 through Q6 to the report headings and the separate answers.', ['REPORT.md','docs/answers.md','tests/test_recovery.py','tests/test_events.py','tests/test_scheduling.py','tests/test_relay.py']),
}

def clock(seconds):
    m, s = divmod(int(seconds), 60)
    return f'{m:02}:{s:02}'


def slot(n):
    if n > MAIN:
        return 'Backup'
    return f'{clock((n-1)*WINDOW)}–{clock(n*WINDOW)}'


def words(text):
    return len(text.split())


def duration(text):
    return words(text) * 60 / WPM


def load():
    data = json.loads((ROOT / '.build/slides.json').read_text(encoding='utf-8'))
    if [d['n'] for d in data] != list(range(1, 26)) or len(EVENTS) != 7:
        raise ValueError('Expected 25 slides and 7 event datasets')
    for d in data[:MAIN]:
        if duration(d['speech']) > WINDOW:
            raise ValueError(f"Slide {d['n']} exceeds its speaking window")
    return data


def demo(source, evidence):
    """Match each quoted English passage to the timed Bash prompt or PASS record."""
    content = source.read_text(encoding='utf-8')
    headings = re.findall(r'^### (\d)\. (\d\d:\d\d)–(\d\d:\d\d) · (.+)$', content, re.M)
    scripts = re.findall(r'^> (.+)$', content, re.M)
    with (evidence / 'demo_paced_timing.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    with (evidence / 'word_timing.csv').open(encoding='utf-8-sig', newline='') as f:
        expected = list(csv.DictReader(f))
    if not len(headings) == len(scripts) == len(rows) == len(expected) == 8:
        raise ValueError('Expected eight timed stages')
    result = []
    previous = 0
    for i, ((n, start, end, label), script, row, check) in enumerate(
            zip(headings, scripts, rows, expected), 1):
        ready = float(row['prompt_or_pass_s'])
        deadline = float(row['planned_end_s'])
        seconds = duration(script)
        finish = ready + seconds
        margin = deadline - finish
        if not (int(n) == int(row['stage']) == int(check['stage']) == i
                and words(script) == int(check['words'])
                and start == clock(600 + previous) and end == clock(600 + deadline)
                and previous <= ready <= finish <= deadline
                and abs(float(check['estimated_last_word_s']) - finish) < .001):
            raise ValueError(f'Recheck demo stage {i} against the current script')
        result.append(dict(window=f'{start}–{end}', label=label, script=script, count=words(script),
                           seconds=seconds, ready=ready, finish=finish, margin=margin))
        previous = deadline
    if previous != 240:
        raise ValueError('The demo needs a four-minute plan')
    return result


def links(n):
    names = DETAILS[n][1]
    for name in names:
        if not (ROOT/name).is_file():
            raise FileNotFoundError(name)
    return ' · '.join(f'[{name}]({name})' for name in names)


def table(rows):
    def row(values):
        return '| ' + ' | '.join(str(v).replace('|', r'\|').replace('\n', '<br>') for v in values) + ' |'
    return [row(rows[0]), row(['---']*len(rows[0])), *map(row, rows[1:])]


def chart(d):
    if d['kind'] == 'throughput':
        return table([['Policy','Successful jobs per virtual second'],
                      *zip(('FIFO','DRR','ISO'), (f'{v:.3f}' for v in d['values']))])
    if d['kind'] == 'recovery':
        return table([['Case','Median duration in seconds'],
                      *zip((r[0] for r in d['body'][1:]), (f'{v:.3f}' for v in d['durations']))])
    if d['kind'] == 'load':
        series = [*d['queue'], *d['active'], *d['counts']]
        if len(series) != 9 or any(len(s) != 96 for s in series):
            raise ValueError('Expected 96 five-second windows in all nine series')
        return table([['Time (s)', 'FIFO queue', 'DRR queue', 'ISO queue',
                       'FIFO active', 'DRR active', 'ISO active', 'FIFO samples','DRR samples','ISO samples'],
                      *[[5*i, *vals] for i, vals in enumerate(zip(*series))]])
    return []


def source_map(data, private=False):
    lines = ['# AgentRT · evidence by slide', '',
             'The order covers 12 main slides and 13 backups. Compare the slide text, table cells and '
             'chart observations below against the listed source fields. Slide numbers and axis ticks are '
             'navigation and scale marks. The implementation and units are in `defence/slides.py` and '
             '`defence/build.mjs`. The English script is in `defence/notes.json`.', '',
             'The simulator study uses `results/verified/` on macOS, with separate historical Windows and Linux '
             'minimum sample counts on slide 10. The real-model archives and CI runs are independent. '
             'The PR evidence covers `57499ee`. Later local changes are identified on slide 24. '
             'All paths start at the repository root. Slide 12 uses the course rubric supplied by the instructor.']
    for d in data:
        n = d['n']
        lines.extend(['', f"## {n:02} · {d['title']}", '', d['sub'], '', DETAILS[n][0]])
        if d['body']:
            lines.append('')
            if d['kind'] in ('rows', 'cover'):
                lines.extend(f'- **{a}**  {b.replace(chr(10), " · ")}' for a,b in d['body'])
            else:
                lines.extend(table(d['body']))
        if d['footer']:
            lines.extend(['', d['footer']])
        points = chart(d)
        if points:
            lines.extend(['', '**Plotted observations**', '', *points])
        lines.extend(['', '**Evidence**', '', *['- '+v for v in d['refs']], ''])
        if private:
            lines.append(' · '.join('`'+p+'`' for p in DETAILS[n][1]))
        else:
            lines.append(links(n))
    return '\n'.join(lines)+'\n'


def notes(data, steps):
    total = sum(words(d['speech']) for d in data[:MAIN])
    demo_words = sum(step['count'] for step in steps)
    lines = ['# AgentRT · speaker notes', '',
             f'The first 12 slides contain {total:,} spoken words. At 130 words per minute the script takes '
             f'{total*60/WPM:.1f} seconds. The 600-second plan leaves {600-total*60/WPM:.1f} seconds for pauses. '
             'Only the English paragraphs count toward the estimate. Slide titles and references are silent. '
             'Each whitespace-separated token counts as one word. The timings are estimates.', '',
             'Keep 10:00–14:00 for the live demo and 14:00–15:00 for transitions. Use slides 13–25 only for questions. '
             'See [the evidence index](slide_source_map.md) for all figures.']
    for d in data:
        n = d['n']
        if n == 13:
            lines.extend(['', '## 10:00–14:00 · Live demonstration', '',
                          f'The [demo script](demo_script.md) contains {demo_words} spoken words in eight passages. '
                          f'At {WPM} words per minute that is {demo_words*60/WPM:.1f} seconds of speech. '
                          'The [paced Bash test](demo/rehearsal/README.md) measured the terminal output and pauses. '
                          'For the estimate, start each passage when the result appears.', '',
                          *table([['Window','Stage','Words','Speech (s)','Margin (s)'],
                                  *[[s['window'],s['label'],s['count'],f"{s['seconds']:.1f}",f"{s['margin']:.1f}"] for s in steps]]),
                          '', '## 14:00–15:00 · Reserve', '',
                          'Leave this minute for switching windows, slower commands and closing remarks. '
                          'If a live step fails, identify any recording before showing it.', '', '## Backup slides'])
        lines.extend(['', f"## {n:02} · {d['title']}", '', d['speech'], '',
                      f"**{slot(n)}** · {words(d['speech'])} words · {duration(d['speech']):.1f} s at 130 wpm",
                      '', 'Evidence · '+links(n)])
    return '\n'.join(lines)+'\n'


def main():
    data = load()
    steps = demo(ROOT/'demo_script.md', ROOT/'demo/rehearsal')
    for path, body in [('speaker_notes.md',notes(data,steps)),('slide_source_map.md',source_map(data))]:
        (ROOT/path).write_text(body, encoding='utf-8')
        print(path, 'covers', len(data), 'slides')


if __name__ == '__main__':
    main()
