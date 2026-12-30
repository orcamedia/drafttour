// Make every file in the project's output folder. Only Studio can do this, with the same code as build.py.
const buildKinds=[ // heading, what it is for, which files. The first match wins
  ['For your client','Interactive tour',/-tour\.html$/],
  ['For your client','360° tour · every room as a picture to look around in',/-360\.html$/],
  ['For your client','Client packet · plans, areas, furniture and tour in one file',/-packet\.html$/],
  ['For your client','Review tour · the client can pin comments and sign off',/-review\.html$/],
  ['For your client','Sales plan · in colour and furnished, with room sizes and areas',/-sales-plan(-[a-z0-9-]+)?\.pdf$/],
  ['For your client','Picture of the sales plan',/-sales-plan(-[a-z0-9-]+)?\.png$/],
  ['Room schedule','Printable room schedule',/-room-schedule\.pdf$/],
  ['Room schedule','Spreadsheet',/-room-schedule\.csv$/],
  ['Room schedule','Picture',/-room-schedule(-\d+)?\.png$/],
  ['Doors and windows','Printable door and window schedule · its marks are on the floor plan',/-door-window-schedule\.pdf$/],
  ['Doors and windows','Spreadsheet for quotes and orders',/-door-window-schedule\.csv$/],
  ['Doors and windows','Picture',/-door-window-schedule(-\d+)?\.png$/],
  ['Kitchens and cabinets','Elevations of every wall · print at 100%',/-elevations\.pdf$/],
  ['Kitchens and cabinets','Elevations for CAD',/-elevations\.dxf$/],
  ['Kitchens and cabinets','Picture of the elevations',/-elevations(-\d+)?\.png$/],
  ['Kitchens and cabinets','Sockets and water points on every wall · print at 100%',/-services\.pdf$/],
  ['Kitchens and cabinets','Sockets and water points for CAD',/-services\.dxf$/],
  ['Kitchens and cabinets','Picture of the sockets and water points',/-services(-\d+)?\.png$/],
  ['Kitchens and cabinets','Printable cabinet list',/-cabinet-list\.pdf$/],
  ['Kitchens and cabinets','Spreadsheet for quotes and orders',/-cabinet-list\.csv$/],
  ['Kitchens and cabinets','Picture of the cabinet list',/-cabinet-list(-\d+)?\.png$/],
  ['Drawings','Site plan · the building on its plot, with the garden, the pools and the areas',/-site-plan\.pdf$/],
  ['Drawings','Site plan for CAD',/-site-plan\.dxf$/],
  ['Drawings','Picture of the site plan',/-site-plan\.png$/],
  ['Drawings','Garden schedule · plants, lights, paving, fence, pools and furniture',/-garden-schedule\.pdf$/],
  ['Drawings','Spreadsheet of the garden, for quotes and orders',/-garden-schedule\.csv$/],
  ['Drawings','Picture of the garden schedule',/-garden-schedule(-\d+)?\.png$/],
  ['Drawings','Sections · the building cut from the ground to the roof',/-sections\.pdf$/],
  ['Drawings','Sections for CAD',/-sections\.dxf$/],
  ['Drawings','Picture of the sections',/-sections(-\d+)?\.png$/],
  ['Drawings','A3 sheet · print at 100%',/\.pdf$/],
  ['Drawings','Editable CAD drawing',/\.dxf$/],
  ['For you','Your plan in red over the original drawing',/^check-against-original.*\.png$/],
  ['Drawings','Picture of the sheet',/\.png$/]
];
function buildRow(file,use){
  const row=document.createElement('div'),label=document.createElement('span'),small=document.createElement('small');
  const url='/p/'+encodeURIComponent(DATA.studio.folder)+'/output/'+encodeURIComponent(file.name);
  row.className='built';
  small.textContent=file.name+' · '+(file.size<1048576?Math.max(1,Math.round(file.size/1024))+' KB':(file.size/1048576).toFixed(1)+' MB');
  label.append(use,small);row.append(label);
  const link=(text,set)=>{const a=document.createElement('a');a.href=url;a.textContent=text;a.setAttribute('aria-label',text+' '+file.name);Object.assign(a,set);row.append(a);};
  if(/\.(html|pdf|png)$/.test(file.name)) link('Open',{target:'_blank',rel:'noopener'});
  link('Download',{download:file.name});
  return row;
}
function showBuilt(result){
  const groups=new Map(['For your client','Drawings','Doors and windows','Kitchens and cabinets','Room schedule','For you'].map(k=>[k,[]]));
  for(const file of result.files){
    const at=buildKinds.findIndex(k=>k[2].test(file.name));
    const [heading,use]=buildKinds[at]||['For you',file.name];
    groups.get(heading).push([at,file,use]);
  }
  for(const [heading,rows] of groups){
    if(!rows.length) continue;
    const title=document.createElement('h3');
    title.textContent=heading;
    $('buildList').append(title,...rows.sort((a,b)=>a[0]-b[0]).map(([,file,use])=>buildRow(file,use)));
  }
  const checks=[...result.warnings];
  if(result.stale) checks.push('The tour has simple light, because the layout or lighting changed since its realistic light was made. Choose Lighting, then Make realistic light.');
  $('buildChecks').hidden=!checks.length;
  $('buildChecks').querySelector('ul').replaceChildren(...checks.map(text=>{const li=document.createElement('li');li.textContent=text;return li;}));
  $('buildStatus').textContent=result.files.length+' files are ready. Sheets are at 1:'+result.scale+'. The tour has '+(result.baked?'realistic':'simple')+' light.';
  $('buildTests').hidden=false;
  $('buildFolder').textContent='Saved in '+result.folder;
}
// The 360° tour takes minutes, so it is made after the other files, as work that goes on while one edits.
let aroundHeard=null; // told how that work goes, by the window that shows it
function setupAround(){ // returns what to do when a build starts, and when its files are there
  const too=$('aroundToo'),quality=$('aroundQuality'),now=$('aroundNow'),says=(...lines)=>$('aroundStatus').replaceChildren(...lines.filter(Boolean).map(line=>Object.assign(document.createElement('span'),{textContent:line})));
  const slow=DATA.studio.slow?'Without Blender this PC draws the pictures on its processor, which can take minutes for each. Start with Preview.':'';
  let ready=false,making=false,older=false;               // older: the files were built again since that work started
  $('buildAround').hidden=!!DATA.studio.off?.includes('render');
  too.checked=localStorage.getItem('drafttour-360')==='yes';
  quality.value=localStorage.getItem('drafttour-360-quality')||'standard';
  if(!quality.value) quality.value='standard';
  function shows(){
    quality.hidden=!too.checked;
    quality.disabled=making;
    now.hidden=!too.checked||!ready||making;
  }
  async function make(){
    making=true;older=false;shows();
    try{
      if(jobRuns()) throw Error('Studio is busy with “'+jobSeen.title+'”. Wait until it is ready.');
      aroundHeard=heard;
      await startJob('render',{draft:yaml(false),room:'',kind:'tour',quality:quality.value},true);
    }catch(error){aroundHeard=null;making=false;says(error.message);shows();}
  }
  function heard(job){
    if(['running','stopping'].includes(job.state)) return says((older?'Making the 360° tour of the plan as it was before':'Making the 360° tour')+' · '+Math.floor(job.part*100)+'%'+jobLeft(job),'You can close this window and go on editing.');
    aroundHeard=null;making=false;
    says(job.state==='done'?'The 360° tour is ready.':job.state==='failed'?job.error:'Stopped.');
    if(job.state==='done'&&ready){
      const row=buildRow({name:job.result.file,size:job.result.size},buildKinds.find(k=>k[2].test(job.result.file))[1]);
      const last=[...$('buildList').children].findIndex((e,i)=>i&&e.tagName==='H3');
      $('buildList').insertBefore(row,$('buildList').children[last]||null);   // at the end of what is for the client
    }
    shows();
    if(job.state==='done') now.hidden=true;
  }
  too.onchange=()=>{localStorage.setItem('drafttour-360',too.checked?'yes':'');if(!making) says(too.checked&&!ready?'It starts when the other files are ready.':'',too.checked?slow:'');shows();};
  quality.onchange=()=>{localStorage.setItem('drafttour-360-quality',quality.value);shows();};
  now.onclick=make;
  return {
    starts(){ready=false;if(!making) says(too.checked?'It starts when the other files are ready.':'',too.checked?slow:'');shows();},
    ends(built){
      ready=built;
      if(!built&&!making) says('');
      shows();
      if(built&&too.checked&&!$('buildAround').hidden){
        if(making){older=true;says('Making the 360° tour of the plan as it was before');}
        else make();
      }
    }
  };
}
function setupBuild(){
  const dialog=$('buildDialog');
  $('buildFiles').hidden=!savable();
  if(!savable()) return;
  const around=setupAround();
  let busy=false;
  dialog.oncancel=e=>{if(busy) e.preventDefault();};
  $('closeBuild').onclick=()=>dialog.close();
  $('buildFiles').onclick=async()=>{
    await saveSettled();
    if(busy||dragging()||dialog.open) return;
    if(walking) stopSteps();
    // The files always belong to the saved plan. An example becomes a project of your own first.
    if((copies()?DATA.studio.example||unsaved():unsaved())&&!await savePlan()) return;
    busy=$('closeBuild').disabled=true;
    $('buildList').replaceChildren();
    $('buildChecks').hidden=$('buildTests').hidden=true;
    $('buildFolder').textContent='';
    $('buildStatus').textContent='Making the drawings, room schedule and tours…';
    around.starts();
    dialog.showModal();
    let built=false;
    try{
      const response=await studioRequest('build',JSON.stringify({version:DATA.studio.version})).catch(e=>{throw e instanceof TypeError?Error('Studio is not running. Start it again, then build.'):e;});
      showBuilt(await response.json());
      built=true;
    }catch(e){$('buildStatus').textContent=e.message;}
    finally{busy=$('closeBuild').disabled=false;around.ends(built);}
  };
}
