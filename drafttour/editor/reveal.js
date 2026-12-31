// The same standalone page is previewed and downloaded. Only the two drawings,
// their names and explicitly shared totals cross the client boundary.
function revealPage(before,after,w,h,index){
  const word=text=>escapeText(TALK.say(text)),floor=word('Floor '+(index+1));
  function panel({label,view,share},side){
    const drawing=designDrawing(view,null,w,h,false,TALK.say).svg.replace('<svg ','<svg xmlns="http://www.w3.org/2000/svg" ');
    const cost=share&&view.estimate;
    const amount=cost?escapeText(cost.currency)+' '+costText(cost.total)+(cost.missing?' · '+word('partial'):''):'';
    return {image:'<img alt="'+side+'" draggable="false" src="data:image/svg+xml;charset=utf-8,'+encodeURIComponent(drawing)+'">',
      title:'<button type="button"><small>'+side+'</small><b dir="auto">'+escapeText(label)+'</b>'+amount+'</button>'};
  }
  const a=panel(before,word('Before')),b=panel(after,word('After'));
  return `<!doctype html><html lang="${escapeText(TALK.now())}" dir="${TALK.right()?'rtl':'ltr'}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${word('Design comparison')} · ${floor}</title>
<style>
*{box-sizing:border-box}body{margin:0;height:100vh;height:100dvh;display:grid;grid-template-rows:auto minmax(0,1fr) auto;font:15px/1.4 system-ui;color:#163c36;background:#faf9f4}
header,footer{display:flex;align-items:center;justify-content:space-between;padding:10px 14px;gap:8px}
button{background:none;border:0;border-radius:10px;text-align:start;color:inherit;font:inherit;max-width:47%;padding:6px;overflow-wrap:anywhere;cursor:pointer}
button:last-child{text-align:end}button:hover,button:focus-visible{background:#e2eee8}small,b{display:block}small{font-size:11px;letter-spacing:.12em;text-transform:uppercase}b{font-size:clamp(15px,2vw,22px)}
main{position:relative;background:#eceae2;overflow:hidden;touch-action:pan-y;cursor:ew-resize;user-select:none;--split:50%}
img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;pointer-events:none;background:#eceae2}img+img{clip-path:inset(0 calc(100% - var(--split)) 0 0)}
i{position:absolute;top:0;bottom:0;left:var(--split);width:3px;background:#166456;transform:translateX(-50%);pointer-events:none}
i:before{content:"‹  ›";position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);background:#166456;color:white;border:2px solid white;border-radius:50%;width:40px;text-align:center;font:600 22px/40px system-ui;box-shadow:0 3px 12px #1235}
footer{font-size:13px;flex-wrap:wrap}input{accent-color:#166456;flex:1;min-width:95px;height:34px}
</style>
<header>${a.title}${b.title}</header>
<main>${b.image}${a.image}<i></i></main>
<footer>${floor}<input dir="ltr" type="range" min="0" max="100" value="50" aria-label="${word('Before visible percentage')}"><span>${word('Drag to compare')}</span></footer>
<script>(${revealControls.toString()})();<\/script></html>`;
}
function revealControls(){
  const labels=document.querySelectorAll('small'),stage=document.querySelector('main'),range=document.querySelector('input');
  const set=n=>{
    range.value=String(Math.max(0,Math.min(100,Math.round(n))));
    stage.style.setProperty('--split',range.value+'%');
    range.setAttribute('aria-valuetext',labels[0].textContent+' '+range.value+'% · '+labels[1].textContent+' '+(100-range.value)+'%');
  };
  range.oninput=()=>set(range.value);
  const [before,after]=document.querySelectorAll('button');
  before.onclick=()=>set(100);
  after.onclick=()=>set(0);
  const move=e=>{
    const {left,width}=stage.getBoundingClientRect();
    if(width)set(100*(e.clientX-left)/width);
  };
  stage.onpointerdown=e=>{
    if(!e.isPrimary||e.button!==0)return;
    stage.setPointerCapture(e.pointerId);
    move(e);
  };
  stage.onpointermove=e=>{if(stage.hasPointerCapture(e.pointerId))move(e);};
  set(50);
}
