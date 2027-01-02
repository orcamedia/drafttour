// The workspace around the plan. Tools stand on a rail at the left. The panel holds what can be added and the project, and the lists that open in its
// place (the furniture library, materials, lighting, floors). The inspector at the right holds what is selected. In a narrow window the panel and the inspector
// share one column, #dock, which scrolls: the inspector comes first there, and the panel while one of its lists is open.
// In a wide window the panel is away, and the plan has its room: the groups of the panel are menus in the bar at the top, and each flies out under its name
// until something in it is chosen. A list still opens as a column beside the plan, and goes when it is closed. The button at the left of the views keeps the
// panel open as a column instead, which is remembered. A page that has no storage can ask for that with window.draftTourPanel='kept', as the tests do.
let panelKept=false,flown=null,flownByHover=false;
const anyList=()=>libraryOpen||materialsOpen||lightingOpen||floorsOpen||checkOpen||guidesOpen;
function closeLists(){
  if(libraryOpen) showFurniture(false);
  if(materialsOpen) showMaterials(false);
  if(lightingOpen) showLighting(false);
  if(floorsOpen) showLevels(false);
  if(checkOpen) showLayoutCheck(false);
  if(guidesOpen) showGuidelines(false);
}
// A list opened or closed: the panel is there while one is open
function panelTop(){
  fly(null);
  showPanel(panelKept||anyList());
  $('panel').scrollTop=0;$('dock').scrollTop=0;
}
// The button that opened a list has the focus again when the list closes. With the panel away, the menu that holds the button has it
function launcher(id){
  const button=$(id);
  if(button.offsetParent) return button;
  const menu=[...$('panelMenus').children].find(m=>$(m.dataset.shows).closest('#properties>*')?.contains(button));
  return menu?.offsetParent?menu:$('stage');
}
function fly(menu){
  flownByHover=false;
  if(flown===menu) return;
  if(flown){
    flown.setAttribute('aria-expanded','false');
    for(const part of $('properties').children) part.classList.remove('flown');
  }
  flown=menu;
  $('dock').classList.toggle('fly',!!menu);
  if(!menu) return;
  const part=$(menu.dataset.shows).closest('#properties>*'),box=menu.getBoundingClientRect();
  part.classList.add('flown');
  menu.setAttribute('aria-expanded','true');
  $('dock').style.setProperty('--fly-top',menu.closest('header').getBoundingClientRect().bottom+'px');
  $('dock').style.setProperty('--fly-left',Math.max(6,Math.min(box.left,innerWidth-300))+'px');
  $('panel').scrollTop=0;
}
const flyStops=()=>[...$('properties').querySelectorAll('.flown :is(button,select,input,summary)')].filter(e=>!e.disabled&&e.offsetParent);
function openPanelMenu(menu){
  if(flown===menu) return fly(null);
  closeLists();                                              // the list that is open gives its place back
  showPanel(false);
  fly(menu);
  flyStops()[0]?.focus({preventScroll:true});
}
function keepPanel(on){
  panelKept=on;
  if(document.documentElement) document.documentElement.dataset.panel=on?'kept':'away';
  try{if(on) localStorage.setItem('drafttour-panel','kept');else localStorage.removeItem('drafttour-panel');}catch{}
  fly(null);
  if(!on) closeLists();
  showPanel(on||anyList());
}
// With the panel away its badges are out of sight, so what waits in the Project menu is said on the name of the menu: problems that the layout check
// found, and comments of the client that are not done. A dot shows it, and the words are in the tip and for a screen reader.
function menuNotes(){
  const menu=$('menuProject'),waits=['layoutBadge','guideBadge','commentsBadge'].map(id=>$(id).textContent).filter(t=>/\d/.test(t));   // a number of things, in any language, not "All done"
  if(!menu?.dataset) return;                                   // a page without a bar, as the tests of the scripts alone have
  menu.dataset.note=waits.length?'yes':'';
  menu.title=waits.join(' · ');
  menu.setAttribute('aria-label',['Project',...waits].join(' · '));
}
function setupPanel(){
  $('panelToggle').onclick=()=>keepPanel($('panelToggle').getAttribute('aria-expanded')!=='true');
  if(!window.matchMedia||!document.documentElement) return;   // the scripts alone, without a page
  const menus=[...$('panelMenus').children];
  panelKept=document.documentElement.dataset.panel==='kept';
  showPanel(panelKept);
  for(const menu of menus){
    // as in a bar of menus: with one open, the next opens under the pointer. A click on it then leaves it open
    menu.onclick=()=>{if(flown===menu&&flownByHover) flownByHover=false;else openPanelMenu(menu);};
    menu.onpointerenter=e=>{if(flown&&flown!==menu&&e.pointerType==='mouse'){openPanelMenu(menu);flownByHover=true;}};
  }
  // what is chosen in a menu closes it. A field, a list to choose from and the comments are worked in, so they stay
  $('properties').addEventListener('click',e=>{
    if(flown&&e.target.closest('button')&&!e.target.closest('#commentsPanel')) fly(null);
  });
  document.addEventListener('pointerdown',e=>{
    if(flown&&!$('panel').contains(e.target)&&!$('panelMenus').contains(e.target)) fly(null);
  },true);
  window.addEventListener('keydown',e=>{
    if(!flown||e.altKey||e.ctrlKey||e.metaKey) return;
    const at=document.activeElement,inMenu=$('panel').contains(at)||$('panelMenus').contains(at);
    if(e.key==='Escape'){
      const menu=flown;
      fly(null);menu.focus();
    }else if(!inMenu||at.matches('select,input,textarea')) return;
    else if(e.key==='ArrowDown'||e.key==='ArrowUp'||e.key==='Home'||e.key==='End'){
      const stops=flyStops(),i=stops.indexOf(at),n=stops.length;
      stops[e.key==='Home'?0:e.key==='End'?n-1:e.key==='ArrowDown'?(i+1)%n:(i<0?n-1:(i+n-1)%n)]?.focus();
    }else if(e.key==='ArrowRight'||e.key==='ArrowLeft'){
      const shown=menus.filter(m=>!m.hidden),i=shown.indexOf(flown),step=(e.key==='ArrowRight')===(getComputedStyle(flown).direction!=='rtl')?1:-1;
      openPanelMenu(shown[(i+step+shown.length)%shown.length]);
    }else return;
    e.preventDefault();e.stopImmediatePropagation();
  },true);
  window.addEventListener('resize',()=>fly(null));
}
// What is selected changed: its fields are at the top of the inspector, so the inspector shows its top. Not while only a value changed,
// or a field far down would jump away under the hand that types in it.
let inspected='';
function showSelected(){
  if(selected===inspected) return;
  inspected=selected;
  if(!selected) return;
  $('inspector').scrollTop=0;
  if(!$('properties').hidden) $('dock').scrollTop=0;
}
// What leaves the editor as a file: the files of the project, the model and the plan. With Studio, which saves the plan itself, and on a small screen they
// are in one menu. Without Studio the plan is kept by exporting it, so that button stays in the bar, where Save is with Studio.
function setupExports(){
  if(!window.matchMedia) return;                              // the scripts alone, without a page: the bar stays as it is written
  const menu=$('exportMenu'),list=$('exportActions');
  const compact=matchMedia('(max-width:750px),(max-width:950px) and (max-height:500px)');
  function show(on){
    menu.setAttribute('aria-expanded',String(on));
    if(!on) return;
    const all=menu.closest('header').getBoundingClientRect(),box=menu.getBoundingClientRect();   // under its button, and inside the window where words read from the right
    list.style.setProperty('--menu-right',Math.max(6,Math.min(all.right-box.right,all.width-226))+'px');
  }
  function arrange(){
    const folded=savable()||compact.matches;
    show(false);
    menu.hidden=!folded;
    if(folded) list.append($('export'));else menu.before($('export'));
  }
  arrange();
  compact.addEventListener('change',arrange);
  menu.onclick=()=>show(menu.getAttribute('aria-expanded')!=='true');
  document.addEventListener('click',e=>{if(e.target!==menu) show(false);});
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape'&&menu.getAttribute('aria-expanded')==='true'){show(false);menu.focus();e.stopPropagation();}
  });
}
// The panel as a column beside the plan, or not. In a narrower window it is always in the column that it shares with the inspector.
function showPanel(on){
  if(on)foldDock(false);
  $('dock').classList.toggle('bare',!on);
  const button=$('panelToggle'),says=on?'Hide the panel':'Show the panel';
  button.setAttribute('aria-expanded',String(on));button.setAttribute('aria-label',says);button.title=says;
}
// Light or dark. The page follows the computer until the button at the foot of the rail is used. The choice is kept for the next visit,
// and choosing what the computer has anyway goes back to following it.
function systemTheme(){
  return typeof matchMedia==='function'&&matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light';
}
function themeNow(){
  return document.documentElement?.dataset.theme||systemTheme();
}
function showTheme(){
  const dark=themeNow()==='dark';
  $('theme').title=dark?'Light mode':'Dark mode';
  $('themeName').textContent=dark?'Light':'Dark';
}
function setTheme(to){
  const follows=to===systemTheme();
  if(follows) delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=to;
  try{if(follows) localStorage.removeItem('drafttour-theme');else localStorage.setItem('drafttour-theme',to);}catch{}
  showTheme();
}
// The button says what a click gives. Called when the page is ready, and again when the computer changes between light and dark.
function watchTheme(){
  showTheme();
  if(typeof matchMedia==='function') matchMedia('(prefers-color-scheme:dark)').addEventListener('change',showTheme);
}
