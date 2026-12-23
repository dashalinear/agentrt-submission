"""Verify the shipped deck, rendered words, speaker notes, data series and PDF pagination."""
from pathlib import Path
import re
import json
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parents[1]
def normalize(s):
    return re.sub(r'\s+','',unicodedata.normalize('NFKC',str(s))).replace('\u00ad','')


def text(node):
    return ''.join(t.text or '' for t in node.iter() if t.tag.endswith('}t'))


def verify():
    data=json.loads((ROOT/'.build/slides.json').read_text(encoding='utf-8'))
    assert len(data)==25
    deck=PdfReader(ROOT/'presentation.pdf')
    assert len(deck.pages)==len(data)
    tables=0
    values=0
    fonts=[]
    with zipfile.ZipFile(ROOT/'presentation.pptx') as z:
        assert not z.testzip()
        assert sum(name.endswith('.xlsx') for name in z.namelist())==4
        assert sum(re.fullmatch(r'ppt/notesSlides/notesSlide\d+.xml',name) is not None for name in z.namelist())==25
        for slide, page in zip(data,deck.pages):
            n=slide['n']
            w,h=map(float,(page.mediabox.width,page.mediabox.height))
            assert abs(w/h-16/9)<0.001
            source=ET.fromstring(z.read(f'ppt/slides/slide{n}.xml'))
            notes=text(ET.fromstring(z.read(f'ppt/notesSlides/notesSlide{n}.xml')))
            for line in [slide['speech'],*slide['refs']]:
                assert normalize(line) in normalize(notes),(n,line)
            xml=normalize(text(source))
            pdf=normalize(page.extract_text())
            cells=[str(v) for row in (slide['body'] or []) for v in row]
            for line in [slide['title'],slide['sub'],slide['footer'],*cells]:
                assert normalize(line) in xml,(n,line,'PPTX')
                assert normalize(line) in pdf,(n,line,'PDF')
            if slide['kind'] in ('table','recovery','phases','throughput'):
                tables+=1
                native=source.findall('.//{*}tbl')
                assert len(native)==1
                assert list(map(normalize,cells))==[normalize(text(c)) for c in native[0].findall('.//{*}tc')]
            for item in source.iter():
                if item.tag.endswith('}rPr') and 'sz' in item.attrib:
                    fonts.append(float(item.get('sz'))/100)
        for i,series in enumerate([[data[9]['values']],[data[14]['durations']],data[19]['queue'],data[19]['active']],1):
            chart=ET.fromstring(z.read(f'ppt/slides/charts/chart{i}.xml'))
            sets=chart.findall('.//{*}ser')
            assert len(sets)==len(series)
            for s,expected in zip(sets,series):
                actual=[float(v.text) for v in s.findall('./{*}val//{*}pt/{*}v')]
                assert actual==expected
                values+=len(actual)
    assert fonts and min(fonts)>=18
    print(f'{len(data)} slides with notes, {tables} native tables, 4 charts, {values} chart values and all slide texts verified.')
    print('Minimum explicit slide text size in points',min(fonts))
    for file,count in [('REPORT',13),('one_page_cheatsheet',1)]:
        doc=PdfReader(ROOT/(file+'.pdf'))
        assert len(doc.pages)==count
        for page in doc.pages:
            assert abs(float(page.mediabox.width)-595.28)<1 and abs(float(page.mediabox.height)-841.89)<1
            assert len(page.extract_text())>200
        print(file,count,'A4 pages')
    q=[int(k) for k in re.findall(r'^### (\d+)\.',(ROOT/'qa_cheatsheet.md').read_text(encoding='utf-8'),re.M)]
    assert q==list(range(1,31))
    for name in ('REPORT.md','docs/answers.md'):
        assert re.findall(r'^#{2,3} Q([1-6])\.',(ROOT/name).read_text(encoding='utf-8'),re.M)==list('123456')
    print('30 questions and six distinct report answers verified.')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions are required')
    verify()
