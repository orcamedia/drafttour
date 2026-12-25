// Save into the project folder. Only Studio can do this: an editor opened from disk exports a draft.
const savable=()=>!!DATA.studio?.save;
let savedStep, saving=false;
const copies=()=>!!(DATA.studio.example||DATA.studio.locked); // this page cannot change the project itself
const unsaved=()=>past.at(-1)!==savedStep;
// Autosave writes the plan a moment after the last change. Not an example or a project somebody else edits, which only take a copy, and
// not a draft that was opened over the project, until it is saved by hand once. It never asks: what went wrong is on the button, and Save by hand says more.
const AUTOSAVE={wait:2000,again:15000};
let autosave=true, autosaveTimer=null, notSaved=null;       // notSaved: the step that could not be saved, and why
const autosaves=()=>autosave&&savable()&&!copies()&&!DATA.studio.draft;
function saveSoon(){
  clearTimeout(autosaveTimer);
  if(!autosaves()||saving||!unsaved()||notSaved&&notSaved.step===past.at(-1)) return;
  autosaveTimer=setTimeout(()=>dragging()?saveSoon():savePlan({auto:true}),AUTOSAVE.wait);
}
function couldNotSave(step,why,again){
  notSaved={step,why};
  $('hint').textContent='Not saved · '+why;
  if(again) setTimeout(()=>{if(notSaved&&notSaved.step===step){notSaved=null;saveButton();}},AUTOSAVE.again);
}
function saveButton(){
  if(!savable()) return;
  if(!unsaved()) notSaved=null;
  $('save').textContent=saving?'Saving…':copies()?'Save a copy':notSaved?'Not saved':unsaved()?'Save':'Saved';
  $('save').disabled=saving||!copies()&&!unsaved();
  $('save').title=notSaved?.why||'';
  $('autosaveRow').hidden=copies();
  saveSoon();
}
function saveNote(heading,text,{name='',ask='',action}={}){
  $('saveHeading').textContent=heading;
  $('saveText').textContent=text;
  $('saveNameField').hidden=!name;
  $('saveName').value=name;
  $('saveGo').hidden=!action;
  $('saveGo').textContent=ask;
  $('saveForm').onsubmit=e=>{e.preventDefault();$('saveDialog').close();action?.();};
  if(!$('saveDialog').open) $('saveDialog').showModal();
  if(name) $('saveName').select();
}
// True once the plan is in plan.yaml. Otherwise a dialog says why not.
async function savePlan({force=false,name,auto=false}={}){
  if(saving||dragging()) return;
  if(copies()&&!name)
    return saveNote('Save a copy',DATA.studio.example?'This is an example, so it stays as it is. Your version becomes a new project.':'Someone else is editing this project, or it changed since you opened it. Your version becomes a new project.',{name:DATA.studio.example?'My '+all.name:all.name+' copy',ask:'Create project',action:()=>savePlan({name:$('saveName').value})});
  lightGesture=finishGesture=null; // a slider that is still moving starts a new step
  const draft=yaml(),step=past.at(-1);
  saving=true;saveButton();
  try{
    const response=await fetch(name?'/copy':'/save',{method:'POST',headers:{'X-Studio':DATA.studio.token,'X-Page':DATA.studio.page||'','Content-Type':'text/plain'},
      body:JSON.stringify(name?{name,draft}:{draft,version:DATA.studio.version,force,auto})}).catch(()=>{throw Object.assign(Error('Studio is not running. Choose Export YAML to keep your changes, then start Studio again.'),{again:true});});
    if(auto&&response.status===409) return couldNotSave(step,'The plan changed on disk. Choose Not saved to decide which version to keep.');
    if(response.status===409) return saveNote('The plan changed on disk',await response.text()+' Replace it with this version? The other version is kept in the backups folder.',{ask:'Replace it',action:()=>savePlan({force:true})});
    if(response.status===423) checkSeat();
    if(!response.ok) throw Error(await response.text());
    const result=await response.json();
    saved=draft;
    if(name){location.href='/p/'+encodeURIComponent(result.folder)+'/';return;}
    DATA.studio.version=result.version;
    savedStep=step;
    DATA.studio.draft=false;notSaved=null;
    if(!auto) $('hint').textContent='Saved to '+DATA.studio.folder+'/plan.yaml'+(result.backup?' · Earlier version kept in backups':'');
    return true;
  }catch(e){if(auto) couldNotSave(step,e.message,e.again);else saveNote('Not saved',e.message);}
  finally{saving=false;saveButton();}
}
// Wait for a save that is under way, so that a click on Build files right after a change is not lost.
async function saveSettled(){while(saving) await new Promise(done=>setTimeout(done,50));}
async function openDrawing(){ // the drawing that was chosen on the start screen
  try{
    const response=await studioRequest('drawing','{}'),bytes=await response.blob();
    await loadImport([new File([bytes],String(DATA.name).replaceAll('/',' ')+DATA.studio.drawing)]);
  }catch(e){$('hint').textContent='Could not open the drawing. Choose Import to add it.';}
}
function setupSave(){
  $('save').hidden=$('home').hidden=!savable();
  if(!savable()) return;
  if(DATA.studio.draft) savedStep={}; // opened with --draft: not in plan.yaml yet
  $('save').onclick=()=>savePlan();
  try{autosave=localStorage.getItem('drafttour.autosave')!=='off';}catch{}
  $('autosave').checked=autosave;
  $('autosave').onchange=()=>{
    autosave=$('autosave').checked;
    try{if(autosave) localStorage.removeItem('drafttour.autosave');else localStorage.setItem('drafttour.autosave','off');}catch{}
    $('hint').textContent=autosave?'Changes are saved automatically':'Autosave is off · Choose Save to keep your changes';
    saveButton();
  };
  const now=()=>{if(autosaves()&&unsaved()&&!notSaved&&!dragging()) return savePlan({auto:true});};
  document.addEventListener('visibilitychange',()=>{if(document.hidden) now();});   // another tab or program: do not wait
  window.addEventListener('beforeunload',now);
  $('home').onclick=async e=>{
    if(e.metaKey||e.ctrlKey||e.shiftKey||!autosaves()||!unsaved()&&!saving) return;
    e.preventDefault();
    await saveSettled();await now();
    location.href=$('home').href;                          // still asks when something could not be saved
  };
  $('closeSave').onclick=()=>$('saveDialog').close();
  window.addEventListener('keydown',e=>{
    if((e.metaKey||e.ctrlKey)&&!e.shiftKey&&!e.altKey&&e.key.toLowerCase()==='s'){
      e.preventDefault();
      if(!$('save').disabled&&!document.querySelector('dialog[open]')) savePlan();
    }
  });
  saveButton();
  if(DATA.studio.drawing) openDrawing();
}
