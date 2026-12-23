"""Generate offline responsive tables and vector charts. No external resources."""
import csv,json,sys
from pathlib import Path
from collections import defaultdict
path=Path(sys.argv[1])
def read(d,name):
 with (d/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def f(r,k,nd=2):return f'{float(r[k]):.{nd}f}'
def name(r):return ' · '.join([r['tenant'],r['job_class']])
def k(r):return r['policy'],r['tenant'],r['job_class']
def td(*cols):return '<tr>'+''.join('<td>'+str(s)+'</td>' for s in cols)+'</tr>'
def table(headers):return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+v+'</th>' for v in headers.split('|'))+'</tr></thead><tbody>'
end='</tbody></table></div>'
def spark(rows,col,ceil,color):
 tr=['<svg role="img" aria-label="Time series from 0 to 480 virtual seconds" viewBox="0 0 360 52"><rect x="112.5" y="0" width="67.5" height="50" fill="#fae6ca"/><path d="M0 49 H360" stroke="#93a8b7"/>']
 if rows:
  tr.append('<polyline fill="none" stroke="'+color+'" stroke-width="1.25" points="'+' '.join(f"{float(r['t_v'])*.75:.1f},{49-float(r[col])*45/ceil:.1f}" for r in rows if float(r['t_v'])<480)+'"/>')
 return ''.join(tr)+'</svg>'
def bar(r):
 x,y,z=[float(r[a]) for a in ('p50_v','p95_v','max_v')]
 return f'<svg role="img" aria-label="Waits from 0 to 210 seconds" viewBox="0 0 212 17"><path stroke="#bbd0db" d="M1 8 H211"/><path stroke="#118477" stroke-width="5" d="M{x+1} 8 H{y+1}"/><circle cx="{x+1}" cy="8" r="3" fill="#183554"/><circle cx="{y+1}" cy="8" r="3" fill="#118477"/><path stroke="#b04628" stroke-width="2" d="M{z+1} 2v12"/></svg>'
def ecdf(rows):
 points=['M0 85']
 for a in rows:
  x=float(a['wait_v'])*2
  y=85-80*float(a['ecdf'])
  points.append(f'H{x:.3f}V{y:.3f}')
 points.append('H420')
 return '<svg role="img" aria-label="Empirical cumulative distribution of wait times" viewBox="0 0 425 90"><path d="M0 5H420 M0 45H420 M0 85H420 M200 5V85 M400 5V85" stroke="#bfd3da"/><path d="M0 9H420" stroke="#cb7426" stroke-dasharray="4 2"/><path fill="none" stroke="#0f716e" stroke-width="1.7" d="'+''.join(points)+'"/></svg>'
text=['''<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>AgentRT · Part 3 results</title>
<style>body{font:16px/1.53 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;background:#f4f6f7;color:#152f45;margin:0}main{max-width:1280px;margin:auto;padding:28px 4vw}header{background:#12304a;color:white;padding:25px 4vw}header div{max-width:1280px;margin:auto}h1{font-size:clamp(28px,4vw,48px);line-height:1.13;margin:15px 0}h2{font-size:25px;line-height:1.2}h3{margin:27px 0 6px}p{max-width:930px}small{color:#afdedb;letter-spacing:1.7px;font-weight:650}a{color:#125f70}nav{display:flex;flex-wrap:wrap;gap:14px}nav a{font-weight:bold}section{margin:26px 0;background:#fff;padding:22px;border-top:4px solid #148477}details{margin-top:14px;border:1px solid #d6e1e4}summary{cursor:pointer;background:#e8f1f3;padding:11px 16px;font-weight:650}details p{padding:0 12px}.scroll{overflow-x:auto}table{font-size:14px;width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}td,th{white-space:nowrap;border-bottom:1px solid #dee5e9;padding:7px 10px;text-align:right}td:first-child,th:first-child{text-align:left}th{background:#183953;color:white;font-size:13px;font-weight:550}tr:hover{background:#f1f7f8}tr:nth-child(6n+1) td{border-top:2px solid #9db8c6}strong{color:#086756}svg{display:block;width:100%;min-width:135px}em{color:#9e3f17;font-style:normal}.plot td:nth-child(3),.plot td:nth-child(4){width:35%;min-width:200px}mark{background:#fae6ca;padding:1px 5px}code{font-size:.92em}footer{margin-bottom:25px} @media print{section{padding:0}table{font-size:8pt}td,th{padding:3px}tr{break-inside:avoid}nav{display:none}}</style>
<header><div><small>AGENTRT &nbsp; / &nbsp; PART 3 &nbsp; / &nbsp; LOAD TEST</small><h1>Who benefits from DRR?</h1><p>Simulator · 3 tenants · 2 job classes · seeds 11–15 · one wait per successful job. All times are in virtual seconds. One virtual second spans 0.1 wall-clock seconds.</p></div></header><main>''']
sets=[('current','macOS · current'),('current_approval','macOS · with approval'),
      ('windows','Windows · archive'),('linux','Linux · archive'),('approval','Windows · archive with approval')]
sets=[(lab,title) for lab,title in sets if (path/lab/'checks.json').exists()]
text.append('<nav>'+''.join(f'<a href="#{lab}">{title}</a>' for lab,title in sets)+'</nav>')
text.append('''<h2>Which jobs count?</h2><p>Each policy finishes a different set of jobs. Expand “Jobs completed under both policies” to compare the same successful arrivals.</p><p>Each group uses <code>wait_total_v</code> for jobs with <code>state=SUCCEEDED</code> to compute the median, p95 and maximum. The admitted column includes timeouts to reproduce the original analysis. Quantiles use linear interpolation on individual observations. Rejected arrivals have no wait. A <em>†</em> flags N &lt; 100 because a few jobs can shift the tail. This is a reporting convention. The assignment sets no numerical cutoff.</p>''')
for lab,title in sets:
 d=path/lab;meta=json.loads((d/'checks.json').read_text());g=read(d,'groups');s=read(d,'by_seed')
 by=defaultdict(list)
 for r in read(d,'timeseries'):by[k(r),r['seed']].append(r)
 text.append(f'<section id="{lab}"><h2>{title}</h2><p>Python {meta["environment"]["python"]} · SQLite {meta["environment"]["sqlite"]} · {meta["seed_trace_checks"]} runs checked. Each environment is reported separately.</p>')
 text.append(table('Policy|Admitted|Succeeded|Rejected|Expired|Jobs/s|Burst jobs/s|Busy slots in burst|Work share by tenant, % (heavy / light1 / light2)'))
 for r in read(d,'policies'):
  text.append(td(r['policy'],r['admitted'],r['succeeded'],r['rejected'],r['expired'],f(r,'jobs_per_v_s',3),f(r,'burst_jobs_per_v_s',3),f(r,'util_pct',1)+'%',' / '.join(f(r,'share_'+u+'_pct',1) for u in ['heavy','light1','light2'])))
 text.append(end+'<h3>How long successful jobs waited</h3><p>The scale runs from 0 to 210 s. Blue marks the median, green the p95 and orange the maximum. Brackets show an exploratory 95% interval for p95 across five seeds.</p>')
 text.append(table('Tenant · class|Policy|p50, s|p95, s (N)|95% interval, s|Max, s|0 – 210 s|Admitted p95, s (N)'))
 for r in g:
  text.append(td(name(r),r['policy'],f(r,'p50_v',3),f"<strong>{f(r,'p95_v')}</strong> ({r['N_wait']})",f"[{f(r,'boot_lo_v')} – {f(r,'boot_hi_v')}]",f(r,'max_v'),bar(r),f"{f(r,'admitted_p95_v')} ({r['N_admitted']})"))
 text.append(end+'<details><summary>Wait distributions for successful jobs</summary><p>The horizontal axis spans 0–210 virtual seconds. Vertical grid lines mark 100 and 200 s. The vertical axis shows the fraction of jobs that waited at most that long, from 0 to 100%. The middle line is 50% and the dashed line is 95%. A curve that reaches the dashed line further left has a shorter tail.</p>'+table('Tenant · class|Policy|Successful N|Wait, s → fraction of jobs'))
 curves=defaultdict(list)
 for r in read(d,'ecdf'):curves[k(r)].append(r)
 for r in g:
  curve=curves[k(r)]
  assert len(curve)==int(r['N_wait']) and curve[-1]['ecdf']=='1.0'
  text.append(td(name(r),r['policy'],r['N_wait'],ecdf(curve)))
 text.append(end+'</details>')
 text.append('<h3>Resources and losses by group</h3><p>Age starts at job creation and includes previous work up to the last queue exit. Peak queue length uses periodic samples. Peak active steps uses all execution intervals. Work shares divide time spent on successful steps by the total time spent on successful steps across groups in the same window and policy. A job that later expires can still contribute steps.</p>')
 text.append(table('Tenant · class|Policy|Oldest age, s|Jobs/s|Peak queue*|Peak steps|Rejected|Expired|Work, %|Burst, %'))
 for r in g:text.append(td(name(r),r['policy'],f(r,'oldest_job_exit_v',4),f(r,'jobs_per_v_s',4),r['max_queue_sampled'],r['peak_active'],r['rejected'],r['expired'],f(r,'work_full_ok_pct'),f(r,'work_burst_ok_pct')))
 text.append(end+'<details><summary>Variation in p95 by seed with sample counts for each group</summary>'+table('Tenant · class|Policy|'+'|'.join(f'{a} · p95, s (N)' for a in meta['seeds'])))
 for r in g:
  seq=[a for a in s if k(a)==k(r)]
  text.append(td(name(r),r['policy'],*[f"{f(a,'p95_v')} ({a['N_wait']})"+('<em>†</em>' if int(a['N_wait'])<100 else '') for a in seq]))
 text.append(end+'</details>')
 if (d/'matched.csv').exists():
  text.append('<details><summary>Jobs completed under both policies</summary><p>Match arrivals by seed, arrival time, tenant, class, priority and phase. Include only jobs that succeeded under both policies.</p>'+table('Tenant · class|Compared with FIFO|FIFO p50, s|Other p50, s|FIFO p95, s (N)|Other p95, s (N)'))
  for r in read(d,'matched'):text.append(td(name(r),r['policy_vs_fifo'],f(r,'matched_fifo_p50_v',3),f(r,'matched_other_p50_v',3),f"{f(r,'matched_fifo_p95_v')} ({r['matched_N_fifo']})",f"{f(r,'matched_other_p95_v')} ({r['matched_N_other']})"))
  text.append(end+'</details>')
 text.append(f'<p>* Across {meta["tenant_sample_cells"]} tenant samples, the sums across classes differed from tenant totals in {meta["mismatched_queue_cells"]} queue samples and {meta["mismatched_active_cells"]} active-step samples. The macOS runs recorded classes directly. Rounding and backoff limit the accuracy of series reconstructed from archived intervals.</p>')
 for seed in meta['seeds']:
  text.append(f'<details class="plot"><summary>Seed {seed} · queues and active steps over time</summary><p>The horizontal axis spans 0–480 virtual seconds. <mark>Burst at 150–240 s</mark>. All groups use the same vertical scales. Sampling stops at the end of recovery and excludes any additional drain time.</p>'+table('Tenant · class|Policy|Queue, 0–150 jobs|Active steps, 0–6'))
  for r in g:
   a=by[k(r),str(seed)];assert a
   text.append(td(name(r),r['policy'],spark(a,'queued',150,'#12548b'),spark(a,'active',6,'#108476')))
  text.append(end+'</details>')
 text.append('</section>')
text.append('''<footer><h2>How to read the comparison</h2><p>FIFO and DRR receive identical arrivals for each seed. DRR also changes the ordering by priority. DRR ISO adds limits of three slots and 100 admission reservations per tenant. A one-third work share is an equal-weight reference under simultaneous demand. The light tenants offer less work. Priorities and aging cannot guarantee completion before the deadline.</p><p>In the archived Windows comparison, DRR cut long waits for light tenants and raised the tail for heavy long jobs. DRR ISO can leave slots idle when other tenants have little work.</p><p>The intervals resample all five seeds as blocks with replacement over 3,125 ordered draws. They describe sensitivity to the observed traces and cannot predict new workloads. See <a href="../results/verified/">current observations</a>, <a href="../results/">historical results</a>, <a href="../experiments/part3_audit.py">calculations</a> and <a href="../results/tables/">derived tables</a>.</p></footer></main></html>''')
Path(sys.argv[2]).write_text(''.join(text),encoding='utf-8')
