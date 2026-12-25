// Earlier versions of the plan, from the project's backups folder: when the plan was like this, how it looked and what is different now.
// Going back swaps the file and loads the page again. The plan as it is now goes into the list first, so nothing is lost.
const VERSION_WORDS={walls:'Walls',partitions:'Partitions',doors:'Doors',windows:'Windows',rooms:'Rooms',items:'Furniture',floors:'Floors'};
const versionTime=seconds=>new Date(seconds*1000).toLocaleString(undefined,{weekday:'short',day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'});
const versionSays=({same,counts})=>same?'The same as now':
  Object.entries(counts).map(([k,[then,now]])=>VERSION_WORDS[k]+' '+then+', now '+now).join(' · ')||'As many pieces as now, with other places, sizes or settings';
function versionPicture(s){
  const xs=s.outline.map(p=>p[0]),ys=s.outline.map(p=>p[1]),x=Math.min(...xs),y=Math.min(...ys),box=(w,look)=>`<rect x="${w[0]}" y="${w[1]}" width="${Math.max(0,w[2]-w[0])}" height="${Math.max(0,w[3]-w[1])}" ${look}/>`;
  return `<svg aria-hidden="true" viewBox="${[x,y,Math.max(...xs)-x||1,Math.max(...ys)-y||1].join(' ')}"><polygon points="${s.outline.join(' ')}" fill="#fff"/>`+
    s.items.map(w=>box(w,'fill="#e3dcd2" stroke="#a39d94" stroke-width="14"')).join('')+
    s.walls.map(w=>w.path?`<polyline points="${w.path.join(' ')}" fill="none" stroke="#1d1b19" stroke-width="${w.thick}"/>`:box(w,'fill="#1d1b19"')).join('')+'</svg>';
}
function setupVersions(){
  const dialog=$('versionsDialog'),status=$('versionsStatus'),list=$('versionsList');
  $('openVersions').hidden=!savable()||!!DATA.studio.example;
  if($('openVersions').hidden) return;
  try{ // the page was loaded again after going back
    const when=sessionStorage.getItem('drafttour.version');
    sessionStorage.removeItem('drafttour.version');
    if(when) $('hint').textContent='The plan is as it was on '+versionTime(+when)+' · The one you had is under Earlier versions';
  }catch{}
  let busy=false;
  dialog.onkeydown=e=>e.stopPropagation();
  dialog.oncancel=e=>{if(busy) e.preventDefault();};
  $('closeVersions').onclick=()=>dialog.close();
  async function goBack(v){
    if(busy) return;
    busy=true;dialog.querySelectorAll('button').forEach(b=>{b.disabled=true;});
    status.textContent='Going back…';
    try{
      await studioRequest('restore',JSON.stringify({name:v.name,version:DATA.studio.version}));
      saved=yaml();                                        // nothing to warn about: this plan is in the list now
      try{sessionStorage.setItem('drafttour.version',v.when);}catch{}
      location.reload();
    }catch(e){
      status.textContent=e instanceof TypeError?'Studio is not running. Start it again, then try again.':e.message;
      busy=false;dialog.querySelectorAll('button').forEach(b=>{b.disabled=false;});
    }
  }
  $('openVersions').onclick=async()=>{
    await saveSettled();
    if(dragging()||dialog.open) return;
    if(walking) stopSteps();
    if(!copies()&&unsaved()&&!await savePlan()) return;    // so that the plan as it is now is kept, whatever is chosen
    list.replaceChildren();
    status.textContent='Reading the earlier versions…';
    dialog.showModal();
    try{
      const {versions}=await (await studioRequest('versions','{}')).json();
      status.textContent=!versions.length?'There are none yet. Studio keeps one while you work, and each time you choose Save.':
        copies()?'Someone else is editing this project, so you can only look.':'Choose one to go back to it. The plan as it is now stays in this list.';
      for(const v of versions){
        const row=document.createElement('li'),words=document.createElement('div'),when=document.createElement('b'),info=document.createElement('small'),button=document.createElement('button');
        when.textContent=versionTime(v.when);info.textContent=versionSays(v);
        words.append(when,info);
        row.innerHTML=versionPicture(v.sketch);
        button.type='button';button.textContent='Go back to this';button.setAttribute('aria-label','Go back to '+when.textContent);button.onclick=()=>goBack(v);
        button.hidden=v.same||copies();
        row.append(words,button);list.append(row);
      }
    }catch(e){status.textContent=e instanceof TypeError?'Studio is not running. Start it again, then try again.':e.message;}
  };
}
