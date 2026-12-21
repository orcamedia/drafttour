// Themes expand into ordinary plan fields. No preset catalogue is needed to open a tour.
function interior(name,kind,floor,wall,ceil,oak,fabric,leather,rug,linen,stone,warmth,softness,lamps){
  const finish=(kind,color)=>({...presetFinish(kind),color});
  return {name,finishes:{floor:finish(kind,floor),wall:finish('paint',wall),ceil:finish('paint',ceil)},
    palette:{oak,box:oak,door:oak,oakP:oak,oakD:leather,fabric,leather,rug,linen,stone},
    lighting:{warmth,softness,lamps}};
}
const interiors=[
  interior('Japandi','wood','#c9aa81','#ede7dc','#faf7ef','#b38c60','#aaaf98','#6f513a','#d6c9b5','#f5f0e4','#bbb7ac',.52,.72,.8),
  interior('Nordic','wood','#e1cba9','#eef1ed','#fffcf7','#caaa82','#778e9a','#996441','#dadfdb','#fffdfa','#c2ccca',.25,.76,.72),
  interior('Coastal','wood','#e6d5b9','#e4f0ec','#fffdf5','#cba776','#43888e','#285367','#a8cac2','#fbf8ef','#cddad6',.32,.48,.7),
  interior('Mediterranean','tile','#c47852','#f9efd9','#fff9ec','#aa7443','#efdfbf','#306b88','#d6a26e','#fffaee','#d7c4a4',.64,.24,.8),
  interior('Mid-century','wood','#a56d42','#f7e8ca','#fff5e2','#905331','#cc812b','#6d4029','#53796e','#f9e8c2','#c8b89b',.68,.42,1.12),
  interior('Industrial','concrete','#989792','#bfbdb5','#d4d2cd','#76543f','#444f52','#b2693f','#828787','#d8d2c9','#656564',.34,.36,1.18),
  interior('Art Deco','marble','#e1d9c9','#224944','#f1e7d3','#583d32','#17665f','#bf9247','#963f4e','#f1dfb9','#343533',.72,.5,1.42),
  interior('Minimal','concrete','#dedbd5','#f6f5f2','#ffffff','#bfb6a8','#e3ded6','#373638','#c1bcb4','#fafafa','#aaa9a7',.2,.82,.84)
];

function styleArt({finishes,palette:p}){
  const {wall,floor,ceil}=finishes;
  return `<svg viewBox="0 0 160 94" aria-hidden="true">
    <rect width="160" height="94" fill="${wall.color}"/>
    <path fill="${ceil.color}" d="M0 0h160l-15 6H15z"/>
    <path fill="${floor.color}" d="M0 67h160v27H0z"/>
    <path fill="#000" opacity=".08" d="M0 0l15 6v61L0 78zM160 0l-15 6v61l15 11z"/>
    <path fill="${p.rug}" d="M33 71h94l18 18H15z"/>
    <rect x="52" y="12" width="56" height="29" fill="${p.oak}"/>
    <rect x="54" y="14" width="52" height="25" fill="${p.linen}"/>
    <circle cx="89" cy="24" r="7" fill="${p.leather}"/>
    <path d="M54 39q15-29 42 0" fill="${p.rug}"/>
    <path d="M129 33v35m-6 0h12" stroke="${p.leather}" stroke-width="2"/>
    <path fill="${p.linen}" d="M122 22h14l5 14h-24z"/>
    <rect x="38" y="60" width="80" height="13" rx="2" fill="${p.oak}"/>
    <rect x="36" y="45" width="84" height="22" rx="6" fill="${p.fabric}"/>
    <rect x="31" y="55" width="94" height="14" rx="4" fill="${p.fabric}"/>
    <path fill="#000" opacity=".14" d="M31 62h94v6H31z"/>
    <path fill="${p.leather}" d="M42 50l14-2 2 12-14 2z"/>
    <path fill="${p.linen}" d="M97 48l14 2-2 12-14-2z"/>
    <path stroke="${p.oak}" stroke-width="3" d="M63 72v10m32-10v10"/>
    <ellipse cx="79" cy="72" rx="24" ry="5" fill="${p.stone}"/>
  </svg>`;
}
function themeLevels(){
  return $('styleScope').value==='all'&&all.floors?all.floors:[plan];
}
function themeMatches(style){
  const matches=(current,values)=>Object.entries(values).every(([k,v])=>current?.[k]===v);
  return (!$('styleFurniture').checked||matches(all.palette,style.palette))&&
    (!$('styleLight').checked||matches(all.lighting,style.lighting))&&
    ($('styleScope').value==='keep'||themeLevels().every(level=>
      Object.entries(style.finishes).every(([key,s])=>matches(level.finishes?.[key],s))));
}
function syncThemes(){
  $('styleAll').disabled=!all.floors;
  if(!all.floors&&$('styleScope').value==='all')$('styleScope').value='current';
  const empty=$('styleScope').value==='keep'&&!$('styleFurniture').checked&&!$('styleLight').checked;
  let active;
  interiors.forEach((style,i)=>{
    const card=$('style-'+i);
    card.disabled=empty;
    const chosen=!empty&&themeMatches(style);
    if(chosen)active=style.name;
    card.setAttribute('aria-pressed',String(chosen));
  });
  $('styleHint').textContent=empty?'Choose at least one setting.':
    active?active+' matches the selected settings.':'Tap a style to replace the selected settings. Undo restores them.';
}
function applyTheme(style){
  if(themeMatches(style))return;
  edit(()=>{
    if($('styleScope').value!=='keep'){
      for(const level of themeLevels())level.finishes=structuredClone(style.finishes);
    }
    if($('styleFurniture').checked)all.palette={...all.palette,...style.palette};
    if($('styleLight').checked)all.lighting={...all.lighting,...style.lighting};
    finishGesture=lightGesture=null;
  });
  $('hint').textContent=style.name+' applied · Undo to restore previous settings';
}
function setupThemes(){
  $('styleCards').innerHTML=interiors.map((style,i)=>
    '<button id="style-'+i+'">'+styleArt(style)+style.name+'<small>'+finishPresets[style.finishes.floor.kind][0]+' floor</small></button>').join('');
  interiors.forEach((style,i)=>{$('style-'+i).onclick=()=>applyTheme(style);});
  for(const id of ['styleFurniture','styleLight','styleScope'])$(id).onchange=syncThemes;
}
