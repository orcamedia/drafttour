// The cabinets of a run of units as separate lines of the estimate, with the keys and the lengths of prices() in joinery.py.
const listedNames={base_unit:'Base cabinet',drawer_unit:'Drawer cabinet',sink_unit:'Sink cabinet',tall_unit:'Tall cabinet',wall_unit:'Wall cabinet',filler:'Filler',side_panel:'Side panel',
  wall_filler:'Wall filler',oven_unit:'Oven and hob',tall_oven:'Oven tower',arched_mirror:'Mirror'};
const unitWork=['base_unit','drawer_unit','filler','sink_unit','oven_unit','dishwasher','washing_machine','corner']; // what a worktop lies on
function unitCost(name,w,made={},deep=600){
  const usual={wall_unit:720,wall_filler:720,tall_unit:2220,side_panel:2220,tall_oven:2220}[name];
  w=Math.round(w);deep=Math.round(deep);
  const high=made.height&&made.height!==usual?Math.round(made.height):0,n=cabinetInside(made.with)?0:name==='drawer_unit'?3:w>500?2:1,rest=[],words=[],kind=DATA.cabinetRules.split[name];
  if((made.fronts||n)!==n){rest.push(kind+' '+made.fronts);words.push(made.fronts+' '+(made.fronts===1?kind.slice(0,-1):kind));}
  if(made.drawers){rest.push('over '+made.drawers);words.push(made.drawers===1?'drawer over doors':'two drawers over doors');}
  if(made.niche){rest.push('niche '+Math.round(made.niche));words.push('niche '+Math.round(made.niche));}
  if(made.with){rest.push(made.with);words.push(made.with.replaceAll('_',' '));}
  if(deep!==600){rest.push(deep+' deep');words.push(deep+' deep');}
  return {key:'unit:'+[name+' '+w+(high?'x'+high:''),...rest].join(' '),name:[(listedNames[name]||pieceLabel(name))+' '+w+(high?' × '+high:''),...words].join(' · '),qty:1};
}
function unitSpans(parts,use){ // [start, end] of what lies side by side
  const out=[];
  for(const [name,a,b] of parts){
    if(!use(name)||b-a<.1)continue;
    if(out.length&&Math.abs(out.at(-1)[1]-a)<.1)out.at(-1)[1]=b;else out.push([a,b]);
  }
  return out;
}
function cabinetCosts(item){
  const [x,y,r,b]=item.at,turned=['left','right'].includes(item.face),w=turned?b-y:r-x,l=turned?r-x:b-y;
  const tidy=list=>list?.map(([name,wide,...made])=>[name,Math.round(wide*10)/10,...made]),row=rowOf(item,w,l),run={...item,...row,w,l,units:tidy(row.units),above:tidy(row.above)};
  for(const s of ['left','right'])if(run[s])run[s]={...run[s],units:tidy(run[s].units),above:tidy(run[s].above)};
  if(run.island?.units)run.island={...run.island,units:tidy(run.island.units)};
  const legs=cabinetLegs(run),{D,C}=legs,out=[],metres=(name,long,size)=>out.push({key:'unit:'+name+' '+size,name:pieceLabel(name)+' '+size,qty:Math.round(long/10)/100});
  const shut=(above,last,wide)=>{ // [start, height] of the wall cabinet that is carried on into the corner
    if(!above?.length||last&&reach(above)<=wide-1)return null;
    const u=last?above.at(-1):above[0];
    return cabinetHangs(u[0])&&u[2]?.with!=='open_shelves'?[hangsAt(u[2]),u[2]?.height||720]:null;
  };
  if(item.island){
    for(const q of legs)for(const [name,wide,made] of q.units)if(name)out.push(unitCost(name,wide,made,q.l));
    const {step}=islandParts(run),{bar,ends}=run.island,hood=islandHood(run),down=ends==='waterfall';
    if(hood)out.push(unitCost('island_hood',hood[2]));
    for(const long of [w,...(down?[870,870]:[])])metres('worktop',long,Math.round(l-step)+' deep');
    if(bar){metres('worktop',w,Math.round(step+UPSTAND)+' deep');if(down)for(const long of [bar-30,bar-30])metres('worktop',long,Math.round(step)+' deep');}
    return out;
  }
  for(const q of legs){
    const main=q.side==='main',left=q.side==='left',free=run[q.side]?.overhang||0;
    for(const [name,wide,made] of q.units)if(name)out.push(unitCost(name,wide,made,TALL_UNITS.includes(name)?q.tall:q.l));
    for(const [name,wide,made] of q.above||[])if(name)out.push(unitCost(name,wide,made,D));
    if(!main){
      const m=shut(legs[0].above,!left,legs[0].w),n=shut(q.above,left,q.w),h=Math.round(m&&n?Math.min(m[0]+m[1],n[0]+n[1])-Math.max(m[0],n[0]):(m||n)?.[1]||0);
      out.push({key:'unit:corner_base '+Math.round(q.Cx)+'x'+Math.round(C),name:'Corner base cabinet '+Math.round(q.Cx)+' × '+Math.round(C),qty:1});
      const size=m&&n?Math.round(q.Cx)+'x'+Math.round(C):Math.round(m?q.Cx:C);
      if(h)out.push({key:'unit:corner_wall '+size+' '+h+' high',name:'Corner wall cabinet '+String(size).replace('x',' × ')+' · '+h+' high',qty:1});
    }
    const cx=s=>legs.find(k=>k.side===s)?.Cx||0,start=main?cx('left'):left?0:C,end=start+q.w,all=end+(main?cx('right'):left?C:0);
    let at=start;const parts=[['corner',0,start],...q.units.map(([name,wide])=>[name,at,at+=wide]),['corner',end,all]];
    for(const [a,b] of unitSpans(parts,name=>unitWork.includes(name))){
      const from=!main&&!left?Math.max(a,D):a-(main&&a<.1&&run.left?.overhang||0),to=left?Math.min(b,all-D):b+(main&&b>all-.1&&run.right?.overhang||0); // the corner belongs to the back wall
      if(to-from>.1)metres('worktop',to-from,Math.round(q.l+free)+' deep');
    }
    if(item.splashback&&!free)for(const [a,b] of unitSpans(parts,name=>!TALL_UNITS.includes(name)))metres('splashback',b-a,Math.round(item.splashback)+' high');
  }
  return out;
}
