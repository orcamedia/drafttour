(()=>{
  const from={x:500,y:500,yaw:Math.PI-.1,pitch:0};
  const to={x:1500,y:500,yaw:-Math.PI+.1,pitch:.2};
  const mid=movieView([from,to],.5);
  assert.equal(mid.x,1000);
  assert.ok(Math.abs(mid.yaw-Math.PI)<1e-6);
  assert.equal(mid.pitch,.1);
  assert.ok(movieView([from,to],.1).x<600);
  assert.equal(blockedMove([from,to],(x,y)=>Math.abs(x-1000)>35),1);
  assert.equal(blockedMove([from,to],()=>true),0);
  const saved=yaml(),dialog=$('movieDialog'),mode=$('movieMove'),start=$('movieStart');
  const click=id=>$(id).click();
  dialog.showModal=()=>dialog.open=true;
  dialog.close=()=>dialog.open=false;
  $('movieSeconds').value='4';
  $('movieSize').value='720';
  $('movieShape').value='wide';
  mode.value='pan';
  walking=true;view={...from};canvas.hidden=false;
  for(const node of [canvas,$('walkUI')])Object.assign(node.classList,{add(){},remove(){}});
  let dimensions=[],stopped=0,rec,revoked=0;
  scene={};
  renderer={setPixelRatio(n){assert.equal(n,1);},setSize(w,h){dimensions=[w,h];}};
  paintWalk=()=>{};
  click('movieOpen');
  assert.ok(start.disabled);
  click('moviePreview');
  events.frame(2000);
  assert.ok(Math.abs(view.yaw-from.yaw-Math.PI/6)<.001);
  events.frame(4100);
  assert.deepEqual(view,from);
  assert.equal(walkMovie.shot(),null);
  assert.ok(dialog.open);
  canvas.captureStream=fps=>{
    assert.equal(fps,30);
    return {getTracks:()=>[{stop:()=>stopped++}]};
  };
  let format='video/webm';
  globalThis.MediaRecorder=class{
    static isTypeSupported(type){return type===format;}
    constructor(stream,options){this.mimeType=options.mimeType;rec=this;}
    start(){this.state='recording';}
    stop(){this.state='inactive';}
    flush(){this.ondataavailable({data:{size:500,type:this.mimeType}});this.onstop();}
  };
  globalThis.URL={createObjectURL:()=>'blob:clip',revokeObjectURL:()=>revoked++};
  globalThis.Blob=class{constructor(parts){this.size=parts[0].size;}};
  mode.value='path';mode.onchange();
  click('movieAdd');
  view={...to};click('movieOpen');click('movieAdd');click('movieOpen');
  canStand=x=>Math.abs(x-1000)>35;
  click('movieStart');
  assert.ok($('movieNotice').textContent.includes('blocked'));
  assert.equal(walkMovie.shot(),null);
  canStand=()=>true;
  click('movieStart');
  assert.deepEqual(dimensions,[1280,720]);
  assert.equal(rec.mimeType,'video/webm');
  events.frame(2000);
  assert.equal(view.x,1000);
  events.frame(4000);
  assert.equal(rec.state,'inactive');
  assert.equal(stopped,0);
  rec.flush();
  assert.equal(stopped,1);
  assert.ok($('movieSave').download.endsWith('.webm'));
  assert.equal($('movieResult').hidden,false);
  format='video/mp4';
  mode.value='walk';mode.onchange();
  $('movieSize').value='1080';
  $('movieShape').value='tall';
  click('movieStart');
  assert.deepEqual(dimensions,[1080,1920]);
  view.x=800;click('movieStop');rec.flush();
  assert.equal(view.x,800);
  assert.equal(stopped,2);
  assert.equal(revoked,1);
  assert.ok($('movieSave').download.endsWith('.mp4'));
  click('movieStart');
  document.hidden=true;events.visibilitychange({});
  rec.flush();
  assert.equal(stopped,3);
  assert.ok(!dialog.open);
  canvas.captureStream=()=>{throw Error('unavailable');};
  click('movieOpen');click('movieStart');
  assert.ok(dialog.open&&$('movieNotice').textContent.includes('could not start'));
  assert.equal(walkMovie.shot(),null);
  Object.assign($('moviePlayer'),{pause(){},load(){},removeAttribute(){}});
  $('movieSave').removeAttribute=()=>{};
  walkMovie.changeProject();
  assert.equal($('movieResult').hidden,true);
  assert.equal(revoked,3);
  assert.equal(yaml(),saved);
  return 'ok';
})()
