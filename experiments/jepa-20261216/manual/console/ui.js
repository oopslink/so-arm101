'use strict';
const $ = id => document.getElementById(id);
const paths = {
  wifi:'M2 8Q12 -1 22 8M5 12Q12 5 19 12M8 16Q12 12 16 16M12 20h.1',
  stop:'M8 3h8l5 5v8l-5 5H8l-5-5V8z M9 9h6v6H9z',
  video:'M4 5h10q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V7q0-2 2-2M16 10l6-4v12l-6-4',
  aim:'M4 12a8 8 0 1 0 16 0 8 8 0 1 0-16 0M12 1v6m0 10v6M1 12h6m10 0h6M12 12h.1',
  swap:'M3 7h17l-4-4M21 17H4l4 4',
  sliders:'M3 6h4m4 0h10M3 12h10m4 0h4M3 18h5m4 0h9M7 4h4v4H7zM13 10h4v4h-4zM8 16h4v4H8z',
  expand:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
  camera:'M3 6h4l2-3h6l2 3h4v14H3zM8 13a4 4 0 1 0 8 0 4 4 0 1 0-8 0',
  minus:'M5 12h14',plus:'M5 12h14M12 5v14'
};
const icon = name => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
document.querySelectorAll('[data-icon]').forEach(i=>i.innerHTML=icon(i.dataset.icon));
const pressed=(el,value)=>el.setAttribute('aria-pressed',String(value));
const axes=['底座旋转','肩部升降','肘部弯曲','腕部弯曲','腕部旋转','夹爪开度'];
const keys=[...'ADSWFRKIJLUO'].map(k=>'Key'+k);
const centers=[2055,2052,2018,1986.5,2047.5,1787];
const names=['侧面相机','腕部相机'];
const headers={'X-Console':document.querySelector('meta[name=console]').content,
  'X-Client':crypto.randomUUID(),'Content-Type':'application/json'};
let sim=false, demoOn=true, step=1, epoch=0, id=0, times=[], last=0, state={}, ctl={};
let starting=false, enabling=false, arming=false, sending=false, heartbeat=false, note='';
let retrying=false, lastPulse=0;
function freshView(){return !!(matching() && last && performance.now()-last<650)}
function reconnecting(){
  return !sim && ctl.mine && ctl.phase==='active' && (retrying||ctl.paused||!freshView());
}
let mock=[2023,1275,2989,2740,999,1845];

names.forEach((name,i)=>{
  const el=document.createElement('div');
  el.className='feed';
  el.innerHTML=`<img alt="${name}" id="cam${i}"><div class="blank" id="blank${i}">连接中…</div>
  <div class="label"><span class="dot" id="dot${i}"></span>${name}</div>
  <div class="overlay"><button title="保存${name}截图">${icon('camera')}</button><button title="全屏查看${name}">${icon('expand')}</button></div>
  <div class="cross">${icon('aim')}</div><div class="reference"><span>模拟 · 静态参考图</span></div>`;
  const [save,expand]=el.querySelectorAll('button');
  save.onclick=()=>{
    const a=document.createElement('a');
    a.href=$('cam'+i).src;a.download=`so101-${i}-${Date.now()}.jpg`;a.click();
  };
  expand.onclick=()=>document.fullscreenElement ? document.exitFullscreen() : el.requestFullscreen();
  $('feeds').append(el);
});
$('swap').onclick=()=>$('feeds').classList.toggle('flip');
$('aim').onclick=()=>pressed($('aim'),$('feeds').classList.toggle('aim'));
axes.forEach((name,i)=>{
  const el=document.createElement('div');el.className='joint';
  el.innerHTML=`<div class="name"><span class="index">J${i+1}</span>${name}</div>
    <div class="value" id="v${i}">—</div><div class="goal" id="goal${i}"></div><div class="buttons"></div>`;
  for(const sign of [-1,1]){
    const b=document.createElement('button'),grip=sign<0?'闭合':'张开';
    b.innerHTML=i===5?grip:icon(sign<0?'minus':'plus');
    b.setAttribute('aria-label',i===5?'夹爪'+grip:name+(sign<0?'减少':'增加'));
    b.disabled=true;
    b.onkeydown=e=>{if(e.repeat)e.preventDefault()};
    const k=2*i+Number(sign>0);
    b.innerHTML+='<kbd>'+keys[k].slice(-1)+'</kbd>';
    b.setAttribute('aria-keyshortcuts',keys[k].slice(-1));
    b.onpointerdown=e=>{
      if(e.pointerType==='mouse'||e.button!==0)return;
      e.preventDefault();b.setPointerCapture(e.pointerId);press(e.pointerId,k);
    };
    b.onpointerup=e=>release(e.pointerId);
    b.onpointercancel=b.onlostpointercapture=e=>release(e.pointerId,true);
    b.oncontextmenu=e=>e.preventDefault();
    b.onclick=e=>{
      if(e.pointerType==='touch'||e.pointerType==='pen'||e.sourceCapabilities?.firesTouchEvents)return;
      jog(axes.map((_,j)=>i===j?sign:0));
    };
    el.lastElementChild.append(b);
  }
  $('joints').append(el);
});
const steps=[...$('steps').children];
steps.forEach((el,i)=>el.onclick=()=>{step=i;steps.forEach((b,j)=>pressed(b,j===step));render()});
function label(text,kind=''){
  const s=$('status');
  s.className=kind;
  if(s.textContent===text)return;
  s.innerHTML='<span class="dot"></span>';
  s.append(document.createTextNode(text));
}
function pictures(on){
  names.forEach((_,i)=>{
    $('blank'+i).hidden=on;
    if(!on)$('cam'+i).removeAttribute('src');
    $('dot'+i).className='dot '+(sim?'warn':on?'good':'bad');
  });
  document.querySelectorAll('.overlay button').forEach(b=>b.disabled=!on);
}
function matching(){return ctl.mine && ctl.prefix && state.mode?.startsWith(ctl.prefix)}
function formatPosition(raw,i){
  return ((raw-centers[i])*(i===5?100/1476:360/4095)).toFixed(2)+(i===5?'%':'°');
}
function render(){
  const raw=sim?mock:state.raw;
  const active=canMove();
  const targets=sim?mock:active?(vectorRun?state.goal:ctl.goal):null;
  axes.forEach((_,i)=>{
    $('v'+i).textContent=raw?formatPosition(raw[i],i):'—';
    $('v'+i).title='实测位置';
    $('goal'+i).textContent=targets?'目标 '+formatPosition(targets[i],i):'';
  });
  if(!active && held.size)resetKeys();
  vectorUI(active);
  const idle=state.mode==='idle' && !state.status?.some(Boolean) && !state.torque?.some(Boolean);
  $('link').className='link '+(sim?'warn':raw?'good':'');
  $('connection').textContent=sim?'模拟模式':raw?'Spark 已连接':'连接 Spark';
  $('enable').disabled=sim?false:!!(enabling || ctl.busy || !idle);
  $('enable').textContent=sim?'重置模拟':active?'点动已启用':enabling?'连接中…':'启用点动';
  $('stop').disabled=sim?!demoOn:!ctl.busy&&!enabling;
  $('sim').disabled=!sim && (enabling || !!ctl.busy || recBusy || (rec.mine && rec.phase==='recording'));
  renderRecording();
  document.querySelectorAll('.joint button').forEach((b,i)=>{
    b.disabled=!active || !!vectorRun;
    b.title=b.getAttribute('aria-label')+' '+[0.25,0.5,1][step]+(i>=10?'%':'°');
  });
  if(reconnecting())label('连接波动，已暂停新指令 · 正在自动重试，恢复后请重新操作。','warn');
  else if(vectorRun)label(sim?'模拟联动中 · 仅更新关节读数':'多轴联动中 · 点击「中止联动」保持当前目标','warn');
  else if(sim)label(demoOn?'模拟点动 · 仅更新关节读数，夹爪步长 '+[0.25,0.5,1][step]+'%':'模拟已停止，点击「重置模拟」重新开始','warn');
  else if(note)label(note,'bad');
  else if(ctl.phase==='closing')label('正在结束点动，请留意机械臂支撑。','warn');
  else if(active && ctl.skipped && ctl.skipped===ctl.serial)label('上次指令因画面延迟已取消，请重新操作。','warn');
  else if(active && ctl.edges?.length)label(ctl.edges.map(i=>axes[i]).join('、')+'已到标定端点，可反向移动。','warn');
  else if(active&&(sending||ctl.pending))label('等待 Spark 确认目标…','good');
  else if(active)label('点动按目标累加，实测位置显示在上方。停止或失联将关闭扭矩，请保持支撑。','good');
  else if(enabling||ctl.mine)label('正在连接点动控制器…','warn');
  else if(!raw)label(state.wait==='released'?'设备已释放':'等待 Spark 双摄画面…','warn');
  else if(!idle||ctl.busy)label('设备忙或电机异常 · 仅可观测','warn');
  else label('请先支撑机械臂并清空工作区，再点「启用点动」开启扭矩。','good');
}
async function post(op,fields={}){
  const r=await fetch('/control',{method:'POST',headers,keepalive:op==='stop',
    signal:op==='ping'||op==='wait'?AbortSignal.timeout(400):undefined,
    body:JSON.stringify({op,frame:state.mode,...fields})});
  if(!r.ok)throw Error((await r.json()).error||'指令失败');
}
async function stop(){
  resetKeys();vectorRun=null;
  if(sim){demoOn=false;render();return}
  if(!ctl.busy && !enabling && !starting)return;
  retrying=false;enabling=false;ctl.phase='closing';render();
  try{await post('stop')}catch{note='停止请求未确认，请现场核实。';render()}
}
$('stop').onclick=stop;
document.addEventListener('keydown',e=>{if(e.key==='Escape')stop()});
function leave(){resetKeys();if(!sim&&(ctl.mine||enabling))stop()}
window.addEventListener('pagehide',leave);
document.addEventListener('visibilitychange',()=>{if(document.hidden)leave()});
$('enable').onclick=async()=>{
  if(sim){resetKeys();vectorRun=null;mock=[2023,1275,2989,2740,999,1845];demoOn=true;render();return}
  retrying=false;lastPulse=0;arming=false;note='';starting=enabling=true;render();
  try{await post('prepare');if(!enabling)await post('stop')}
  catch(e){note=e.message;enabling=false;render()}
  finally{starting=false}
};
function canMove(){
  return sim?demoOn:freshView() && !retrying && !ctl.paused && ctl.phase==='active' && state.torque?.every(Boolean);
}
const lower=[870,861,958,839,0,1787],upper=[3240,3243,3078,3134,4095,3263];
const clamp=(x,i)=>Math.max(lower[i],Math.min(upper[i],x));
const held=new Map();
let repeat, first, vectorRun=null;
function directions(){
  const set=new Set(held.values());
  return axes.map((_,i)=>Number(set.has(i*2+1))-Number(set.has(i*2)));
}
function highlight(){
  const values=new Set(held.values());
  document.querySelectorAll('.joint button').forEach((b,i)=>b.classList.toggle('held',values.has(i)));
}
function resetKeys(){
  clearInterval(repeat);clearTimeout(first);first=null;
  held.clear();highlight();
}
function press(key,index){
  if(!canMove()||vectorRun||document.hidden||held.has(key))return;
  held.set(key,index);highlight();
  if(held.size===1){
    first=setTimeout(()=>{
      first=null;jog(directions());
      if(held.size)repeat=setInterval(()=>jog(directions()),150);
    },45);
  }
}
function release(key,cancel=false){
  if(!held.has(key))return;
  if(first && !cancel){
    clearTimeout(first);first=null;
    jog(directions());
    if(held.size>1)repeat=setInterval(()=>jog(directions()),150);
  }
  held.delete(key);
  if(!held.size)resetKeys();else highlight();
}
window.addEventListener('blur',resetKeys);
window.addEventListener('keydown',e=>{
  if(e.metaKey||e.ctrlKey||e.altKey||e.isComposing||e.target.matches('input,textarea,[contenteditable]'))return;
  const k=keys.indexOf(e.code);
  if(k<0||e.repeat||!canMove())return;
  e.preventDefault();press(e.code,k);
});
window.addEventListener('keyup',e=>release(e.code));
document.addEventListener('focusin',e=>{if(e.target.matches('input'))resetKeys()});
async function jog(dirs){
  if(!canMove()||vectorRun||!dirs.some(Boolean))return;
  if(sim){
    mock=mock.map((x,i)=>clamp(x+dirs[i]*(i===5?[4,7,15]:[3,6,11])[step],i));
    render();return;
  }
  if(sending||ctl.pending){
    if(!held.size){note='上一步正在确认，本次点击未发送。';render()}
    return;
  }
  sending=true;note='';
  const serial=ctl.serial+1;
  try{await post('step',{directions:dirs,size:step,serial});if(ctl.serial<serial)ctl.pending=true}
  catch(e){note=e.message;resetKeys()}
  finally{sending=false;render()}
}
function readVector(){
  let values;
  try{values=JSON.parse($('vector').value)}catch{return null}
  const seconds=Number($('seconds').value);
  if(!Array.isArray(values)||values.length!==6||!values.every(Number.isFinite)||!Number.isFinite(seconds)||seconds<=0)return null;
  return {values,seconds};
}
function vectorUI(active){
  const move=readVector(),busy=!!vectorRun;
  $('vector').readOnly=busy;
  $('seconds').disabled=busy;
  const b=$('runVector');
  b.classList.toggle('moving',busy);
  b.textContent=busy?'中止联动':'执行数组 ↵';
  b.disabled=busy?sending:(!active||!move||!move.values.some(Boolean)||sending||!!ctl.pending);
  const desc=$('preview');
  desc.className='';
  if(move){
    const raw=sim?mock:state.raw;
    const summary=move.values.map((n,i)=>{
      if(n===0)return 'J'+(i+1)+' 保持';
      if(!raw||busy)return 'J'+(i+1)+' '+(n>0?'+':'')+n+(i===5?' 个百分点':'°');
      const target=raw[i]+Math.round(n*(i===5?1476/100:4095/360));
      const bounded=clamp(target,i);
      return 'J'+(i+1)+' '+formatPosition(bounded,i)+(target!==bounded?'（端点）':'');
    });
    desc.textContent=(busy?'执行位移 · ':raw?'按当前实测预估目标 · ':'相对位移 · ')+summary.join('　');
  }else if($('vector').value.trim()){
    desc.textContent='请输入 6 个数字组成的数组，执行时间需大于 0 秒。';desc.className='warn';
  }else desc.textContent='以开始执行时的实测位置为基准。J1–J5 用度，J6 用开度百分点，0 保持原目标。';
}
$('vector').oninput=$('seconds').oninput=render;
$('vector').addEventListener('keydown',e=>{
  if(e.key!=='Enter'||e.isComposing||e.keyCode===229||e.defaultPrevented)return;
  e.preventDefault();
  if(e.repeat||e.ctrlKey||e.altKey||e.metaKey||e.shiftKey||vectorRun||$('runVector').disabled)return;
  $('runVector').click();
});
$('runVector').onclick=async()=>{
  resetKeys();
  if(vectorRun){
    if(sim){vectorRun=null;render();return}
    try{await post('cancel')}catch(e){note=e.message}
    return;
  }
  const move=readVector();
  if(!move||!canMove()||sending||ctl.pending)return;
  note='';
  if(sim){
    const from=mock.slice(),t0=performance.now();
    const goal=from.map((x,i)=>clamp(x+Math.round(move.values[i]*(i===5?1476/100:4095/360)),i));
    const run=vectorRun={};
    function tick(t){
      if(vectorRun!==run)return;
      const u=Math.max(0,Math.min(1,(t-t0)/(move.seconds*1000)));
      mock=from.map((x,i)=>Math.round(x+(goal[i]-x)*u*u*(3-2*u)));
      if(u<1)requestAnimationFrame(tick);else vectorRun=null;
      render();
    }
    tick(t0);return;
  }
  const serial=ctl.serial+1;
  vectorRun={serial};sending=true;render();
  try{await post('move',{...move,serial})}
  catch(e){note=e.message;vectorRun=null}
  finally{sending=false;render()}
};
async function maintain(){
  if(sim||!ctl.mine||document.hidden||ctl.phase==='closing')return;
  if(ctl.phase==='active' && (!freshView()||(lastPulse&&performance.now()-lastPulse>650))){
    retrying=true;resetKeys();render();
  }
  if(heartbeat)return;
  heartbeat=true;
  const prefix=ctl.prefix;
  try{
    if(ctl.phase==='active'){
      // Keep the connection alive during camera stalls. A zero timestamp
      // never grants permission to move or resumes a paused controller.
      await post('ping',{frame:freshView()?state.mode:prefix+'0'});
      if(ctl.mine&&ctl.prefix===prefix){
        lastPulse=performance.now();
        retrying=!freshView()||ctl.paused;
      }
    }else if(ctl.phase==='ready'&&freshView()&&enabling&&!arming&&!ctl.pending){
      arming=true;await post('arm');
    }else if(!arming)await post('wait');
  }catch(e){
    if(ctl.mine&&ctl.phase!=='closing'){
      retrying=true;resetKeys();render();
    }
  }finally{heartbeat=false}
}
setInterval(maintain,160);
function clear(){
  last=id=0;times=[];state={};pictures(false);
  $('fps').textContent='— FPS';$('latency').textContent='帧龄 — ms';
  $('sync').textContent='双摄间隔 — ms';$('time').textContent='--:--:--';
}
function mode(demo){
  if(sim===demo || ctl.mine || enabling)return;
  resetKeys();vectorRun=null;sim=demo;epoch++;clear();note='';ctl={};demoOn=true;
  document.body.classList.toggle('sim',sim);pressed($('live'),!sim);pressed($('sim'),sim);
  if(sim){
    $('cam0').src='/side.jpg';$('cam1').src='/wrist.jpg';pictures(true);
    $('fps').textContent='静态参考图';$('latency').textContent='模拟数据';$('sync').textContent='未连接真机';
  }else poll(epoch);
  render();
}
$('sim').onclick=()=>mode(true);$('live').onclick=()=>mode(false);
async function poll(run){
  const start=performance.now();
  try{
    const r=await fetch('/frame?'+id,{headers,signal:AbortSignal.timeout(1600)});
    const d=await r.json();
    if(run!==epoch)return;
    if(!recBusy && d.recording)rec=d.recording;
    const before=ctl;ctl=d.control;
    if(ctl.mine&&ctl.phase==='ready'&&ctl.retry&&!ctl.pending)arming=false;
    if(ctl.phase==='active'&&ctl.mine&&ctl.paused){
      retrying=true;resetKeys();vectorRun=null;
    }
    if(!ctl.mine){retrying=false;lastPulse=0}
    if(vectorRun && (!ctl.mine || ctl.serial>=vectorRun.serial))vectorRun=null;
    if(ctl.phase==='active'||(before.mine&&!ctl.mine)||(enabling&&!starting&&!ctl.busy&&ctl.phase==='fault')){
      enabling=arming=false;
      if(ctl.phase==='fault')note=ctl.startup?'控制器未启动 · '+ctl.reason:['session timeout','video timeout'].includes(ctl.reason)?
        '连接持续中断，重试后已退出。请确认机械臂状态后重新启用点动。':'控制已退出 · '+ctl.reason;
    }
    if(d.images){
      id=d.id;last=performance.now();times.push(last);times=times.filter(t=>last-t<2000);
      names.forEach((_,i)=>$('cam'+i).src='data:image/jpeg;base64,'+d.images[i]);
      pictures(true);
      $('fps').textContent=times.length<2?'— FPS':((times.length-1)*1000/(last-times[0])).toFixed(1)+' FPS';
      $('latency').textContent='帧龄约 '+Math.round(d.age+(last-start)/2)+' ms';
      $('sync').textContent='双摄间隔 '+d.skew+' ms';
      $('time').textContent=new Date().toLocaleTimeString('zh-CN',{hour12:false});
    }else if(!d.raw){clear()}
    state=d;
  }catch{if(run!==epoch)return;clear()}
  render();
  setTimeout(()=>poll(run),Math.max(15,85-(performance.now()-start)));
}
setInterval(()=>{if(!sim&&last&&performance.now()-last>1100){clear();render()}},250);
let rec={phase:'idle'}, recBusy=false,recError='';
function renderRecording(){
  const on=rec.phase==='recording',saving=rec.phase==='saving';
  const seconds=Math.floor((rec.elapsed||0)/1000);
  const clock=[Math.floor(seconds/60),seconds%60].map(x=>String(x).padStart(2,'0')).join(':');
  $('record').disabled=sim||recBusy||saving||(!on&&!state.raw);
  $('record').classList.toggle('recording',on);
  $('record').title=sim?'真机模式下可录制双摄画面':on?'结束录像并保存到 Mac':'录制侧面和腕部画面，保存六轴数据和指令';
  $('recLabel').textContent=on?'停止 '+clock:saving?'保存中…':'开始录像';
  let text='';
  if(on)text=(rec.mine?'正在录像':'其他窗口正在录像')+' · 左侧面 / 右腕部 · '+rec.frames+' 帧'+(!state.raw?' · 等待画面恢复':'');
  if(saving)text='正在保存视频和关节数据…';
  if(rec.phase==='saved')text='已保存 · '+clock+' · '+rec.frames+' 帧 · '+rec.name;
  if(rec.phase==='error')text='录像失败 · '+rec.error;
  if(rec.dropped)text+=' · 丢弃 '+rec.dropped+' 帧';
  const notice=$('recText');
  if(notice.textContent!==(recError||text))notice.textContent=recError||text;
  notice.className=recError||rec.phase==='error'?'bad':on?'':'good';
  $('recResult').hidden=sim||!(recError||text);
  $('recFolder').hidden=rec.phase!=='saved'&&rec.phase!=='error';
}
async function recordAction(op){
  if(recBusy)return;
  recBusy=true;recError='';render();
  try{
    const r=await fetch('/recording',{method:'POST',headers,keepalive:op==='stop',body:JSON.stringify({op,name:rec.name})});
    const data=await r.json();
    if(!r.ok)throw Error(data.error||'录像操作失败');
    rec=data;
  }catch(e){recError='录像操作未确认 · '+e.message}
  finally{recBusy=false;render()}
}
$('record').onclick=()=>recordAction(rec.phase==='recording'?'stop':'start');
$('recFolder').onclick=()=>recordAction('show');
window.addEventListener('pagehide',()=>{if(rec.mine&&rec.phase==='recording')recordAction('stop')});
clear();render();poll(epoch);
