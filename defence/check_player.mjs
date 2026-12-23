// Isolated unit test of the deck controller. All browser APIs here are test doubles.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';
const html=readFileSync(process.argv[2]||'AgentRT_Defense.html','utf8');
const code=html.match(/<script>([\s\S]+?)<\/script>/)[1];
const state={},events={},on=new Set();
let prints=0;
const pages=Array.from(html.matchAll(/<section>(.*?)<\/section>/gs),([_,page],i)=>({
  classList:{add(){on.add(i);},remove(){on.delete(i);}},
  querySelector(s){
    if(s==='svg')return { getAttribute(){return page.match(/aria-label="([^"]+)"/)[1];} };
    return {content:{cloneNode:()=>page.match(/<template>(.*?)<\/template>/s)[1]}};
  }
}));
const document={
  querySelector:s=>state[s]??={hidden:true,style:{},setAttribute(k,v){this[k]=v;},replaceChildren(v){this.textContent=v;}},
  querySelectorAll:()=>pages,
  documentElement:{requestFullscreen(){document.fullscreenElement=true;}},
  exitFullscreen(){document.fullscreenElement=false;},
  addEventListener:(event,fn)=>{events[event]=fn;}
};
runInNewContext(code,{document,window:{print(){prints++;}},innerWidth:1280,innerHeight:720});
const key=k=>events.keydown({key:k,target:{},preventDefault(){}});
const current=n=>assert.deepEqual([...on],[n-1]);
assert.equal(pages.length,25);
current(1);key('ArrowLeft');current(1);
for(let n=1;n<=25;n++){
  current(n);
  assert(state['#copy'].textContent.includes('Evidence'));
  assert(state['#heading'].textContent.length>0);
  key('ArrowRight');
}
current(25); key('Home');key('PageDown');current(2);
key('b');current(13);key('B');current(2);
key('N');assert.equal(state['#notes'].hidden,false);
key('Escape');assert.equal(state['#notes'].hidden,true);
key('f');assert.equal(document.fullscreenElement,true);
key('f');assert.equal(document.fullscreenElement,false);
key('p');assert.equal(prints,1);
key('End');current(25);
events.click({target:{closest:()=>({dataset:{do:'ArrowLeft'},blur(){}})}});
current(24);
events.pointermove({target:{closest:()=>({dataset:{tip:'Test N=5'}})},clientX:40,clientY:45});
assert.equal(state['#tip'].textContent,'Test N=5');
events.pointerleave();assert(state['#tip'].hidden);
console.log('PASS. Controller unit tests for 25 slides, navigation, notes, hover, print and fullscreen requests with mocked browser APIs.');
