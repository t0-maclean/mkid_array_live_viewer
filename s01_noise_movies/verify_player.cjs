/* Offline unit checks using a minimal DOM double; no browser is launched. */
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
 constructor(tag='div'){this.tagName=tag.toUpperCase();this.children=[];this.attrs={};this.listeners={};this.value='';this.textContent='';this.disabled=false;this.checked=false;}
 setAttribute(k,v){this.attrs[k]=String(v);} appendChild(e){this.children.push(e);return e;}
 replaceChildren(...es){this.children=es;} get firstChild(){return this.children[0];}
 add(o){this.children.push(o);} addEventListener(k,f){this.listeners[k]=f;}
}
const path=require('node:path'),root=process.argv[2]||__dirname;
const html=fs.readFileSync(path.join(root,'player.html'),'utf8');
const data=JSON.parse(html.match(/<script id="movie-data" type="application\/json">([\s\S]*?)<\/script>/)[1]);
const js=html.match(/<script>([\s\S]*?)<\/script>/)[1];
const elements={};for(const id of ['movie-data','recording','prev','play','next','speed','loop','frame','state','map','detector','selected','trace','sampling','download'])elements[id]=new Element();
elements['movie-data'].textContent=JSON.stringify(data);elements.speed.value='1';
const document={getElementById:id=>elements[id],createElementNS:(_,tag)=>new Element(tag),listeners:{},addEventListener(k,f){this.listeners[k]=f;}};
let pending=null;
const context=vm.createContext({document,Option:function(text,value){this.text=text;this.value=value;},setTimeout:f=>{pending=f;return 1;},clearTimeout:()=>{pending=null;},console});
vm.runInContext(js,context);
assert.match(elements.state.textContent,/Frame 1 \/ 195/);assert.equal(elements.prev.disabled,true);assert.equal(elements.detector.children.length,60);
elements.next.listeners.click();assert.match(elements.state.textContent,/Frame 2 \/ 195/);
elements.prev.listeners.click();assert.match(elements.state.textContent,/Frame 1 \/ 195/);
elements.frame.value='97';elements.frame.listeners.input();assert.match(elements.state.textContent,/Frame 98 \/ 195/);assert.match(elements.download.href,/frame_0097.png/);
elements.detector.value='3';elements.detector.listeners.change();assert.match(elements.selected.textContent,new RegExp(data.recordings[0].detectors[3].name));
elements.play.listeners.click();assert.equal(elements.play.textContent,'Pause');pending();assert.match(elements.state.textContent,/Frame 99 \/ 195/);elements.play.listeners.click();assert.equal(elements.play.textContent,'Play');assert.equal(pending,null);
elements.recording.value='1';elements.recording.listeners.change();assert.match(elements.state.textContent,/Frame 1 \/ 193/);assert.equal(elements.detector.children.length,8);
const press=key=>document.listeners.keydown({key,code:key===' '?'Space':key,target:{tagName:'BODY'},preventDefault(){}});
press('End');assert.match(elements.state.textContent,/Frame 193 \/ 193/);assert.equal(elements.next.disabled,true);assert.match(elements.sampling.textContent,/55 samples/);
press('ArrowLeft');assert.match(elements.state.textContent,/Frame 192 \/ 193/);press('Home');assert.match(elements.state.textContent,/Frame 1 \/ 193/);
console.log('PASS: initialization, previous/next, slider, selection, playback, pause, recording switch, arrow keys, Home/End, final partial frame.');
