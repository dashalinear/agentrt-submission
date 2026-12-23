"""Generate all report figures from the selected workload. No network or interactive backend."""
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
from functools import lru_cache
import csv
from experiments.defence_pdf import BASE, NAVY, TEAL, MUTED, fonts

ORANGE = '#B14C2B'
PAL = {'fifo': '#425A86', 'drr': TEAL, 'drr_iso': ORANGE}
LABELS = {'fifo': 'FIFO', 'drr': 'DRR', 'drr_iso': 'DRR ISO'}
OUT = BASE/'charts'
W = 1600


@lru_cache(maxsize=32)
def face(size, bold=False):
    return ImageFont.truetype(fonts()[int(bold)], size)


def chart(h, name):
    im = Image.new('RGB',(W,h),'white')
    d = ImageDraw.Draw(im)
    d.text((12,8),name,fill=NAVY,font=face(38,True))
    return im,d


def save(im, name):
    im.save(OUT/name,optimize=True)


def series(data, seed=11):
    im,d = chart(830, f'Queue and active steps by policy, seed {seed}')
    for i,(p,c) in enumerate(PAL.items()):
        x=820+245*i
        d.line((x,33,x+50,33),fill=c,width=6)
        d.text((x+65,32),LABELS[p],font=face(27,True),anchor='lm',fill=c)
    for k,(field,title,top,limit,unit) in enumerate([
        ('queued_total','Ready jobs',136,150,30),('active_total','Active steps',491,6,2)]):
        X=lambda x:110+x*(1440/480)
        Y=lambda v:top+224-v*(224/limit)
        d.text((12,top-55),title,fill=MUTED,font=face(29,True))
        d.rectangle((X(150),top,X(240),Y(0)),fill='#FFF0D7')
        for v in range(0,limit+1,unit):
            d.line((X(0),Y(v),X(480),Y(v)),fill='#C4D4DC',width=2)
            d.text((92,Y(v)),str(v),anchor='rm',fill=MUTED,font=face(24))
        for v in (0,60,120,150,180,240,300,360,420,480):
            d.text((X(v),Y(0)+26),str(v),anchor='mm',fill=MUTED,font=face(23))
        for p,c in PAL.items():
            samples=[r for r in data if r['policy']==p and int(r['seed'])==seed and float(r['t_v'])<480]
            buckets=[[] for _ in range(96)]
            for r in samples:
                buckets[int(float(r['t_v'])/5)].append(int(r[field]))
            dots=[(X(i*5+2.5),Y(sum(a)/len(a))) for i,a in enumerate(buckets) if a]
            d.line(dots,fill=c,width=5)
    d.text((832,796),'Virtual seconds. Mean per 5 s window. Shading indicates overload (150–240 s).',
           font=face(26),anchor='mm',fill=MUTED)
    save(im,'queue_and_active.png')


def waits(rows):
    im,d=chart(965,'Successful jobs by tenant and class')
    d.text((14,76),'Total ready wait, virtual seconds',font=face(29),fill=MUTED)
    d.text((1560,78),'p95 (N)',font=face(29,True),fill=NAVY,anchor='ra')
    x=lambda a:384+4.83*a
    for v in range(0,201,40):
        d.line((x(v),149,x(v),938),fill='#CED9E1',width=2)
        d.text((x(v),126),str(v),font=face(24),fill=MUTED,anchor='mm')
    for j,u in enumerate(['heavy','light1','light2']):
        for k,cl in enumerate(['short','long']):
            y=168+(j*2+k)*132
            d.text((12,y+36),f'{u} / {cl}',font=face(25,True),fill=NAVY,anchor='lm')
            for i,(policy,c) in enumerate(PAL.items()):
                r=next(r for r in rows if (r['tenant'],r['job_class'],r['policy'])==(u,cl,policy))
                v=float(r['p95_v'])
                yy=y+36*i
                d.text((363,yy),LABELS[policy],font=face(23,True),fill=c,anchor='rm')
                d.line((x(0),yy,x(v),yy),fill=c,width=8)
                d.ellipse((x(v)-7,yy-7,x(v)+7,yy+7),fill=c)
                d.text((1560,yy),f"{v:.2f} ({r['N_wait']})",font=face(25),fill=NAVY,anchor='rm')
    save(im,'waits.png')


def recovery(cases):
    im,d=chart(596, 'Job duration after failure injection, seconds')
    d.text((10,74),'Median and observed range. Job duration includes restart time.',font=face(29),fill=MUTED)
    x=lambda a:485+860*a/max(c['total_max'] for c in cases)
    for i,(r,title) in enumerate(zip(cases,[
        'Baseline','S1   Between steps','S2a  During LLM, new name','S2b  During LLM, same name',
        'S3a  After publish','S3b  Lost ACK','S4   Retry limit (FAILED)'])):
        y=155+65*i
        d.text((12,y),title,font=face(28,True),fill=NAVY,anchor='lm')
        d.line((x(0),y,x(r['total_p50']),y),fill='#B7DCD6',width=12)
        d.line((x(r['total_min']),y,x(r['total_max']),y),fill=NAVY,width=5)
        m=x(r['total_p50'])
        d.ellipse((m-10,y-10,m+10,y+10),fill=ORANGE)
        d.text((1570,y),f"{r['total_p50']:.3f} (N={r['n']})",font=face(27),fill=NAVY,anchor='rm')
    save(im,'recovery.png')


def build(cases):
    def read(f):
        with f.open(encoding='utf-8-sig',newline='') as h:
            return list(csv.DictReader(h))
    recovery(cases)
    series(read(BASE/'results/verified/load_timeseries.csv'))
    waits(read(BASE/'results/tables/current/groups.csv'))


if __name__ == '__main__':
    from experiments.report_data import recovery as raw_recovery
    build(raw_recovery(str(BASE/'results/verified'))['cases'])
