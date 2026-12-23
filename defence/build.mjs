// Run from the repository root after python -m defence.slides.
import fs from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { Presentation, PresentationFile } from '@oai/artifact-tool';

const content=JSON.parse(await fs.readFile('.build/slides.json','utf8'));
const ppt=Presentation.create({slideSize:{width:1280,height:720}});
const navy='#102D46',teal='#006F68',ink='#213A4B',muted='#455F70',white='#FFFFFF';
const none={fill:'none',width:0}, typeface='Arial';
const pos=(left,top,width,height)=>({left,top,width,height});
const fmt=(size,color=ink,bold=false,alignment='left')=>({typeface,fontSize:size+'pt',color,bold,
    alignment,verticalAlignment:'middle',wrap:'square',autoFit:'none',insets:{left:0,right:0,top:0,bottom:0}});
const helper=process.env.SLIDE_HELPERS;
const lib=async file=>import(pathToFileURL(path.resolve(helper,file)).href);
const native=helper ? await lib('native_layout_slots.mjs') : null;
const tools=helper ? await lib('artifact_tool_utils.mjs') : null;

function label(s,name,value,rect,size,color=ink,bold=false,align='left'){
    const shape=s.shapes.add({name,geometry:'textbox',position:rect,fill:'none',line:none});
    shape.text=value;
    shape.text.style=fmt(size,color,bold,align);
    return shape;
}
const master=ppt.masters.add('AgentRT');
const layout=ppt.layouts.add('Research');
layout.setParentLayoutId(master.id);
const slots=[['Title','title',pos(56,24,1168,66),fmt(31,navy,true)],
             ['Description','subtitle',pos(57,101,1165,71),fmt(20,muted)]]
    .map(([name,type,position,style],index)=>({name,type,index,position,style}));
if(native) slots.forEach(x=>{x.ref=native.defineLayoutSlot(layout,{...x,bodySubtitle:false});});
function heading(s,i,v){
    if(!v)return;
    const slot=slots[i];
    if(native)native.fillLayoutSlot(s,slot.ref,v);
    else label(s,slot.name,v,slot.position,i?20:31,i?muted:navy,!i);
}
function tbl(s,rows,widths,x,y,ht,sz=18){
    const t=s.tables.add({rows:rows.length,columns:widths.length,left:x,top:y,width:widths.reduce((a,b)=>a+b),height:ht,
       columnWidths:widths,values:rows.map(r=>r.map(String))});
    t.styleOptions={headerRow:false,bandedRows:false,firstColumn:false};
    t.borders.assign({style:'solid',width:1,fill:white});
    rows.forEach((row,i)=>{
      t.rows[i].height=ht/rows.length;
      row.forEach((v,j)=>{
        const cell=t.getCell(i,j);
        cell.fill=i===0?navy:i%2?'#EAF3F2':'#F5F8FA';
        cell.margins={left:12,right:12,top:4,bottom:4};
        cell.anchor='center';
        const numeric=j!==0 && rows.slice(1).every(row=>/^[0-9–]/.test(String(row[j])));
        cell.text.style=fmt(sz,i===0?white:j===0?teal:navy,i===0||j===0,numeric?'center':'left');
      });
    });
    return t;
}
function node(s,name,rect,strong=false){
    const q=s.shapes.add({name,geometry:'rect',position:rect,fill:strong?navy:'#E4F2EF',line:none});
    q.text=name;q.text.style=fmt(19,strong?white:teal,true,'center');return q;
}
function link(s,start,end,fromSide='right',toSide='left',both=false){
    const arrow={type:'triangle',width:'med',length:'med'};
    const opts={kind:'straight',fromSide,toSide,line:{style:'solid',width:3,fill:'#2C7474'},tail:arrow};
    if(both)opts.head=arrow;
    return s.shapes.connect(start,end,opts);
}
function architecture(s){
    const a=node(s,'HTTP API or CLI',pos(58,202,298,88));
    const b=node(s,'Store',pos(475,202,310,88),true);
    const c=node(s,'SQLite WAL\nJob state',pos(905,202,312,88));
    const d=node(s,'Worker and relay',pos(475,433,310,99),true);
    const e=node(s,'Tools and LLM',pos(58,433,298,99));
    const f=node(s,'Receiver\nPublication database',pos(905,433,312,99));
    link(s,a,b);link(s,b,c,'right','left',true);link(s,d,b,'top','bottom',true);
    link(s,d,e,'left','right');link(s,d,f);
    label(s,'Worker boundary','Claim and checkpoint',pos(663,326,350,55),18,muted);
}
function states(s,slide){
    const q=node(s,'QUEUED',pos(57,193,270,71));
    const r=node(s,'RUNNING',pos(494,193,270,71),true);
    const w=node(s,'WAITING_EVENT',pos(924,193,300,71));
    link(s,q,r,'right','left',true);link(s,r,w);
    const down=node(s,'QUEUED',pos(924,333,300,58));
    link(s,w,down,'bottom','top');
    label(s,'Action','Claim a step or requeue it after work, retry or recovery.',pos(58,275,742,54),18,muted);
    label(s,'Approval','Approval or a permitted revision returns the job to the queue.',pos(58,337,837,48),18,muted);
    tbl(s,slide.body,[335,833],56,420,239);
}
const ct={typeface,fontSize:24,fill:navy};
const stroke=(fill,width=1)=>({style:'solid',fill,width});
const grid=stroke('#CDDADD');
function graph(s,values,rect,title,limit,tick){
    const colors=['#364E91',teal,'#B34419'];
    const names=['FIFO','DRR','DRR ISO'];
    const chart=s.charts.add('line',{position:rect,title,titleTextStyle:{...ct,bold:true},
        hasLegend:true,legend:{position:'bottom',textStyle:ct},
        categories:values[0].map((_,i)=>String(i*5)),
        series:values.map((list,i)=>({name:names[i],values:list,line:stroke(colors[i],3.5),fill:colors[i],
            marker:{symbol:'none'}})),lineOptions:{smooth:false},
        xAxis:{textStyle:ct,title:{text:'Virtual seconds',textStyle:ct},line:stroke('#526B7C'),tickLabelPosition:'low'},
        yAxis:{textStyle:ct,min:0,max:limit,majorUnit:tick,majorGridlines:grid,numberFormatCode:'0'},
        chartFill:white,plotAreaFill:white,chartLine:none,plotAreaLine:none});
    return chart;
}
function recovery(s,d){
    tbl(s,d.body,[345,167,194],56,182,397);
    s.charts.add('bar',{position:pos(780,180,445,401),title:'Median job duration (s)',titleTextStyle:{...ct,bold:true},
        hasLegend:false,barOptions:{direction:'column',grouping:'clustered',gapWidth:56},
        categories:['Base','S1','S2a','S2b','S3a','S3b','S4'],
        series:[{name:'Seconds',values:d.durations,fill:teal}],chartFill:white,chartLine:none,
        plotAreaFill:white,plotAreaLine:none,xAxis:{textStyle:ct,line:stroke('#465F71')},
        yAxis:{textStyle:ct,min:0,max:8,majorUnit:2,numberFormatCode:'0',majorGridlines:grid}});
}
for(const d of content){
    const s=ppt.slides.add();
    const cover=d.kind==='cover';
    if(!cover)s.setLayout(layout);
    s.background.fill=cover?navy:white;
    const notes={cues:[d.speech],sources:d.refs};
    s.speakerNotes.text=tools?tools.makeSpeakerNotesParagraphs(notes):[d.speech,'','Источники',...d.refs].join('\n');
    if(cover){
        label(s,'Project',d.title,pos(74,132,1100,143),83,white,true);
        label(s,'Title',d.sub.replace(' recovers','\nrecovers'),pos(80,291,1113,148),39,'#9AE5D3',true);
        label(s,'Claim',d.footer,pos(81,521,1076,96),23,white);
        continue;
    }
    heading(s,0,d.title);heading(s,1,d.sub);
    if(d.footer)label(s,'Observation',d.footer,pos(58,596,1164,98),19,teal,true);
    if(d.kind==='rows'){
        const step=d.footer?135:152;
        d.body.forEach(([a,b],i)=>{
           const y=180+step*i;
           label(s,'Topic '+i,a,pos(57,y,300,step-4),22,teal,true);
           label(s,'Detail '+i,b,pos(374,y,845,step-4),21,ink);
        });
    }else if(d.kind==='table'){
        const top=d.sub?189:120;
        let ht=(d.footer?573:648)-top;
        if(d.body.length===3)ht=307;
        tbl(s,d.body,d.widths,56,top+(d.body.length===3?19:0),ht,d.body.length<=4?20:18);
    }else if(d.kind==='architecture')architecture(s);
    else if(d.kind==='states')states(s,d);
    else if(d.kind==='recovery')recovery(s,d);
    else if(d.kind==='load'){
        graph(s,d.queue,pos(41,193,587,451),'Queued jobs',150,30);
        graph(s,d.active,pos(650,193,586,451),'Active steps',6,2);
    }
}
const deck=await PresentationFile.exportPptx(ppt);
await deck.save(process.argv[2]||'presentation.pptx');
