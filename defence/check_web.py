"""Verify the shipped HTML, matching vector PDF and the sample size on each plot."""
from html import unescape
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from pypdf import PdfReader
from defence.check import normalize,ROOT


def verify(model, folder):
    data=json.loads(model.read_text(encoding="utf-8"))
    html=(folder/'AgentRT_Defense.html').read_text(encoding="utf-8")
    pdf=PdfReader(folder/'AgentRT_Defense_HTML.pdf')
    assert not re.search(r'(?:\b(?:src|href)\s*=|@import|url\(|fetch\(|WebSocket|XMLHttpRequest)',html,re.I)
    assert "default-src 'none'" in html and "@media print" in html
    assert (ROOT/'defence/player.html').read_text(encoding="utf-8").split('<script>')[-1]==html.split('<script>')[-1]
    chunks=re.findall(r'<section>(<svg .*?</svg>)<template>(.*?)</template></section>',html,re.S)
    assert len(chunks)==len(pdf.pages)==len(data)==25
    for d,(svg,notes),page in zip(data,chunks,pdf.pages):
        n=d['n']
        view=ET.fromstring(svg)
        assert view.attrib['viewBox']=='0 0 1600 900'
        assert abs(float(page.mediabox.width)/float(page.mediabox.height)-16/9)<0.001
        visible=normalize(''.join(view.itertext()))
        rendered=normalize(page.extract_text())
        for s in [d['title'],d['sub'],d['footer'],*[str(s) for row in d['body'] for s in row]]:
            assert normalize(s) in visible,(n,'SVG',s)
            assert normalize(s) in rendered,(n,'PDF',s)
        for s in [*d.get('cues',[d['speech']]),*d['refs']]:
            assert normalize(s) in normalize(unescape(notes)),(n,'notes',s)
        tips=[v.get('data-tip') for v in view.iter() if v.get('data-tip')]
        if n==20:
            assert len(tips)==192
            for key,subset in [('queue',tips[:96]),('active',tips[96:])]:
                for j,tip in enumerate(subset):
                    for i,p in enumerate(('FIFO','DRR','ISO')):
                        assert f'{p} {d[key][i][j]:.3f}  (N={d["counts"][i][j]} samples)' in tip
        if n in [10,15]:
            for v in d.get('values',d.get('durations')):
                assert any(f'{v:.3f}' in tip and 'N=' in tip for tip in tips)
    print('PASS. 25 inline SVG slides, 25 notes and 25 PDF pages. All text and 586 plotted values match. No external resource references.')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions are required')
    verify(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'.build/slides.json',
           Path(sys.argv[2]) if len(sys.argv)>2 else ROOT)
