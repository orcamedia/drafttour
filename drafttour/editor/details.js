// Name, date, language, notes and the firm on this project. A project uses the whole firm profile, or has details of its own.
const sameJson=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
function brandNow(){ // what a tour made in this window shows
  if(sameJson(all.brand,raw.brand)) return DATA.brand||{};
  if(!all.brand) return DATA.firm||{};
  const logo=all.brand.logo||'';
  return {...all.brand,logo:logo.startsWith('data:')?logo:logo&&logo===raw.brand?.logo?DATA.brand.logo:''};
}
function setupDetails(){
  const dialog=$('detailsDialog'),firm=DATA.firm||{};
  let logo,shown,noted; // the value for plan.yaml, and the picture of it. noted: the notes as they were
  const tidy=s=>s.split(/\s+/).filter(Boolean).join(' ');
  const markOf=m=>({...(m.firm?{firm:m.firm}:{}),...(m.logo?{logo:m.logo}:{}),...(m.disclaimer?{disclaimer:m.disclaimer}:{}),site_check:m.site_check!==false});
  function show(){
    const own=$('detailBrand').value==='own';
    $('ownBrand').hidden=!own;
    $('firmNow').hidden=own;
    $('firmNow').textContent=firm.firm||firm.logo||firm.disclaimer?'Uses '+(firm.firm||'your firm profile')+'. Change it for all projects on the Projects page.':
      'No firm profile yet. Set your name and logo once on the Projects page.';
    $('detailLogoShow').hidden=$('detailNoLogo').hidden=!shown;
    if(shown) $('detailLogoShow').src=shown;
  }
  function fill(mark,value){
    $('detailFirm').value=mark.firm||'';
    $('detailDisclaimer').value=mark.disclaimer||'';
    $('detailCheck').checked=mark.site_check!==false;
    logo=value||'';shown=mark.logo||'';
  }
  $('openDetails').onclick=()=>{
    if(dragging()||dialog.open) return;
    if(walking) stopSteps();
    $('detailError').textContent='';
    $('detailName').value=all.name;
    $('detailDate').value=all.date??'';
    $('detailLanguage').value=all.language||'en';
    noted=$('detailNotes').value=(all.notes||[]).join('\n');
    $('detailBrand').value=all.brand?'own':'firm';
    // Start from the firm's details, so that only the difference has to be typed.
    if(all.brand) fill(brandNow(),all.brand.logo); else fill(firm,firm.logo);
    show();
    dialog.showModal();
  };
  $('detailLanguage').innerHTML=(DATA.languages||[['en','English']]).map(([code,name])=>`<option value="${code}" lang="${code}">${name}</option>`).join('');
  dialog.onkeydown=e=>e.stopPropagation();
  $('detailBrand').onchange=show;
  $('detailPick').onclick=()=>$('detailLogo').click();
  $('detailLogo').onchange=async e=>{
    const file=e.target.files[0];
    e.target.value='';
    if(!file) return;
    $('detailError').textContent='';
    try{logo=shown=await logoPicture(file);show();}
    catch(error){$('detailError').textContent=error.message;}
  };
  $('detailNoLogo').onclick=()=>{logo=shown='';show();};
  $('detailCancel').onclick=()=>dialog.close();
  $('detailsForm').onsubmit=e=>{
    e.preventDefault();
    const name=tidy($('detailName').value),date=$('detailDate').value.trim(),notes=$('detailNotes').value.split('\n').map(s=>s.trim()).filter(Boolean);
    if(!name){$('detailError').textContent='Give the project a name.';return;}
    let mark;
    if($('detailBrand').value==='own'){
      const firmName=tidy($('detailFirm').value),disclaimer=tidy($('detailDisclaimer').value);
      mark=markOf({firm:firmName,logo,disclaimer,site_check:$('detailCheck').checked});
      if(all.brand&&sameJson(mark,markOf(all.brand))) mark=all.brand; // nothing changed, so leave its text alone
    }
    const next={name:name===String(all.name)?all.name:name,date:date===String(all.date??'')?all.date:date||undefined,
      language:$('detailLanguage').value===(all.language||'en')?all.language:$('detailLanguage').value,
      notes:$('detailNotes').value===noted?all.notes:notes.length?notes:undefined,brand:mark};
    if(Object.keys(next).some(k=>!sameJson(next[k],all[k]))) edit(()=>{
      for(const k in next) if(next[k]===undefined) delete all[k]; else all[k]=next[k];
    });
    dialog.close();
  };
}
