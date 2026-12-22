// Save into the project folder. Only Studio can do this: an editor opened from disk exports a draft.
const savable=()=>!!DATA.studio?.save;
let savedStep, saving=false;
const copies=()=>!!(DATA.studio.example||DATA.studio.locked); // this page cannot change the project itself
const unsaved=()=>past.at(-1)!==savedStep;
function saveButton(){
  if(!savable()) return;
  $('save').textContent=saving?'Saving…':copies()?'Save a copy':unsaved()?'Save':'Saved';
  $('save').disabled=saving||!copies()&&!unsaved();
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
async function savePlan({force=false,name}={}){
  if(saving||drag) return;
  if(copies()&&!name)
    return saveNote('Save a copy',DATA.studio.example?'This is an example, so it stays as it is. Your version becomes a new project.':'Someone else is editing this project, or it changed since you opened it. Your version becomes a new project.',{name:DATA.studio.example?'My '+all.name:all.name+' copy',ask:'Create project',action:()=>savePlan({name:$('saveName').value})});
  lightGesture=finishGesture=null; // a slider that is still moving starts a new step
  const draft=yaml(),step=past.at(-1);
  saving=true;saveButton();
  try{
    const response=await fetch(name?'/copy':'/save',{method:'POST',headers:{'X-Studio':DATA.studio.token,'X-Page':DATA.studio.page||'','Content-Type':'text/plain'},
      body:JSON.stringify(name?{name,draft}:{draft,version:DATA.studio.version,force})}).catch(()=>{throw Error('Studio is not running. Choose Export YAML to keep your changes, then start Studio again.');});
    if(response.status===409) return saveNote('The plan changed on disk',await response.text()+' Replace it with this version? The other version is kept in the backups folder.',{ask:'Replace it',action:()=>savePlan({force:true})});
    if(response.status===423) checkSeat();
    if(!response.ok) throw Error(await response.text());
    const result=await response.json();
    saved=draft;
    if(name){location.href='/p/'+encodeURIComponent(result.folder)+'/';return;}
    DATA.studio.version=result.version;
    savedStep=step;
    $('hint').textContent='Saved to '+DATA.studio.folder+'/plan.yaml'+(result.backup?' · Earlier version kept in backups':'');
    return true;
  }catch(e){saveNote('Not saved',e.message);}
  finally{saving=false;saveButton();}
}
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
