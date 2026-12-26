// On a team's server one person at a time changes a project. Everybody else can look, and save a copy.
function setupSeat(){
  if(!DATA.studio?.team) return;
  $('publishTour').hidden=true; // it needs one person's GitHub account
  const dialog=$('seatDialog'),pill=$('seatPill'),page=DATA.studio.page;
  let timer=null,had=false,was='',staying=false;
  // A page that loads itself again keeps its seat, and the new one takes it over. Otherwise somebody else could get it in between
  try{was=sessionStorage.getItem('drafttour.seat')||'';sessionStorage.removeItem('drafttour.seat');}catch{}
  reloadPage=()=>{
    if(DATA.studio.locked===false) try{sessionStorage.setItem('drafttour.seat',page);staying=true;setTimeout(()=>{staying=false;},5000);}catch{}   // the timer is for a reload that was called off
    location.reload();
  };
  async function ask(extra={}){
    clearTimeout(timer);
    try{
      const seat=await (await studioRequest('seat',JSON.stringify({version:DATA.studio.version,...(was&&{was}),...extra}))).json();was='';
      const locked=!seat.mine,before=!!DATA.studio.locked,mine=seat.who===DATA.studio.team;
      const who=mine?'You':seat.who;
      DATA.studio.locked=locked;
      pill.hidden=!locked;
      $('seatTake').hidden=!seat.who;
      $('seatReload').hidden=!!seat.who;
      if(locked){
        pill.textContent=!seat.who?'Reload to edit':mine?'Open in another window':who+' is editing';
        $('seatHeading').textContent=!seat.who?'This project has changed':mine?'You have this project open in another window':who+(had?' took over editing':' is editing this project');
        $('seatText').textContent=seat.who?'You can look around, build tours and try things. To keep changes, save them as a copy. You can also take over; '+(mine?'the other window':who)+' can then no longer save to this project.'
          :'Someone saved it after you opened it. Reload the page to edit the newest version. To keep changes you made here, save them as a copy first.';
        if(!before&&!document.querySelector('dialog[open]')&&!dragging()&&!walking) dialog.showModal();
      }else{
        had=true;
        if(dialog.open) dialog.close();
        // Taken over from someone who saved meanwhile: show the newest plan. With changes of one's own, saving asks first.
        if(extra.take&&seat.version!==DATA.studio.version&&!unsaved()) return void reloadPage();
      }
      saveButton();
    }catch{} // saving says what is wrong
    timer=setTimeout(ask,20000);
  }
  checkSeat=ask;
  dialog.onkeydown=e=>e.stopPropagation();
  pill.onclick=()=>{if(!dialog.open) dialog.showModal();};
  $('closeSeat').onclick=()=>dialog.close();
  $('seatTake').onclick=()=>ask({take:true});
  $('seatReload').onclick=()=>location.reload();
  window.addEventListener('pagehide',()=>{if(!staying) fetch('/seat-leave',{method:'POST',keepalive:true,headers:{'X-Studio':DATA.studio.token,'X-Page':page,'Content-Type':'text/plain'},body:'{}'}).catch(()=>{});});
  window.addEventListener('pageshow',e=>{if(e.persisted) ask();});
  document.addEventListener('visibilitychange',()=>{if(!document.hidden) ask();});
  ask();
}
let checkSeat=()=>{}, reloadPage=()=>location.reload();
