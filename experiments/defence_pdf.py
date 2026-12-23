"""A4 print layout shared by the report and the one-page exam guide."""
from pathlib import Path
import os
import re
from html import escape
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Table, TableStyle, Paragraph, Image

NAVY, TEAL, MUTED = '#102D46', '#00756E', '#425F70'
W, H = A4
BASE = Path(__file__).resolve().parents[1]


def fonts():
    candidates = [
        ('/System/Library/Fonts/Supplemental', 'Arial.ttf', 'Arial Bold.ttf'),
        (Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts', 'arial.ttf', 'arialbd.ttf'),
        ('/usr/share/fonts/truetype/dejavu', 'DejaVuSans.ttf', 'DejaVuSans-Bold.ttf'),
        ('/usr/share/fonts/truetype/liberation2', 'LiberationSans-Regular.ttf', 'LiberationSans-Bold.ttf'),
    ]
    for folder, regular, bold in candidates:
        files = [str(Path(folder) / f) for f in (regular, bold)]
        if all(map(os.path.isfile, files)):
            return files
    raise RuntimeError('Install DejaVu Sans, Liberation Sans or Arial.')


def rich(s):
    s = escape(s)
    s = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', s)
    s = re.sub(r'`([^`]+)`', r'<font color="#037268">\1</font>', s)
    return re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', s)


def blocks(md, small, width):
    def para(s, size, bold=False, color=NAVY, align=0):
        st = ParagraphStyle('p', fontName='AB' if bold else 'AR', fontSize=size,
                            leading=size*1.25, textColor=HexColor(color), alignment=align)
        return Paragraph(rich(s), st)
    lines = md.strip().splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        i += 1
        if not line:
            continue
        if line.startswith('|'):
            data = [[s.strip() for s in line.strip('|').split('|')]]
            i += 1  # header separator
            while i < len(lines) and lines[i].startswith('|'):
                data.append([s.strip() for s in lines[i].strip('|').split('|')])
                i += 1
            assert len(set(map(len, data))) == 1
            fs = 9 if small else 9.6
            def size(text, face):
                return pdfmetrics.stringWidth(text.replace('`', ''),face,fs)
            widths = [max(size(r[k], 'AB' if j == 0 else 'AR') for j, r in enumerate(data))+12
                      for k in range(len(data[0]))]
            if sum(widths) > width:
                widths = [min(n, width * .38) for n in widths]
            factor = width/sum(widths)
            widths = [w * factor for w in widths]
            # Keep numbers and their sample sizes together with wide fonts.
            if len(widths) >= 8 and factor < 1:
                fs *= max(0.9, factor)
            array = [[para(v, fs, j == 0, '#FFFFFF' if j == 0 else NAVY, 2 if k else 0)
                      for k,v in enumerate(row)] for j,row in enumerate(data)]
            pad = 2 if small else 3.8
            obj = Table(array, colWidths=widths, style=TableStyle([
                ('BACKGROUND',(0,0),(-1,0),HexColor(NAVY)),
                ('ROWBACKGROUNDS',(0,1),(-1,-1),[HexColor('#EAF3F2'),HexColor('#F6F9FC')]),
                ('TOPPADDING',(0,0),(-1,-1),pad),('BOTTOMPADDING',(0,0),(-1,-1),pad),
                ('LEFTPADDING',(0,0),(-1,-1),4),('RIGHTPADDING',(0,0),(-1,-1),4),
                ('VALIGN',(0,0),(-1,-1),'MIDDLE')]))
            yield 3, obj, 6
        elif line.startswith('!['):
            path = line.split('](')[1].rstrip(')')
            im = Image(str(BASE/path))
            scale = width / im.imageWidth
            im.drawWidth = width
            im.drawHeight = scale * im.imageHeight
            assert abs(im.wrap(width,H)[0] - width)<.01
            yield 4, im, 8
        elif line.startswith('# '):
            yield 0, para(line[2:], 20 if small else 27, True), 6
        elif line.startswith('## '):
            yield 0, para(line[3:], 12 if small else 19, True, TEAL), 4 if small else 9
        elif line.startswith('### '):
            yield 3, para(line[4:], 11 if small else 13, True, TEAL), 4
        elif line.startswith('> '):
            yield 1, para(line[2:], 9.0 if small else 9.3, False, MUTED), 5
        else:
            yield 0, para(line, 10.1 if small else 11.6), 4 if small else 8


def write_pdf(md, filename, small=False):
    for name,file in zip(('AR','AB'), fonts()):
        pdfmetrics.registerFont(TTFont(name,file))
    pdfmetrics.registerFontFamily('AR', normal='AR', bold='AB')
    doc = Canvas(str(filename), pagesize=A4, invariant=1)
    doc.setTitle('AgentRT  /  ' + ('One-page exam guide' if small else 'Experimental report'))
    doc.setAuthor('AgentRT')
    margin = 31 if small else 40
    width = W-2*margin
    pages = md.split('<!-- page -->')
    if small:
        assert len(pages)==1
    for page, section in enumerate(pages,1):
        content = []
        height = 0
        for pre, block, post in blocks(section, small, width):
            _,bh = block.wrap(width,H)
            height += pre + bh
            content.append((height,block))
            height += post
        start = H - (48 if small else 63)
        ratio = min(1, (start-38)/height)
        if ratio < .86:
            raise ValueError(f'Page {page} overfull: {height:.1f} pts. Shorten text or split.')
        doc.setFillColor(HexColor(TEAL))
        doc.setFont('AB',9)
        doc.drawString(margin,H-28,'AGENTRT     /     ' + ('ORAL EXAM' if small else 'AI IN PRODUCTION & MODERN MLOPS'))
        doc.drawRightString(W-margin,H-28,f'{page:02d}   /   {len(pages):02d}')
        doc.saveState()
        doc.translate(margin+(1-ratio)*width/2,start)
        doc.scale(ratio,ratio)
        for offset,block in content:
            block.drawOn(doc,0,-offset)
        doc.restoreState()
        doc.setFont('AR',8)
        doc.setFillColor(HexColor(MUTED))
        doc.drawString(margin,21,'dashalinear / agentrt-submission')
        doc.drawRightString(W-margin,21,'Long-Running Agent Tasks and an Event-Driven Harness')
        doc.showPage()
    doc.save()
