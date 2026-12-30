// The workspace around the plan. Tools stand on a rail at the left. Beside it the panel holds what can be added and the project, and the lists that open in its
// place (the furniture library, materials, lighting, floors). The inspector at the right holds what is selected. In a narrow window the panel and the inspector
// share one column, #dock, which scrolls: the inspector comes first there, and the panel while one of its lists is open.
function panelTop(){
  showPanel(true);
  $('panel').scrollTop=0;$('dock').scrollTop=0;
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
// The panel can be put away for more room to draw. It comes back when the furniture library or another of its lists is asked for.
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
