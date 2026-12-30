// Work that takes minutes runs in Studio while you go on editing. One window shows how far it is and can stop it.
let jobSeen=null; // the last answer of Studio
const jobRuns=()=>['running','stopping'].includes(jobSeen?.state);
function jobTime(s){return s<60?s+' s':Math.floor(s/60)+' min '+(s%60)+' s';}
function jobLeft({part,seconds}){
  if(part<.08||seconds<8) return '';
  const left=seconds*(1-part)/part;
  return left<50?' · less than a minute left':' · about '+Math.round(left/60+.3)+' min left';
}
function setupJobs(){
  const dialog=$('jobDialog'),says=text=>{$('jobText').textContent=text;};
  let timer=null,gallery,before='';
  function show(job){
    jobSeen=job;
    aroundHeard?.(job);
    const runs=jobRuns();
    $('jobPill').hidden=!runs;
    $('jobPill').textContent=({light:'Realistic light ',check:'Tour check '}[job.kind]||'Pictures ')+Math.floor(job.part*100)+'%';
    $('jobHeading').textContent=job.title;
    $('jobBar').hidden=!runs;
    $('jobBar').value=job.part;
    $('jobStop').hidden=!runs;
    $('jobStop').disabled=job.state==='stopping';
    $('jobKeep').hidden=!runs;
    $('closeJob').textContent=runs?'Continue editing':'Close';
    $('jobGallery').hidden=$('jobBuild').hidden=$('jobProblems').hidden=true;
    if(runs) says(job.state==='stopping'?'Stopping…':job.text+' · '+jobTime(job.seconds)+jobLeft(job));
    else if(job.state==='failed') says(job.error);
    else if(job.state==='cancelled') says('Stopped.'+(job.kind==='light'?' Floors that were ready keep their new light.':job.kind==='check'?'':' No pictures were kept.'));
    else if(job.kind==='light'){
      says('Ready in '+jobTime(job.seconds)+'. Build the files again to use the new light in the tours.');
      $('jobBuild').hidden=false;
    }else if(job.kind==='check'){
      const {problems,folder}=job.result;
      says((problems.length?problems.length+(problems.length===1?' thing':' things')+' to look at:':'Everything works: every room, the guided tour and the phone layout.')+(folder?' Pictures are saved in '+folder+'.':''));
      $('jobProblems').hidden=!problems.length;
      $('jobProblems').replaceChildren(...problems.map(text=>{const li=document.createElement('li');li.textContent=text[0].toUpperCase()+text.slice(1);return li;}));
      $('jobGallery').hidden=!gallery;
    }else if(job.result.tour){
      const {count,night,folder}=job.result;
      says('The 360° tour is ready: '+count+(count===1?' room':' rooms')+(night?', by day and at night.':'.')+(folder?' Saved in '+folder+'.':' Save it to keep it.'));
      $('jobGallery').hidden=!gallery;
    }else{
      says(job.result.count+(job.result.count===1?' picture is':' pictures are')+' ready.'+(job.result.folder?' Saved in '+job.result.folder+'.':' Save the gallery to keep them.'));
      $('jobGallery').hidden=!gallery;
    }
  }
  async function look(){
    clearTimeout(timer);
    try{
      const job=await (await studioRequest('job','{}')).json();
      if(!job.state) return;
      const ended=before==='running'&&!['running','stopping'].includes(job.state);
      if(['render','check'].includes(job.kind)&&job.state==='done'&&ended){
        const blob=await (await studioRequest('gallery','{}')).blob();
        if(gallery) URL.revokeObjectURL(gallery);
        gallery=URL.createObjectURL(blob);
        $('openGallery').href=$('saveGallery').href=gallery;
        $('openGallery').textContent=job.kind==='check'?'Open pictures ↗':'Open gallery ↗';
        $('saveGallery').textContent=job.kind==='check'?'Save report':'Save gallery';
        $('saveGallery').download=job.kind==='check'?'tour-check.html':'room-views.html';
        if(job.result.tour){
          $('openGallery').textContent='Open 360° tour ↗';$('saveGallery').textContent='Save 360° tour';$('saveGallery').download=job.result.file;
          $('sharePano').onclick=()=>{dialog.close();sharePano({id:job.result.tour,blob,name:job.result.file});};
        }
        $('sharePano').hidden=!job.result.tour||!DATA.studio.repo;
      }
      before=['running','stopping'].includes(job.state)?'running':'';
      show(job);
      if(jobRuns()) timer=setTimeout(look,800);
      else if(ended&&!dialog.open&&!document.querySelector('dialog[open]')&&!dragging()&&!walking) dialog.showModal();
      else if(ended&&!dialog.open) $('hint').textContent=job.title+(job.state==='done'?' · Ready':' · '+$('jobText').textContent);
    }catch(error){
      says(error instanceof TypeError?'Studio is not running, so this has stopped. Start it again and reload this page.':error.message);
      aroundHeard?.({state:'failed',error:$('jobText').textContent});
      jobSeen=null;$('jobPill').hidden=$('jobBar').hidden=$('jobStop').hidden=$('jobKeep').hidden=true;$('closeJob').textContent='Close';
    }
  }
  startJob=async(action,job,quiet)=>{ // throws what went wrong. The caller closes its own window first, or shows how it goes itself (quiet)
    const started=await (await studioRequest(action,JSON.stringify(job))).json();
    before='running';
    if(gallery){URL.revokeObjectURL(gallery);gallery=null;}
    show(started);
    if(!quiet&&!dialog.open) dialog.showModal();
    timer=setTimeout(look,500);
  };
  dialog.onkeydown=e=>e.stopPropagation();
  $('jobPill').onclick=()=>{if(!dialog.open) dialog.showModal();};
  $('closeJob').onclick=()=>dialog.close();
  $('jobStop').onclick=async()=>{$('jobStop').disabled=true;says('Stopping…');await studioRequest('stop','{}').catch(()=>{});look();};
  $('jobBuild').onclick=()=>{dialog.close();$('buildFiles').click();};
  if(DATA.studio?.job){before='running';show(DATA.studio.job);look();} // the page was loaded again meanwhile
}
let startJob;

function setupBakes(){
  const dialog=$('bakeDialog'),status=$('bakeStatus');
  $('makeLight').hidden=!savable()||DATA.studio.off?.includes('light');
  if($('makeLight').hidden) return;
  $('makeLight').onclick=async()=>{
    await saveSettled();
    if(dragging()||dialog.open) return;
    if(jobRuns()) return void $('jobDialog').showModal();
    if(walking) stopSteps();
    if((copies()?DATA.studio.example||unsaved():unsaved())&&!await savePlan()) return;
    status.textContent='';
    $('bakeNow').disabled=true;$('bakeNow').textContent='Start';
    dialog.showModal();
    try{
      const {missing,light,slow}=await (await studioRequest('light-check','{}')).json();
      status.textContent=missing||({ready:'This layout already has realistic light. Start only to make it again, for example in better quality.',
        day:'This layout has realistic light by day. Start to make it for the night.',
        old:'The layout or lighting changed since the light was made.',none:'This project has simple light now.'})[light];
      if(slow&&!missing){                                  // on the processor: say so before, and start with the shorter one
        status.textContent=TALK.written(status)+' Without Blender this PC works it out on its processor. A quick look takes several minutes for each floor, and Normal about four times as long. You can go on editing meanwhile.';
        $('bakeQuality').value='quick';
      }
      $('bakeNow').disabled=!!missing;
      if(light==='ready') $('bakeNow').textContent='Make again';
    }catch(error){status.textContent=error.message;}
  };
  dialog.onkeydown=e=>e.stopPropagation();
  $('closeBake').onclick=()=>dialog.close();
  $('bakeNow').onclick=async()=>{
    $('bakeNow').disabled=true;
    try{
      await startJob('light',{version:DATA.studio.version,quality:$('bakeQuality').value});
      dialog.close();
    }catch(error){status.textContent=error.message;$('bakeNow').disabled=false;}
  };
}

// Test a finished tour, or look at it on a headset. Offered for a generated tour and for the built one.
function setupTourTests(){
  const dialog=$('headsetDialog'),off=DATA.studio?.off||[];
  let timer=null;
  function show(state){
    const on=!!state.url;
    $('headsetPill').hidden=$('stopHeadset').hidden=$('headsetHow').hidden=!on;
    $('headsetUrl').textContent=state.url||'';
    $('headsetStatus').textContent=!on?'The tour is not shown any more.':state.visits?'A device has opened the tour.':'Waiting for a device to open it…';
  }
  async function look(){
    clearTimeout(timer);
    try{show(await (await studioRequest('headset-state','{}')).json());}
    catch(error){show({});if(error instanceof TypeError) $('headsetStatus').textContent='Studio is not running, so the tour is not shown any more.';}
    if(dialog.open&&!$('headsetPill').hidden) timer=setTimeout(look,2000);
  }
  for(const [prefix,parent,status,key] of [['tour','tourDialog','tourStatus',()=>tourResult.id],['build','buildDialog','buildStatus',()=>null]]){
    $(prefix+'Check').hidden=!DATA.studio||off.includes('check');
    $(prefix+'Headset').hidden=!DATA.studio||off.includes('headset');
    const act=(button,work)=>{$(button).onclick=async()=>{
      $(button).disabled=true;
      try{await work(key());$(parent).close();}
      catch(error){$(status).textContent=error.message;$(status).scrollIntoView?.({block:'nearest'});}
      finally{$(button).disabled=false;}
    };};
    act(prefix+'Check',id=>startJob('check',{key:id}));
    act(prefix+'Headset',async id=>{show(await (await studioRequest('headset',JSON.stringify({key:id}))).json());dialog.showModal();timer=setTimeout(look,2000);});
  }
  dialog.onkeydown=e=>e.stopPropagation();
  dialog.onclose=()=>clearTimeout(timer);
  $('closeHeadset').onclick=()=>dialog.close();
  $('headsetPill').onclick=()=>{if(!dialog.open) dialog.showModal();look();};
  $('stopHeadset').onclick=async()=>{await studioRequest('headset-stop','{}').catch(()=>{});look();};
  if(DATA.studio?.headset?.url) show(DATA.studio.headset);
}
