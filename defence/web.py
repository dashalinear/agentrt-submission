"""Produce a self-contained HTML deck and a PDF with the same vector layout."""
from html import escape
from pathlib import Path
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
import json
import sys

ROOT=Path(__file__).resolve().parents[1]
MODEL=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'.build/slides.json'
OUT=Path(sys.argv[2]) if len(sys.argv)>2 else ROOT
slides=json.loads(MODEL.read_text(encoding="utf-8"))
fonts=[
    ('/System/Library/Fonts/Supplemental', ['Arial','Arial Bold','Georgia']),
    ('C:/Windows/Fonts', ['arial','arialbd','georgia']),
    ('/usr/share/fonts/truetype/liberation2', ['LiberationSans-Regular','LiberationSans-Bold','LiberationSerif-Regular']),
    ('/usr/share/fonts/truetype/dejavu', ['DejaVuSans','DejaVuSans-Bold','DejaVuSerif'])
]
for folder,names in fonts:
    paths=[Path(folder)/(name+'.ttf') for name in names]
    if all(p.is_file() for p in paths):
        for f,path in zip('ABS',paths):
            fm.registerFont(TTFont(f,str(path)))
        break
else:
    raise RuntimeError('Install one of the font families listed in defence/web.py.')

W,H=1600,900
bg,fg,soft,rule='#0B1420','#F8F5EC','#C1CCDA','#314456'
mint,amber,iris='#62E8C0','#FFBE70','#B0B1FF'
pdf=Canvas(str(OUT/'AgentRT_Defense_HTML.pdf'),pagesize=(W,H),invariant=True)
pdf.setTitle('AgentRT  /  Defence  /  Offline edition')
pdf.setAuthor('AgentRT')
sections=[]
series=['FIFO','DRR','ISO']
swatches=[amber,mint,iris]

def stroke(x,y,x2,y2,c=rule,t=2):
    elements.append(f'<path d="M{x:g} {y:g}L{x2:g} {y2:g}" stroke="{c}" stroke-width="{t}"/>')
    pdf.setStrokeColor(HexColor(c))
    pdf.setLineWidth(t)
    pdf.line(x,H-y,x2,H-y2)

def word(x,y,s,size=28,c=fg,face='A',align='start',maxw=None,tip=''):
    s=str(s)
    if maxw and s:
        size=min(size,maxw/fm.stringWidth(s,face,1))
    length=fm.stringWidth(s,face,size)
    assert size>=18,(d['n'],s,size)
    left=x-{'middle':.5,'end':1,'start':0}[align]*length
    assert left>=0 and left+length<=W+1 and y>=size*.7 and y<H-10,(d['n'],s,x,y,size)
    extra=f' data-tip="{escape(tip)}"' if tip else ''
    elements.append(f'<text x="{x:g}" y="{y:g}" fill="{c}" font-size="{size:.2f}" text-anchor="{align}" class="{face}" textLength="{length:.2f}" lengthAdjust="spacingAndGlyphs"{extra}>{escape(s)}</text>')
    pdf.setFont(face,size)
    pdf.setFillColor(HexColor(c))
    pdf.drawString(left,H-y,s)

def wrap(s,width,size,face):
    result=[]
    for part in str(s).split('\n'):
        ln=''
        for v in part.split():
            test=(ln+' '+v).strip()
            if ln and fm.stringWidth(test,face,size)>width:
                result.append(ln)
                ln=v
            else:
                ln=test
        result.append(ln)
    return result

def box(x,y,w,h,body,sz=28,c=fg,face='A',align='start',tip=''):
    size=sz
    while size>=18:
        lines=wrap(body,w,size,face)
        line=size*1.22
        if line*len(lines)<=h and max(fm.stringWidth(s,face,size) for s in lines)<=w:
            break
        size-=.5
    assert size>=18,(d['n'],body,sz,w,h)
    for i,ln in enumerate(lines):
        word(x+{'start':0,'end':w,'middle':w/2}[align],
             y+h/2+(i-(len(lines)-1)/2)*line+.34*size,ln,size,c,face,align,tip=tip)

def table(x,y,w,h,rows,weights,fs=27):
    n=d['n']
    widths=[w*v/sum(weights) for v in weights]
    height=h/len(rows)
    for i,row in enumerate(rows):
        yy=y+i*height
        stroke(x,yy,x+w,yy,mint if i==1 else rule,2.4 if i==1 else 1.4)
        xx=x
        for j,(cell,size) in enumerate(zip(row,widths)):
            numerical=j>0 and (n in (5,7,9,10,15,17,18,19,21,22) or (n in (12,16) and j==1))
            face='B' if j==0 or i==0 else 'A'
            color=soft if not i else (mint if not j else fg)
            if n==9 and i>0 and j:
                color=swatches[(j-1)//2] if j%2 else soft
            tip=''
            if j and i and numerical:
                tip=f'{row[0]} · {rows[0][j]} · {cell}'
                if n in [9,17,18,19] and '(' in str(cell):
                    tip=tip.replace('(', '(N=')
                elif n==7:
                    tip+=f" · N={str(row[2]).split('(')[-1].strip(')')}"
                elif n in (5,15,22):
                    tip+=' · N='+('3' if n==22 else '10')
            gap=26 if n in (12,16) and j==2 else 6
            box(xx+gap,yy+3,size-6-gap,height-6,cell,fs if i else min(fs,24),color,face,
                'end' if numerical else 'start',tip)
            xx+=size
    stroke(x,y+h,x+w,y+h)

def cover():
    word(72,293,'AgentRT',167,fg,'S',maxw=625)
    box(78,339,590,195,d['sub'],47,mint,'S')
    for i,(name,obs) in enumerate(d['body']):
        y=146+i*208
        stroke(766,y,1528,y)
        word(768,y+52,f'0{i+1}',26,amber,'B')
        word(854,y+52,name,34,mint,'B')
        box(854,y+75,672,124,obs,32)
    word(79,752,'Long-running systems',24,soft,'B')

def columns():
    for i,(name,obs) in enumerate(d['body']):
        x=72+i*498
        stroke(x,277,x+455,277)
        word(x,335,f'0{i+1}',32,amber,'S')
        word(x,422,name,43,mint,'S',maxw=454)
        lines=wrap(obs,456,30,'A')
        if '\n' in obs:
            lines=obs.splitlines()
        for k,line in enumerate(lines):
            word(x,490+k*40,line,30,fg,'A',maxw=455)

def diagrams():
    for x,label in [(72,'Execution and storage'),(820,'Job states')]:
        word(x,296,label,34,mint,'B')
        stroke(x,326,x+690,326)
    for x,rows in [
        (72,[('HTTP API or CLI','→','Store'),('Worker and relay','↔','Store'),
             ('Store','↔','SQLite WAL'),('Worker and relay','→','LLM and tools'),
             ('Worker and relay','→','Test publisher')]),
        (820,[('QUEUED','↔','RUNNING'),('RUNNING','→','WAITING_EVENT'),
              ('WAITING_EVENT','→','QUEUED')])]:
        for i,(src,arrow,dst) in enumerate(rows):
            y=381+i*76
            word(x,y,src,30,fg,'A',maxw=281)
            word(x+315,y,arrow,40,amber,'B','middle')
            word(x+379,y,dst,30,fg,'A',maxw=301)
    word(820,614,'Terminal states',28,mint,'B')
    word(820,682,'SUCCEEDED, FAILED, CANCELLED, TIMED_OUT',27,fg,'B',maxw=682)

def barplot(names,vs,title,cap,n):
    x=829
    word(x,285,title,30,mint,'B',maxw=680)
    word(x,327,n,23,soft)
    origin=x+100
    for j in range(5):
        xp=origin+j*119
        stroke(xp,360,xp,667)
        word(xp,710,f'{cap*j/4:g}',23,soft,'A','middle')
    for j,(item,v) in enumerate(zip(names,vs)):
        y=360+302*(.5+j)/len(vs)
        xp=origin+v/cap*476
        word(x,y+8,item,24,fg,'B')
        stroke(origin,y,xp,y,swatches[j] if len(vs)==3 else mint,16)
        word(xp+18,y+8,f'{v:.3f}',24,fg,'B')
        tip=escape(f'{item} · {title} · {v:.3f} · {n}')
        elements.append(f'<rect x="{x}" y="{y-20}" width="695" height="40" fill="transparent" data-tip="{tip}"/>')

def timeplot(key,x,name,cap,tick):
    word(x,297,name,34,fg,'S')
    a=x+58
    w=621
    y0=639
    for j in range(0,cap+1,tick):
        y=y0-j/cap*304
        stroke(a,y,a+w,y,rule,1.3)
        word(x+45,y+7,j,22,soft,'A','end')
    for j in [0,90,150,240,330,420,480]:
        z=a+w*j/480
        if j in (150,240):
            stroke(z,y0-304,z,y0,amber,1.5)
        word(z,y0+35,j,22,soft,'A','middle')
    word(a+w/2,720,'Virtual seconds',23,soft,'B','middle')
    for values,colour in zip(d[key],swatches):
        for i in range(len(values)-1):
            stroke(a+i*w/96,y0-values[i]/cap*304,a+(i+1)*w/96,y0-values[i+1]/cap*304,colour,3.8)
    for i in range(96):
        desc=[f'{name} · {5*i}–{5*i+5} virtual s']
        for j,policy in enumerate(series):
            desc.append(f'{policy} {d[key][j][i]:.3f}  (N={d["counts"][j][i]} samples)')
        tip=escape('\n'.join(desc))
        elements.append(f'<rect x="{a+i*w/96}" y="334" width="{w/96+.1}" height="308" fill="transparent" data-tip="{tip}"/>')

for d in slides:
    n=d['n']
    k=d['kind']
    pdf.setFillColor(HexColor(bg))
    pdf.rect(0,0,W,H,stroke=0,fill=1)
    elements=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 900" role="img" aria-label="{escape(d["title"])}"><rect width="1600" height="900" fill="{bg}"/>']
    word(72,59,'AgentRT' if n>1 else 'Project defence',25,mint,'B')
    part=('Introduction' if n<4 else 'Delivery and recovery' if n<6 else 'Event lifecycle' if n<8
        else 'Scheduling' if n<11 else 'Reproducibility' if n==11 else 'Assessment' if n==12 else 'Appendix')
    label=f'{part}     {n:02d} / 12' if n<=12 else f'Appendix     {n-12:02d} / 13'
    word(1528,59,label,23,soft,'B','end')
    if n==1:
        cover()
    else:
        word(70,152,d['title'],66,fg,'S',maxw=1458)
        box(74,169,1450,73,d['sub'],30,soft)
        box(74,750,1450,98,d['footer'],29,mint,'B')
        if k=='rows':
            columns()
        elif k=='architecture':
            diagrams()
        elif k=='table':
            hh=min(468,len(d['body'])*120)
            table(72,500-hh/2,1456,hh,d['body'],d['widths'])
        elif k=='phases':
            for j,(start,end,desc) in enumerate([(0,150,'Steady load'),(150,240,'Burst'),(240,480,'Recovery')]):
                x=72+start*1456/480
                shade=amber if j==1 else mint
                stroke(x,273,72+end*1456/480-8,273,shade,7)
                word(x,324,f'{desc}   {start}–{end} s',26,shade,'B',maxw=(end-start)*1456/480-18)
            table(72,367,1456,361,d['body'],d['widths'])
        elif k=='throughput':
            table(72,303,704,399,d['body'],[294,129,132,126])
            barplot(series,d['values'],'Completed jobs per virtual second',1,'N=5 traces per policy')
        elif k=='recovery':
            table(72,265,703,464,d['body'],[126,111,203,225],25)
            barplot(['Base','S1','S2a','S2b','S3a','S3b','S4'],d['durations'],'Median duration (s)',8,'N=10 jobs per case')
        elif k=='load':
            timeplot('queue',72,'Queued jobs',150,30)
            timeplot('active',828,'Active steps',6,2)
            for x in (72,828):
                for i,name in enumerate(series):
                    word(x+422+i*102,294,name,24,swatches[i],'B')
    stroke(72,864,1528,864,rule,4)
    stroke(72,864,72+1456*((n if n<=12 else n-12)/(12 if n<=12 else 13)),864,mint,4)
    elements.append('</svg>')
    notes=''.join(f'<p>{escape(txt)}</p>' for txt in d.get('cues',[d['speech']]))
    refs=''.join(f'<p>{escape(t)}</p>' for t in d['refs'])
    sections.append('<section>'+''.join(elements)+'<template>'+notes+'<h3>Evidence</h3>'+refs+'</template></section>')
    pdf.showPage()
pdf.save()
page=(ROOT/'defence/player.html').read_text(encoding="utf-8")
(OUT/'AgentRT_Defense.html').write_text(page.replace('<!--SLIDES-->','\n'.join(sections)),encoding="utf-8")
print(f'Wrote {len(sections)} slides in two formats.')
