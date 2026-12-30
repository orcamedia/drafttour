// A light on a wall: a metal tube with a thinner piece at its foot, as walllights.py has it.
function wallLightPlan(w,l){                              // the tube at the front and the arm that holds it, in mm from the middle
  const r=w/2,z=l/2-r;
  return {svg:'M'+-r+' '+z+'a'+r+' '+r+' 0 1 0 '+w+' 0a'+r+' '+r+' 0 1 0 '+-w+' 0',detail:'M'+-w*.2+' '+(z-r)+'V'+-l/2+'H'+w*.2+'V'+(z-r)+'Z'};
}
function wallLightProblem(a,w,l,ceil){
  const {usual,limits,gap}=DATA.wallLights,size={width:w,depth:l,height:a.height??usual.height},low=a.above_floor??usual.above_floor;
  for(const [k,[min,max]] of Object.entries(limits))if(!Number.isFinite(size[k])||size[k]<min||size[k]>max)return title(k)+' must be between '+min+' and '+max+' mm.';
  if(l<w+gap)return 'The depth must be '+(w+gap)+' mm or more, so that the tube stands off the wall.';
  if(!Number.isFinite(low)||low<0||low+size.height>ceil)return 'It must fit between the floor and the ceiling.';
  return '';
}
function wallLightFields(a){
  const {usual,metals,shines,tones}=DATA.wallLights,words={around:'Up, down and behind',both:'Up and down'};
  const pick=(k,text,list)=>`<label>${text}<select id="wl-${k}">`+list.map(q=>`<option value="${q}"${q===(a[k]||usual[k])?' selected':''}>${words[q]||title(q)}</option>`).join('')+'</select></label>';
  return `<div class="row"><label>Length<input type="number" data-mm id="wl-height" value="${a.height??usual.height}" step="any"></label><label>Above the floor<input type="number" data-mm id="wl-above_floor" value="${a.above_floor??usual.above_floor}" step="any"></label></div>`+
    pick('shine','Shines',shines)+'<div class="row">'+pick('metal','Metal',metals)+pick('tone','Light',tones)+'</div>'+(a.light_file?'':beamField('wl-beam',a.beam))+lightFileField(a)+lampSwitchField(a);
}
function wireWallLight(){
  if(!$('wl-height'))return;
  wireLampSwitch('items',+selected.split('-')[1]);
  const {usual}=DATA.wallLights;
  const set=(k,v)=>edit(()=>{const a=current().obj;if(v===usual[k])delete a[k];else a[k]=v;});
  wireLightFile(()=>current().obj,q=>{plan.items[current().i]=q;});
  for(const k of ['metal','shine','tone','beam'])if($('wl-'+k))$('wl-'+k).onchange=()=>set(k,$('wl-'+k).value);
  for(const k of ['height','above_floor'])$('wl-'+k).onchange=()=>{
    const o=current(),v=$('wl-'+k).valueAsNumber,side=['left','right'].includes(o.obj.face);
    const problem=wallLightProblem({...o.obj,[k]:v},side?o.h:o.w,side?o.w:o.h,M.ceil);
    if(problem){$('wl-'+k).value=o.obj[k]??usual[k];$('hint').textContent=problem;return;}
    set(k,v);
  };
}
