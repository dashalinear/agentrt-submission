// Run from the repository root after python -m defence.slides.
import fs from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { Presentation, PresentationFile } from '@oai/artifact-tool';

const content=JSON.parse(await fs.readFile(process.argv[3] || '.build/slides.json','utf8'));
const ppt=Presentation.create({slideSize:{width:1536,height:864}});
const navy='#102D46',teal='#006F68',ink='#213A4B',muted='#455F70',white='#FFFFFF';
const none={style:"solid",fill:'none',width:0}, typeface='Arial';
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
const slots=[['Title','title',pos(64,34,1408,78),fmt(33,navy,true)],
             ['Description','subtitle',pos(65,118,1406,78),fmt(20,muted)]]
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
        cell.fill=i===0?navy:i%2?'#ECF4F4':'#F7F9FA';
        cell.margins={left:12,right:12,top:4,bottom:4};
        cell.anchor='center';
        const numeric=j!==0 && rows.slice(1).every(row=>/^[0-9–]/.test(String(row[j])));
        cell.text.style=fmt(sz,i===0?white:j===0?teal:navy,i===0||j===0,numeric?'right':'left');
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
  const n=(v,x,y,w,h,accent=false)=>node(s,v,pos(x,y,w,h),accent);
  label(s,'Panel heading','Execution and storage',pos(64,211,674,51),23,navy,true);
  label(s,'Panel heading','Job states',pos(816,211,651,51),23,navy,true);
  const a=n('HTTP API or CLI',64,294,260,75),b=n('Store',433,294,259,75,true);
  const w=n('Worker and relay',64,457,260,77,true),db=n('SQLite WAL',433,457,259,77);
  const t=n('LLM and tools',64,613,260,76),p=n('Test publisher',433,613,259,76);
  link(s,a,b);link(s,b,db,'bottom','top',true); link(s,w,t,'bottom','top');
  link(s,w,b,'right','left',true);link(s,w,p,'right','left');
  const q=n('QUEUED',816,294,220,75),r=n('RUNNING',1210,294,240,75,true);
  const wait=n('WAITING_EVENT',1155,469,315,75);
  const queued=n('QUEUED',816,469,220,75);
  link(s,q,r,'right','left',true);link(s,r,wait,'bottom','top');link(s,wait,queued,'left','right');
  label(s,'Terminal states','Terminal states',pos(816,579,648,43),19,teal,true);
  label(s,'Outcomes','SUCCEEDED, FAILED, CANCELLED, TIMED_OUT',pos(816,625,652,64),18,navy,true);
}
const ct={typeface,fontSize:24,fill:navy};
const stroke=(fill,width=1)=>({style:'solid',fill,width});
const grid=stroke('#CDDADD');
function graph(s,values,rect,title,limit,tick){
  const colors=['#82939D',teal,'#192F40'],names=['FIFO','DRR','ISO'];
  s.charts.add('line',{position:rect,title,titleTextStyle:{...ct,bold:true},
    hasLegend:true,legend:{position:'bottom',textStyle:ct},categories:values[0].map((_,i)=>String(i*5)),
    series:values.map((list,i)=>({name:names[i],values:list,line:stroke(colors[i],3.5),fill:colors[i],marker:{symbol:'none'}})),
    lineOptions:{smooth:false},xAxis:{textStyle:ct,title:{text:'Virtual seconds',textStyle:ct},line:stroke('#526B7C'),tickLabelPosition:'low'},
    yAxis:{textStyle:ct,min:0,max:limit,majorUnit:tick,majorGridlines:grid,numberFormatCode:'0'},
    chartFill:white,plotAreaFill:white,chartLine:none,plotAreaLine:none});
}
function bars(s,values,labels,title,rect,cap,interval){
  s.charts.add('bar',{position:rect,title,titleTextStyle:{...ct,bold:true},hasLegend:false,
    barOptions:{direction:'column',grouping:'clustered',gapWidth:54},categories:labels,
    series:[{name:title,values,fill:teal}],chartFill:white,chartLine:none,plotAreaFill:white,plotAreaLine:none,
    xAxis:{textStyle:ct,line:stroke('#465F71')},
    dataLabels:{showValue:true,numberFormatCode:'0.000',numberFormatSourceLinked:false,position:'outEnd',textStyle:{...ct,bold:true}},
    yAxis:{textStyle:ct,min:0,max:cap,majorUnit:interval,numberFormatCode:cap===1?'0.0':'0',majorGridlines:grid}});
}
for(const d of content){
  const s=ppt.slides.add(),cover=d.kind==='cover';
  if(!cover)s.setLayout(layout);
  s.background.fill=white;
  const notes={cues:d.cues||[d.speech],sources:d.refs};
  s.speakerNotes.text=tools?tools.makeSpeakerNotesParagraphs(notes):[...notes.cues,'','Sources',...d.refs].join('\n');
  if(cover){
    label(s,'Title',d.title,pos(74,76,1388,166),92,navy,true);
    label(s,'Subtitle',d.sub,pos(80,251,1380,86),32,teal);
    d.body.forEach(([h,v],i)=>{
      const y=412+i*114;
      label(s,'Topic '+i,h,pos(81,y,304,87),23,teal,true);
      label(s,'Observation '+i,v,pos(398,y,1048,87),22,navy);
    });
    continue;
  }
  heading(s,0,d.title);heading(s,1,d.sub);
  if(d.footer)label(s,'Observation',d.footer,pos(65,728,1401,111),20,teal,true);
  if(d.kind==='rows'){
    d.body.forEach(([a,b],i)=>{
      const y=209+168*i;
      label(s,'Topic '+i,a,pos(65,y,315,155),23,teal,true);
      label(s,'Detail '+i,b,pos(407,y,1053,155),21,ink);
    });
  }else if(d.kind==='table'){
    const height=Math.min(481,d.body.length*109);
    tbl(s,d.body,d.widths,64,221+(481-height)/2,height,d.body.length<=4?19:18);
  }else if(d.kind==='architecture')architecture(s);
  else if(d.kind==='phases'){
    const phaseRows=[['Steady load','0–150 s'],['Burst','150–240 s'],['Recovery','240–480 s']];
    phaseRows.forEach(([a,b],i)=>{
      label(s,'Period '+i,a,pos(66+478*i,211,233,62),21,teal,true);
      label(s,'Window '+i,b,pos(307+478*i,211,183,62),19,navy);
    });
    tbl(s,d.body,d.widths,64,306,395);
  }else if(d.kind==='recovery'){
    tbl(s,d.body,[140,145,219,218],64,224,476);
    bars(s,d.durations,['Base','S1','S2a','S2b','S3a','S3b','S4'],'Median duration (s)',pos(818,222,647,479),9,3);
  }else if(d.kind==='throughput'){
    tbl(s,d.body,[302,135,135,135],64,282,360,19);
    bars(s,d.values,['FIFO','DRR','ISO'],'Completed jobs per virtual second',pos(824,224,648,480),1,0.2);
  }else if(d.kind==='load'){
    graph(s,d.queue,pos(42,210,706,503),'Queued jobs',150,30);
    graph(s,d.active,pos(786,210,707,503),'Active steps',6,2);
  }
}
const deck=await PresentationFile.exportPptx(ppt);
await deck.save(process.argv[2]||'presentation.pptx');
