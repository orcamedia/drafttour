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
    const runs=jobRuns();
    $('jobPill').hidden=!runs;
    $('jobPill').textContent=(job.kind==='light'?'Realistic light ':'Pictures ')+Math.floor(job.part*100)+'%';
    $('jobHeading').textContent=job.title;
    $('jobBar').hidden=!runs;
    $('jobBar').value=job.part;
    $('jobStop').hidden=!runs;
    $('jobStop').disabled=job.state==='stopping';
    $('jobKeep').hidden=!runs;
    $('closeJob').textContent=runs?'Continue editing':'Close';
    $('jobGallery').hidden=$('jobBuild').hidden=true;
    if(runs) says(job.state==='stopping'?'Stopping…':job.text+' · '+jobTime(job.seconds)+jobLeft(job));
    else if(job.state==='failed') says(job.error);
    else if(job.state==='cancelled') says('Stopped.'+(job.kind==='light'?' Floors that were ready keep their new light.':' No pictures were kept.'));
    else if(job.kind==='light'){
      says('Ready in '+jobTime(job.seconds)+'. Build the files again to use the new light in the tours.');
      $('jobBuild').hidden=false;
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
      if(job.kind==='render'&&job.state==='done'&&ended){
        const blob=await (await studioRequest('gallery','{}')).blob();
        if(gallery) URL.revokeObjectURL(gallery);
        gallery=URL.createObjectURL(blob);
        $('openGallery').href=$('saveGallery').href=gallery;
      }
      before=['running','stopping'].includes(job.state)?'running':'';
      show(job);
      if(jobRuns()) timer=setTimeout(look,800);
      else if(ended&&!dialog.open&&!document.querySelector('dialog[open]')&&!drag&&!walking) dialog.showModal();
      else if(ended&&!dialog.open) $('hint').textContent=job.title+(job.state==='done'?' · Ready':' · '+$('jobText').textContent);
    }catch(error){
      says(error instanceof TypeError?'Studio is not running, so this has stopped. Start it again and reload this page.':error.message);
      jobSeen=null;$('jobPill').hidden=$('jobBar').hidden=$('jobStop').hidden=$('jobKeep').hidden=true;$('closeJob').textContent='Close';
    }
  }
  startJob=async(action,job)=>{ // throws what went wrong. The caller closes its own window first
    const started=await (await studioRequest(action,JSON.stringify(job))).json();
    before='running';
    if(gallery){URL.revokeObjectURL(gallery);gallery=null;}
    show(started);
    if(!dialog.open) dialog.showModal();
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
    if(drag||dialog.open) return;
    if(jobRuns()) return void $('jobDialog').showModal();
    if(walking) stopSteps();
    if((DATA.studio.example||unsaved())&&!await savePlan()) return;
    status.textContent='';
    $('bakeNow').disabled=true;$('bakeNow').textContent='Start';
    dialog.showModal();
    try{
      const {missing,light}=await (await studioRequest('light-check','{}')).json();
      status.textContent=missing||({ready:'This layout already has realistic light. Start only to make it again, for example in better quality.',
        old:'The layout or lighting changed since the light was made.',none:'This project has simple light now.'})[light];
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
