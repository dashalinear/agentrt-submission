"""Generate offline responsive tables and vector charts. No external resources."""
import csv,json,sys
from pathlib import Path
from collections import defaultdict
path=Path(sys.argv[1])
def read(d,name):
 with (d/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def f(r,k,nd=2):return f'{float(r[k]):.{nd}f}'.replace('.',',')
def name(r):return ' · '.join([r['tenant'],r['job_class']])
def k(r):return r['policy'],r['tenant'],r['job_class']
def td(*cols):return '<tr>'+''.join('<td>'+str(s)+'</td>' for s in cols)+'</tr>'
def table(headers):return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+v+'</th>' for v in headers.split('|'))+'</tr></thead><tbody>'
end='</tbody></table></div>'
def spark(rows,col,ceil,color):
 tr=['<svg role="img" aria-label="Динамика от 0 до 480 виртуальных секунд" viewBox="0 0 360 52"><rect x="112.5" y="0" width="67.5" height="50" fill="#fae6ca"/><path d="M0 49 H360" stroke="#93a8b7"/>']
 if rows:
  tr.append('<polyline fill="none" stroke="'+color+'" stroke-width="1.25" points="'+' '.join(f"{float(r['t_v'])*.75:.1f},{49-float(r[col])*45/ceil:.1f}" for r in rows if float(r['t_v'])<480)+'"/>')
 return ''.join(tr)+'</svg>'
def bar(r):
 x,y,z=[float(r[a]) for a in ('p50_v','p95_v','max_v')]
 return f'<svg role="img" aria-label="Ожидание на шкале от 0 до 210 секунд" viewBox="0 0 212 17"><path stroke="#bbd0db" d="M1 8 H211"/><path stroke="#118477" stroke-width="5" d="M{x+1} 8 H{y+1}"/><circle cx="{x+1}" cy="8" r="3" fill="#183554"/><circle cx="{y+1}" cy="8" r="3" fill="#118477"/><path stroke="#b04628" stroke-width="2" d="M{z+1} 2v12"/></svg>'
def ecdf(rows):
 points=['M0 85']
 for a in rows:
  x=float(a['wait_v'])*2
  y=85-80*float(a['ecdf'])
  points.append(f'H{x:.3f}V{y:.3f}')
 points.append('H420')
 return '<svg role="img" aria-label="Эмпирическая функция распределения времени ожидания" viewBox="0 0 425 90"><path d="M0 5H420 M0 45H420 M0 85H420 M200 5V85 M400 5V85" stroke="#bfd3da"/><path d="M0 9H420" stroke="#cb7426" stroke-dasharray="4 2"/><path fill="none" stroke="#0f716e" stroke-width="1.7" d="'+''.join(points)+'"/></svg>'
text=['''<!DOCTYPE html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>AgentRT · Сверка Part 3</title>
<style>body{font:16px/1.53 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;background:#f4f6f7;color:#152f45;margin:0}main{max-width:1280px;margin:auto;padding:28px 4vw}header{background:#12304a;color:white;padding:25px 4vw}header div{max-width:1280px;margin:auto}h1{font-size:clamp(28px,4vw,48px);line-height:1.13;margin:15px 0}h2{font-size:25px;line-height:1.2}h3{margin:27px 0 6px}p{max-width:930px}small{color:#afdedb;letter-spacing:1.7px;font-weight:650}a{color:#125f70}nav{display:flex;flex-wrap:wrap;gap:14px}nav a{font-weight:bold}section{margin:26px 0;background:#fff;padding:22px;border-top:4px solid #148477}details{margin-top:14px;border:1px solid #d6e1e4}summary{cursor:pointer;background:#e8f1f3;padding:11px 16px;font-weight:650}details p{padding:0 12px}.scroll{overflow-x:auto}table{font-size:14px;width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}td,th{white-space:nowrap;border-bottom:1px solid #dee5e9;padding:7px 10px;text-align:right}td:first-child,th:first-child{text-align:left}th{background:#183953;color:white;font-size:13px;font-weight:550}tr:hover{background:#f1f7f8}tr:nth-child(6n+1) td{border-top:2px solid #9db8c6}strong{color:#086756}svg{display:block;width:100%;min-width:135px}em{color:#9e3f17;font-style:normal}.plot td:nth-child(3),.plot td:nth-child(4){width:35%;min-width:200px}mark{background:#fae6ca;padding:1px 5px}code{font-size:.92em}footer{margin-bottom:25px} @media print{section{padding:0}table{font-size:8pt}td,th{padding:3px}tr{break-inside:avoid}nav{display:none}}</style>
<header><div><small>AGENTRT &nbsp; / &nbsp; PART 3 &nbsp; / &nbsp; НАГРУЗКА</small><h1>Кому помогает DRR</h1><p>Симулятор · 3 пользователя · 2 класса · seeds 11–15 · одна строка ожидания на успешную job. Все времена в виртуальных секундах. Одна виртуальная секунда равна 0,1 реальной.</p></div></header><main>''']
sets=[('current','macOS · текущая версия'),('current_approval','macOS · с approval'),
      ('windows','Windows · архив'),('linux','Linux · архив'),('approval','Windows · архив с approval')]
sets=[(lab,title) for lab,title in sets if (path/lab/'checks.json').exists()]
text.append('<nav>'+''.join(f'<a href="#{lab}">{title}</a>' for lab,title in sets)+'</nav>')
text.append('''<h2>Проверка состава выборки</h2><p>Сравнение всех успешных job и пересечения успешных заявок отвечает на разные вопросы. Для второй оценки раскройте раздел «Одинаковые успешные заявки».</p><p>В каждой группе p50, p95 и максимум рассчитаны по <code>wait_total_v</code> при <code>state=SUCCEEDED</code>. Столбец для принятых сохраняет определение прежнего отчёта, включая истечения. Медианы и квантили вычислены по наблюдениям с линейной интерполяцией. Отклонённые на входе заявки в расчёт ожидания не входят. Символ <em>†</em> отмечает N &lt; 100 как предупреждение о малой выборке. Это условная отметка, порога в задании нет.</p>''')
for lab,title in sets:
 d=path/lab;meta=json.loads((d/'checks.json').read_text());g=read(d,'groups');s=read(d,'by_seed')
 by=defaultdict(list)
 for r in read(d,'timeseries'):by[k(r),r['seed']].append(r)
 text.append(f'<section id="{lab}"><h2>{title}</h2><p>Python {meta["environment"]["python"]} · SQLite {meta["environment"]["sqlite"]} · проверено прогонов {meta["seed_trace_checks"]}. Разные среды не объединены.</p>')
 text.append(table('Политика|Принято|Успешно|Отказы|Истекло|job/с|Burst, job/с|Слоты в burst|Работа heavy / light1 / light2, %'))
 for r in read(d,'policies'):
  text.append(td(r['policy'],r['admitted'],r['succeeded'],r['rejected'],r['expired'],f(r,'jobs_per_v_s',3),f(r,'burst_jobs_per_v_s',3),f(r,'util_pct',1)+'%',' / '.join(f(r,'share_'+u+'_pct',1) for u in ['heavy','light1','light2'])))
 text.append(end+'<h3>Ожидание успешных задач</h3><p>Шкала графика от 0 до 210 с. Синяя точка обозначает медиану, зелёная — p95, рыжая черта — максимум. В квадратных скобках приведён ориентировочный 95% интервал для p95 по пяти seeds.</p>')
 text.append(table('Пользователь · класс|Политика|p50, с|p95, с (N)|95% интервал, с|max, с|0 — 210 с|Принятые, p95, с (N)'))
 for r in g:
  text.append(td(name(r),r['policy'],f(r,'p50_v',3),f"<strong>{f(r,'p95_v')}</strong> ({r['N_wait']})",f"[{f(r,'boot_lo_v')} – {f(r,'boot_hi_v')}]",f(r,'max_v'),bar(r),f"{f(r,'admitted_p95_v')} ({r['N_admitted']})"))
 text.append(end+'<details><summary>Распределения времени ожидания по всем успешным job</summary><p>По горизонтали 0–210 виртуальных секунд. Вертикальные линии соответствуют 100 и 200 с. По вертикали доля завершивших ожидание к этому времени от 0 до 100%, средняя линия соответствует 50%, пунктир показывает 95%. Чем левее линия доходит до пунктира, тем короче хвост ожидания.</p>'+table('Пользователь · класс|Политика|N успешных|Время ожидания, с → доля job'))
 curves=defaultdict(list)
 for r in read(d,'ecdf'):curves[k(r)].append(r)
 for r in g:
  curve=curves[k(r)]
  assert len(curve)==int(r['N_wait']) and curve[-1]['ecdf']=='1.0'
  text.append(td(name(r),r['policy'],r['N_wait'],ecdf(curve)))
 text.append(end+'</details>')
 text.append('<h3>Ресурсы и потери по каждой группе</h3><p>Возраст job отсчитывается от создания до последнего выхода из очереди, включая выполненную ранее работу. Пик очереди отсчитывается на временной сетке эксперимента. Пик активных шагов вычислен по всем интервалам. Доли выражены в процентах от длительности успешных шагов всех групп внутри одного окна политики, включая шаги впоследствии истёкших задач.</p>')
 text.append(table('Пользователь · класс|Политика|Возраст, с|job/с|Пик очереди*|Пик шагов|Отказ|Истекло|Работа, %|Burst, %'))
 for r in g:text.append(td(name(r),r['policy'],f(r,'oldest_job_exit_v',4),f(r,'jobs_per_v_s',4),r['max_queue_sampled'],r['peak_active'],r['rejected'],r['expired'],f(r,'work_full_ok_pct'),f(r,'work_burst_ok_pct')))
 text.append(end+'<details><summary>Разброс p95 по каждому seed и собственное N каждой группы</summary>'+table('Пользователь · класс|Политика|'+'|'.join(f'{a} · p95, с (N)' for a in meta['seeds'])))
 for r in g:
  seq=[a for a in s if k(a)==k(r)]
  text.append(td(name(r),r['policy'],*[f"{f(a,'p95_v')} ({a['N_wait']})"+('<em>†</em>' if int(a['N_wait'])<100 else '') for a in seq]))
 text.append(end+'</details>')
 if (d/'matched.csv').exists():
  text.append('<details><summary>Одинаковые успешные заявки в двух политиках</summary><p>Совпадение по seed, времени прихода, tenant, классу, приоритету и фазе. После отбора остаются только успехи обеих политик.</p>'+table('Пользователь · класс|Сравнение с FIFO|FIFO p50, с|Другая p50, с|FIFO p95, с (N)|Другая p95, с (N)'))
  for r in read(d,'matched'):text.append(td(name(r),r['policy_vs_fifo'],f(r,'matched_fifo_p50_v',3),f(r,'matched_other_p50_v',3),f"{f(r,'matched_fifo_p95_v')} ({r['matched_N_fifo']})",f"{f(r,'matched_other_p95_v')} ({r['matched_N_other']})"))
  text.append(end+'</details>')
 text.append(f'<p>* Сверка сумм по классам с рядами по пользователям на {meta["tenant_sample_cells"]} точках дала {meta["mismatched_queue_cells"]} расхождений очереди и {meta["mismatched_active_cells"]} расхождений числа активных шагов. В macOS классы записаны напрямую. В архиве ряды восстановлены по интервалам, точность ограничена округлением и backoff.</p>')
 for seed in meta['seeds']:
  text.append(f'<details class="plot"><summary>Seed {seed} · очередь и активные шаги в течение эксперимента</summary><p>Ось X от 0 до 480 виртуальных секунд. <mark>Перегрузка 150–240 с</mark>. По вертикали общие шкалы для сравнения групп. Показаны снимки до окончания фазы восстановления, без дополнительного времени на завершение.</p>'+table('Пользователь · класс|Политика|Очередь 0–150 job|Выполнение 0–6 шагов'))
  for r in g:
   a=by[k(r),str(seed)];assert a
   text.append(td(name(r),r['policy'],spark(a,'queued',150,'#12548b'),spark(a,'active',6,'#108476')))
  text.append(end+'</details>')
 text.append('</section>')
text.append('''<footer><h2>Что можно заключить</h2><p>FIFO и DRR получают один и тот же поток на каждом seed. В DRR меняется и порядок по приоритету. DRR ISO дополнительно ограничивает одного tenant тремя слотами и 100 местами при создании. 33,3% — ориентир равных весов только при одновременном спросе. Спрос лёгких пользователей меньше. Приоритизация и aging не обещают завершения до deadline.</p><p>В основных прогонах Windows при DRR хвост ожидания у лёгких пользователей сократился. У heavy / long он увеличивается. Меньшее ожидание у одних групп оплачено ухудшением для других. Поддержка изоляции в DRR ISO также оставляет слоты свободными при недостаточном спросе других tenants.</p><p>Интервалы получены повторной выборкой пяти целых seeds с возвращением. Перебраны 3 125 вариантов. Они показывают чувствительность к этим пяти историям, без гарантий для новых нагрузок. Источники — <a href="https://github.com/dashalinear/agentrt-submission/tree/43fdfc0a67611ad653499a949ce4e925713354e1/results">results/</a> и results/verified/. Методы — experiments/part3_audit.py, таблицы — results/tables/.</p></footer></main></html>''')
Path(sys.argv[2]).write_text(''.join(text),encoding='utf-8')
