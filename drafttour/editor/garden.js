// What lies around the building: its roof, the finish of its outer walls, the garden with its fence, and the pools. drafttour/outside.py
// reads these settings and says what is usual. They are measured from the corner of the building, like the plan of the ground floor.
const outsideName=(o,i)=>String(o.pools[i].name||(i?'Pool '+(i+1):'Pool'));
function outsideNames(doc=all){                                    // what the tour calls the places out there, as names() in outside.py
  const o=doc.outside;
  if(!o) return [];
  return [String(o.name||(o.ground==='water'?'Deck':'Garden')),...(o.pools||[]).flatMap((p,i)=>p.floor?[]:[outsideName(o,i)]),...(o.areas||[]).filter(a=>a.name).map(a=>String(a.name))];
}
const poolDepth=p=>p.depth??(p.floor?1000:1500);                   // a pool on a floor stands on it, and is not dug into it
const outsideDeep=p=>{const [a,b,c,d]=p.at||bounds(p.shape);return p.deep||(c-a>=d-b?'right':'down');};
function onRoof(o,each){                                            // its dormers and windows, for a roof that has them
  const r=o.roof, has=['dormers','windows'].filter(k=>r?.[k]);
  return has.length?{roof:{...r,...Object.fromEntries(has.map(k=>[k,each(r[k])]))}}:{};
}
function movedOutside(o,dx,dy){
  const by=([x,y])=>[x+dx,y+dy], each=list=>list.map(q=>({...q,...(q.at?{at:q.at.length===2?by(q.at):slide(q.at,dx,dy)}:{}),...(q.shape?{shape:q.shape.map(by)}:{})}));
  return {...o,...(o.plot?{plot:typeof o.plot[0]==='number'?slide(o.plot,dx,dy):o.plot.map(by)}:{}),...Object.fromEntries(['areas','steps','low_walls','pools','plants','lights','posts'].filter(k=>o[k]).map(k=>[k,each(o[k])])),...onRoof(o,each),
    ...(o.fence?.gates?{fence:{...o.fence,gates:each(o.fence.gates)}}:{})};
}
function mirroredOutside(o,m){                                     // m: from mirrorOf()
  const each=list=>list.map(q=>({...q,...(q.at?{at:q.at.length===2?m.point(q.at):m.box(q.at)}:{}),...(q.shape?{shape:q.shape.map(m.point)}:{})}));
  const own=onRoof(o,each).roof||o.roof, roof=own!==o.roof&&own.type!=='shed'?{roof:own}:typeof own==='object'&&own?.type==='shed'?{roof:{...own,rise:m.side(own.rise||'up')}}:o.roof==='shed'?{roof:{type:'shed',rise:m.side('up')}}:{};
  if(typeof roof.roof==='object'||typeof own==='object'){const flip=m.side(own.ridge==='across'?'left':'up')!==(own.ridge==='across'?'left':'up'), turned=Object.fromEntries(['overhang_ends','overhang_ridge'].filter(k=>flip&&Array.isArray(own[k])).map(k=>[k,[...own[k]].reverse()]));if(Object.keys(turned).length) roof.roof={...(roof.roof||own),...turned};}
  const pools=o.pools&&{pools:o.pools.map(p=>({...mirroredPool(p,m),...(({at,shape})=>({...(at&&{at}),...(shape&&{shape})}))(each([p])[0])}))};
  return {...o,...roof,...(o.shore?{shore:{...o.shore,side:m.side(o.shore.side)}}:{}),...(o.plot?{plot:typeof o.plot[0]==='number'?m.box(o.plot):o.plot.map(m.point)}:{}),...(o.areas?{areas:each(o.areas)}:{}),...(o.steps?{steps:each(o.steps).map(q=>({...q,up:m.side(q.up)}))}:{}),...(o.low_walls?{low_walls:each(o.low_walls)}:{}),...(o.plants?{plants:each(o.plants)}:{}),...(o.lights?{lights:each(o.lights)}:{}),...(o.posts?{posts:each(o.posts)}:{}),...pools,
    ...(o.fence?.gates?{fence:{...o.fence,gates:each(o.fence.gates)}}:{}),...(o.walls?.rotation?{walls:{...o.walls,...mirroredRotation(o.walls)}}:{})};
}
function outsidePlot(o,outline){                                   // the edge of the garden: as drawn, or some metres around the building
  if(o.plot) return typeof o.plot[0]==='number'?boxRing(o.plot):o.plot;
  const [a,b,c,d]=bounds(outline), by=DATA.outsideRules.margin;
  return boxRing([a-by,b-by,c+by,d+by]);
}
// How far two outlines are apart: less than nothing where one crosses the other or lies in it. With edge, how far a is from the line of b, also from inside it.
function outlineGap(a,b,edge){
  const turn=([p,q],[r,s],[t,u])=>Math.sign((r-p)*(u-q)-(s-q)*(t-p));
  const within=(r,p)=>insideRing(r,p)&&edgeDistance(r,p)>1;
  if(!edge&&(a.some(p=>within(b,p))||b.some(p=>within(a,p)))) return -Infinity;
  for(const [i,p] of a.entries()) for(const [j,q] of b.entries()){
    const r=a[(i+1)%a.length], s=b[(j+1)%b.length];
    if(turn(p,r,q)*turn(p,r,s)<0&&turn(q,s,p)*turn(q,s,r)<0) return -Infinity;
  }
  return Math.min(...a.map(p=>edgeDistance(b,p)),...b.map(p=>edgeDistance(a,p)));
}
function raisedProblem(p,name,level){                              // a pool on a floor of the building
  if(!level) return name+' stands on a floor that is not there';
  if(poolDepth(p)>DATA.outsideRules.limits.raised[1]) return name+' stands on a floor, so it can be 2 m deep at most';
  const {rim}=poolShape(p), blocks=[...(level.walls||[]).filter(w=>Array.isArray(w)&&w.length===4),...[...(level.stairs||[]),...(level.lifts||[])].map(s=>s.at)];
  if(!(level.rooms||[]).some(r=>regionArea(cutRegion(rim,roomRings(r).map(q=>[[leftTurning(q)]])))<1e4)) return name+' has to lie in one room or on one terrace, with the edge around it';
  return blocks.some(b=>regionArea(sharedRegion(rim,[[boxRing(b)]]))>1e4)?name+': a wall or a stair stands in it':'';
}
// The roof over the top floor, as outsideshape.js makes it, with the feet of what stands on it. It throws when something does not fit
function roofFaces(o,level){
  const shell=[[leftTurning(level.outline)]], ceil=models[roofLevel(o,models.length)]?.ceil??level.ceiling??2700, skies=skiesOf(level,level.outline,ceil);
  return roofShape(o.roof,shell,skies.length?cutRegion(shell,skies.map(q=>[[leftTurning(q)]])):shell,ceil);
}
// What would keep the plan from being built, in words. The build checks everything again.
function outsideProblem(o,doc=all){
  const levels=doc.floors||[doc], outline=levels[0].outline, plot=outsidePlot(o,outline), onPlot=p=>insideRing(plot,p)||edgeDistance(plot,p)<=20;
  if(!simpleRing(plot)) return 'The sides of the plot cross, or it is too small';
  if(outline.some(p=>!onPlot(p))) return 'The plot has to go around the building';
  const sea=o.ground==='water', below=o.water_below??1500;
  const coast=shoreOf(o,plot), slides=ring=>coast&&regionArea(sharedRegion(coast.region,[[leftTurning(ring)]]))>1e4, lying=' lies on the part of the beach that falls to the sea';
  if(coast){
    if(Math.abs(regionArea([[boxRing(bounds(plot))]])-regionArea([[leftTurning(plot)]]))>1e4) return 'With the sea on one side the plot has to be a box';
    if(regionArea(sharedRegion(growRegion(coast.region,-1),[[leftTurning(outline)]]))>0) return 'The building stands where the beach falls to the sea. Make the plot longer on that side, or the beach shorter';
    for(const [i,p] of (o.pools||[]).entries()) if(!p.floor&&regionArea(sharedRegion(coast.region,growRegion([[leftTurning(poolRing(p))]],poolEdge(p),true)))>1e4) return outsideName(o,i)+lying;
    if((o.areas||[]).some(q=>slides(q.shape||boxRing(q.at)))) return 'An area'+lying;
    if((o.steps||[]).some(q=>slides(stepsRing(q)))) return 'A flight of steps'+lying;
    if((o.low_walls||[]).some(q=>slides(q.shape||boxRing(q.at)))) return 'A low wall'+lying;
  }
  if(sea&&o.fence) return 'A fence stands along the edge of the plot, and there is water. Choose Fence: None';
  if(sea&&(o.areas||[]).some(q=>(q.level??0)<=-below)) return 'A deck lies under the water, which is '+below+' mm under level 0';
  const wet=[];
  for(const [i,p] of (o.pools||[]).entries()){
    const ring=poolRing(p), name=outsideName(o,i);
    if(!simpleRing(ring)) return name+': its sides cross, or it is too small';
    if((p.shallow??0)>poolDepth(p)) return name+': the shallow end is deeper than the deep one';
    try{poolInside(p);}catch(e){return name+': '+e.message;}
    if(p.floor){
      const water=[[leftTurning(ring)]];
      if(wet.some(q=>q.on===p.floor&&regionArea(sharedRegion(q.water,water))>1e4)) return name+' overlaps another pool';
      wet.push({on:p.floor,water});
      const wrong=raisedProblem(p,name,levels[p.floor-1]);if(wrong) return wrong;continue;
    }
    const edge=poolEdge(p)-5, stone=poolEdge(p)?', with the stone around it,':'';           // a few mm do not matter to the build
    if(ring.some(q=>!onPlot(q))||outlineGap(ring,plot,true)<edge) return name+stone+' reaches over the edge of the plot';
    if(outlineGap(ring,outline)<edge) return name+stone+' lies partly under the building';
    const other=o.pools.findIndex((q,j)=>j<i&&!q.floor&&outlineGap(ring,poolRing(q))<edge+poolEdge(q));
    if(other>=0) return name+stone+' overlaps '+outsideName(o,other);
  }
  const tops=gardenTops(o,outline), dry=onDeck(o), land=(x,y)=>insideRing(outline,[x,y])?o.drop??150:dry(x,y)?levelOver(tops,x,y)+(coast?coast.fall(x,y):0):-below-DATA.outsideRules.wade, ground=(o.pools||[]).filter(p=>!p.floor).map(p=>[p,growRegion([[leftTurning(poolRing(p))]],poolEdge(p),true)]);
  if(sea) for(const [p,rim] of ground){                           // it can stick out over the water
    const flat=(o.areas||[]).map(q=>[[leftTurning(q.shape||boxRing(q.at))]]), low=flat.length?cutRegion(joinRegions(flat),[...tops.map(t=>t.shape),[[leftTurning(outline)]]]):[];
    if([low,...tops.map(t=>t.shape)].filter(s=>s.length&&regionArea(sharedRegion(rim,s))>1e4).length>1) return outsideName(o,o.pools.indexOf(p))+' lies on decks of different heights. A pool needs one level';
  }
  else for(const [p,rim] of ground) for(const t of tops){const on=regionArea(sharedRegion(rim,t.shape));if(on>1e4&&on<regionArea(rim)-1e4) return outsideName(o,o.pools.indexOf(p))+' lies partly on raised or sunken ground. A pool needs one level';}
  const clear=!sea&&tops.some(t=>t.level<0)&&[growRegion([[leftTurning(outline)]],299,true),cutRegion([[leftTurning(plot)]],[growRegion([[leftTurning(plot)]],-299)])];
  if(clear&&tops.some(t=>t.level<0&&clear.some(k=>regionArea(sharedRegion(t.shape,k))>100))) return 'Sunken ground must stay 300 mm away from the building and from the edge of the plot';
  for(const [i,q] of (o.steps||[]).entries()){
    const shape=[[stepsRing(q)]], on=other=>regionArea(sharedRegion(shape,other))>1e4, name=o.steps.length>1?'Steps '+(i+1):'The steps';
    if(regionArea(cutRegion(shape,[[[leftTurning(plot)]]]))>1e4) return name+' reach over the edge of the plot';
    if(on([[leftTurning(outline)]])) return name+' lie partly in the building';
    if(ground.some(([,rim])=>on(rim))) return name+' lie partly in a pool, or on the stone around it';
    if(o.steps.slice(0,i).some(k=>on([[stepsRing(k)]]))) return name+' lie over other steps';
    try{const {low}=gardenFlight(q,land);if(q.form==='curved'&&tops.some(t=>t.level>low&&on(t.shape))) return name+' are curved: they must stand in front of the higher ground, not in it';if(low<0&&!sea&&regionArea(cutRegion(shape,tops.filter(t=>t.level===low).map(t=>t.shape)))>1e4) return name+' out of sunken ground must stand in it, with their high end against its wall';}catch(error){return name+': '+error.message;}
  }
  for(const q of o.low_walls||[]){
    const ring=q.shape||boxRing(q.at);
    if(!simpleRing(ring)) return 'A low wall: its sides cross, or it is too small';
    if(ground.some(([,rim])=>regionArea(sharedRegion([[leftTurning(ring)]],rim))>1e4)) return 'A low wall stands in a pool, or on the stone around it';
  }
  for(const [thing,q] of [...(o.plants||[]).map(q=>['A plant',q]),...(o.lights||[]).map(q=>['A light',q]),...(o.posts||[]).map(q=>['A post',q])]){
    if(insideRing(outline,q.at)) return thing+' stands in the building';
    if(insideRing(plot,q.at)&&!dry(...q.at)&&!(o.pools||[]).some(p=>!p.floor&&insideRing(poolRing(p),q.at))) return thing+' stands in the water. Put it on a deck';
    if((o.pools||[]).some(p=>!p.floor&&(insideRing(poolRing(p),q.at)||edgeDistance(poolRing(p),q.at)<poolEdge(p)))) return thing+' stands in a pool, or on the stone around it'+(thing==='A light'?'. Choose the pool to light its water':'');
  }
  const beachLine=o.fence?.beach!==undefined?beachTop(coast):null;if(o.fence?.beach!==undefined&&!coast) return 'The fence goes on along a beach that is not there';
  for(const g of o.fence?.gates||[]){const {at}=gatePoint(plot,beachLine,g.at);if(Math.hypot(at[0]-g.at[0],at[1]-g.at[1])>1000) return 'A gate is not on the edge of the plot. Move or delete it';}
  const roofy=levels[roofLevel(o,levels.length)];
  if(o.roof?.floor!==undefined) for(const [i,l] of levels.entries()) if(i>=o.roof.floor){
    const name=l.name||'Floor '+(i+1), own=[[leftTurning(l.outline)]], skies=skiesOf(l,l.outline,models[i]?.ceil??l.ceiling??2700).map(q=>[[leftTurning(q)]]);
    if(regionArea(skies.length?cutRegion(own,skies):own)>1e4) return name+' is higher than the floor with the roof, so its rooms have to be open to the sky';
    const sky=skiesOf(roofy,roofy.outline,roofy.ceiling??all.ceiling??2700).map(q=>[[leftTurning(q)]]), covered=[[leftTurning(roofy.outline)]];
    if(regionArea(sharedRegion(own,sky.length?cutRegion(covered,sky):covered))>1e4) return name+' lies over the rooms under the roof. Draw it beside them';
  }
  try{roofFaces(o,roofy);}catch(error){return 'Roof: '+error.message;}
  const cuts=roofCuts(o,doc);if(cuts) return cuts;
  const names=outsideNames({outside:o}), rooms=levels.flatMap(l=>l.rooms||[]).map(r=>String(r.name)), twice=names.find((n,i)=>names.indexOf(n)!==i||rooms.includes(n));
  return twice?'Another room or place is called '+twice+'. Each needs its own name':'';
}
// Where furniture can stand in the garden: on the plot, clear of pools, steps, low walls and posts. Null on other floors and without a garden
const poolRim=p=>poolEdge(p)?growRegion([[leftTurning(poolRing(p))]],poolEdge(p),!POOL_SHARP.includes(p.form||'rectangle'))[0][0]:poolRing(p);
function gardenPlaces(){
  const o=all.outside;
  if(floor||!o) return null;
  return {plot:outsidePlot(o,M.outline),dry:onDeck(o),taken:[...(o.pools||[]).filter(p=>!p.floor).map(poolRim),...(o.steps||[]).map(stepsRing),...(o.low_walls||[]).map(q=>q.shape||boxRing(q.at)),
    ...(o.posts||[]).map(({at:[x,y],width})=>{const r=(width??DATA.outsideRules.post.width)/2;return boxRing([x-r,y-r,x+r,y+r]);})]};
}
// The plot on the floor plan, faintly, with what furniture has to stay clear of
function gardenInk(){
  const o=all.outside;
  if(floor||!o||walking) return '';
  const ring=(points,look)=>`<polygon points="${points.join(' ')}" ${look}/>`;
  return '<g id="gardenInk" pointer-events="none" stroke="#8a9a72" stroke-width="1.5">'+ring(outsidePlot(o,M.outline),'fill="#e9efe0" fill-opacity=".45" stroke-dasharray="8 5" vector-effect="non-scaling-stroke"')+
    [...(o.steps||[]).map(stepsRing),...(o.low_walls||[]).map(q=>q.shape||boxRing(q.at))].map(q=>ring(q,'fill="#dedbd3" stroke="none"')).join('')+
    (o.pools||[]).filter(p=>!p.floor).map(p=>ring(poolRing(p),'fill="#cfe6ee" stroke="#8fb6c4" vector-effect="non-scaling-stroke"')).join('')+'</g>';
}
// Whether there is something to stand on at a point: over water only where a deck is
const onDeck=o=>o.ground!=='water'?()=>true:(rings=>(x,y)=>rings.some(r=>insideRing(r,[x,y])))((o.areas||[]).map(q=>q.shape||boxRing(q.at)));
function outsideSummary(){
  const o=all.outside, kind=typeof o?.roof==='string'?o.roof:o?.roof?.type||'flat';
  $('outsideBadge').textContent=o?[kind==='none'?outsideNames()[0]:DATA.outsideRules.roofs[kind]+' roof',o.pools?.length&&(o.pools.length>1?o.pools.length+' pools':'Pool')].filter(Boolean).join(' · '):'Off';
}
// Fill gaps around a new specimen with independently editable shrubs. Keep
// clear of buildings, pool edges, paths, hard landscaping and existing plants.
function aroundPlant(o,outline,at){
  const plot=outsidePlot(o,outline),dry=onDeck(o),coast=shoreOf(o,plot),added=[];
  const clear=(ring,p,gap)=>!insideRing(ring,p)&&edgeDistance(ring,p)>gap;
  const hard=[...(o.steps||[]),...(o.low_walls||[]),...(o.areas||[]).filter(a=>!['grass','sand','soil','flowerbed'].includes(a.type))];
  const nearby=[...(o.plants||[]),...(o.lights||[]),...(o.posts||[])];
  for(let i=0;i<8&&added.length<5;i++){
    const angle=2.4*i,r=1050+150*(i%3);
    const p=[Math.cos(angle),Math.sin(angle)].map((v,k)=>Math.round((at[k]+v*r)/50)*50);
    if(!insideRing(plot,p)||edgeDistance(plot,p)<450||!clear(outline,p,800)||!dry(...p)||coast?.fall(...p)<0)continue;
    if(hard.some(q=>!clear(q.shape||boxRing(q.at),p,450)))continue;
    if((o.pools||[]).some(q=>!q.floor&&!clear(poolRing(q),p,poolEdge(q)+450)))continue;
    if([...nearby,...added].some(q=>Math.hypot(q.at[0]-p[0],q.at[1]-p[1])<850))continue;
    added.push({type:'shrub',at:p,height:650+(i*3%5)*100});
  }
  return added;
}
function setupOutside(){
  const rules=DATA.outsideRules, dialog=$('outsideDialog'), board=$('ouBoard'), copy=v=>JSON.parse(JSON.stringify(v)), LISTS={area:'areas',steps:'steps',low:'low_walls',pool:'pools',plant:'plants',light:'lights',post:'posts',gate:'gates',dormer:'dormers',window:'windows'}, UP=['dormer','window'];
  const choices=(id,list)=>{$(id).innerHTML=Object.entries(list).map(([k,v])=>`<option value="${k}">${Array.isArray(v)?v[0]:v}</option>`).join('');};
  const grounds=Object.fromEntries(Object.entries(rules.grounds).filter(([k])=>k!=='water')); // of an area
  let o, on, start, chosen, tool, points, hover, held, view, undone, outline, levels;
  const listOf=kind=>kind==='gate'?o.fence?.gates||[]:UP.includes(kind)?roof()[LISTS[kind]]||[]:o[LISTS[kind]]||[];
  const setList=(kind,list)=>{
    if(kind==='gate'){if(!o.fence) return;if(list.length) o.fence.gates=list;else delete o.fence.gates;}
    else if(UP.includes(kind)){o.roof={...roof()};if(list.length) o.roof[LISTS[kind]]=list;else delete o.roof[LISTS[kind]];}
    else if(list.length) o[LISTS[kind]]=list;else delete o[LISTS[kind]];
  };
  const thing=()=>chosen&&chosen.kind!=='plot'?listOf(chosen.kind)[chosen.i]:null;
  const px=()=>1/(board.getScreenCTM()?.a||1), near=v=>Math.round(v/50)*50, keep=()=>undone.push(JSON.stringify(o));
  const wet=()=>o.ground==='water', plot=()=>outsidePlot(o,outline), roof=()=>typeof o.roof==='string'?{type:o.roof}:o.roof||{};
  const ringOf=c=>c.kind==='plot'?plot():c.kind==='pool'?poolRing(listOf('pool')[c.i]):(q=>q.shape||boxRing(q.at))(listOf(c.kind)[c.i]);
  const boxed=c=>c.kind==='plot'?!o.plot||typeof o.plot[0]==='number':!!listOf(c.kind)[c.i].at;
  const put=(c,ring,box)=>{                                         // a box stays a box, anything else keeps its corners
    const value=box?bounds(ring):ring;
    if(c.kind==='plot'){o.plot=value;return;}
    const q=listOf(c.kind)[c.i];
    if(box){q.at=value;delete q.shape;}else{q.shape=value;delete q.at;delete q.form;delete q.waist;}
  };
  function look(){const [a,b,c,d]=bounds(plot()), pad=Math.max(c-a,d-b)*.07;view=[a-pad,b-pad,c-a+2*pad,d-b+2*pad];}
  function under(e){const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(board.getScreenCTM().inverse());return [p.x,p.y];}
  function snapped(p,but){                                          // in line with a corner that is there, or on 50 mm
    const same=c=>but&&c.kind===but.kind&&c.i===but.i, all_=[{kind:'plot'},...['area','steps','low'].flatMap(kind=>listOf(kind).map((_,i)=>({kind,i}))),...listOf('pool').map((_,i)=>({kind:'pool',i}))].filter(c=>!same(c));
    const corners=[...outline,...points,...all_.flatMap(c=>c.kind==='pool'&&!boxed(c)?[]:c.kind==='pool'?boxRing(listOf('pool')[c.i].at):ringOf(c))], reach=8*px();
    return p.map((v,k)=>{const best=corners.map(q=>q[k]).sort((x,y)=>Math.abs(x-v)-Math.abs(y-v))[0];return best!==undefined&&Math.abs(best-v)<=reach?best:near(v);});
  }
  const fenceTop=()=>o.fence?.beach!==undefined?beachTop(shoreOf(o,plot())):null, regate=()=>{for(const g of o.fence?.gates||[]) g.at=onEdge(g.at);};
  const onEdge=p=>{                                                 // the nearest point of the edge of the plot: gates are there
    const ring=plot(), top=fenceTop();if(top) return gatePoint(ring,top,p).at.map(Math.round);let best=null, far=Infinity;
    ring.forEach((a,i)=>{const b=ring[(i+1)%ring.length], l=(b[0]-a[0])**2+(b[1]-a[1])**2||1, t=Math.max(0,Math.min(1,((p[0]-a[0])*(b[0]-a[0])+(p[1]-a[1])*(b[1]-a[1]))/l)), q=[a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])], d=Math.hypot(p[0]-q[0],p[1]-q[1]);if(d<far){far=d;best=q;}});
    return best.map(Math.round);
  };
  const along=(p,wide)=>{                                          // a gate as a line on the edge of the plot
    const top=fenceTop(), ring=top&&gatePoint(plot(),top,p).low?top:plot(), far=ring.map((a,i)=>edgeDistance([a,ring[(i+1)%ring.length],a],p)), i=far.indexOf(Math.min(...far)), a=ring[i], b=ring[(i+1)%ring.length], l=Math.hypot(b[0]-a[0],b[1]-a[1])||1;
    return [-1,1].map(s=>[p[0]+(b[0]-a[0])/l*s*wide/2,p[1]+(b[1]-a[1])/l*s*wide/2]);
  };
  function bareRoof(){                                              // the slopes, without what stands on them
    try{return roofFaces({roof:{...roof(),dormers:[],windows:[]}},levels[roofLevel(o,levels.length)])?.faces.map(f=>({plane:f.plane,shape:f.polys.map(q=>q.map((r,i)=>i?r:leftTurning(r)))}))||[];}catch{return [];}
  }
  function dormerFits(at){                                          // as large as usual, or smaller where the slope has no room for that
    const faces=bareRoof(), sizes=[[1800,1400],[1800,1100],[1500,1000],[1200,900],[1000,700],[800,600]].map(([width,height])=>({width,height}));
    const fits=sizes.find(size=>{try{return roofFoot(faces,'dormer',{at,...size},'');}catch{return false;}});
    return fits===sizes[0]?{}:fits||{};
  }
  function add(kind,value){keep();setList(kind,[...listOf(kind),value]);chosen={kind,i:listOf(kind).length-1};}
  const land=(x,y)=>insideRing(outline,[x,y])?o.drop??150:onDeck(o)(x,y)?levelOver(gardenTops(o,outline),x,y)+(shoreOf(o,plot())?.fall(x,y)||0):-(o.water_below??1500)-rules.wade;
  function stepsUp([a,b,c,d]){                                      // the side where the ground is highest
    const mid=[(a+c)/2,(b+d)/2], beside={up:[mid[0],b-200],down:[mid[0],d+200],left:[a-200,mid[1]],right:[c+200,mid[1]]};
    return Object.keys(beside).reduce((p,q)=>land(...beside[q])>land(...beside[p])?q:p);
  }
  function walled([a,b,c,d]){                                       // a low wall dragged along a line is 300 thick, and stands beside raised ground
    if(Math.min(c-a,d-b)>=150) return [a,b,c,d];
    const [x,y]=[(a+c)/2,(b+d)/2];
    if(c-a<d-b) return land(x+150,y)<=land(x-150,y)?[a,b,a+300,d]:[c-300,b,c,d];
    return land(x,y+150)<=land(x,y-150)?[a,b,c,b+300]:[a,d-300,c,d];
  }
  function finish(ring,box){
    if(tool==='low'&&box) ring=boxRing(walled(bounds(ring)));
    if(!simpleRing(ring)){points=[];paint();$('ouPrompt').textContent='Its sides cross, or it is too small. Draw it again';return;}
    if(tool==='plot'){keep();o.plot=box?bounds(ring):ring;chosen={kind:'plot'};look();}
    else{
      const [a,b,c,d]=bounds(ring), mid=[(a+c)/2,(b+d)/2], on=tool==='pool'&&insideRing(outline,mid)?levels.findLastIndex(l=>insideRing(l.outline,mid))+1:0;      // drawn on the building it stands on the highest floor there
      if(tool==='steps'&&!box){points=[];paint();$('ouPrompt').textContent='Steps are a box. Drag it from one corner to the other';return;}
      add(tool,{...(tool==='area'?{type:$('ouNew').value}:tool==='steps'?{up:stepsUp(bounds(ring))}:{}),...(box?{at:bounds(ring)}:{shape:ring}),...(on&&{floor:on})});
    }
    tool=null;points=[];hover=null;paint();
  }
  let planted={type:'tree',name:''};                             // the next plant is as the last one
  const words={plot:'The plot',area:'Ground',steps:'Steps',low:'Low wall',pool:'Pool',plant:'Plant',light:'Light',post:'Post',gate:'Gate',dormer:'Dormer',window:'Roof window'}, sloped=()=>['gable','hip','shed'].includes(roof().type);
  function paint(){
    $('ouBody').hidden=!on;
    for(const kind of Object.keys(words)) $('ouDraw-'+kind).setAttribute('aria-pressed',String(tool===kind));
    $('ouDraw-gate').disabled=!o.fence;for(const kind of UP) $('ouDraw-'+kind).disabled=!sloped();
    $('ouUndo').disabled=!undone.length;$('ouDelete').disabled=!chosen||!!tool||chosen.kind==='plot'&&!o.plot;
    $('ouNewRow').hidden=!['area','plant','light'].includes(tool);$('ouNewNameRow').hidden=$('ouClusterRow').hidden=tool!=='plant';if(tool==='plant') species($('ouNew').value);
    if(!on) return check();
    board.setAttribute('viewBox',view.join(' '));                 // first, because the lines are as thick as the view says
    const u=px(), path=r=>'M'+r.map(p=>p.join(' ')).join('L')+'Z', is=(kind,i)=>chosen?.kind===kind&&chosen.i===i, mark=(kind,i)=>`data-kind="${kind}"${i===undefined?'':` data-i="${i}"`} style="cursor:${tool?'crosshair':'move'}"`;
    const line=(kind,i)=>is(kind,i)&&!tool?`stroke="#96532c" stroke-width="${3*u}"`:`stroke="#0004" stroke-width="${u}"`, edge=o.fence?`stroke="${o.fence.color||rules.fences[o.fence.type]?.[2]||'#8a6746'}" stroke-width="${4*u}"`:`stroke="#0005" stroke-width="${1.5*u}" stroke-dasharray="${6*u} ${4*u}"`;
    const dot=(p,name,small)=>`<circle ${name} cx="${p[0]}" cy="${p[1]}" r="${(small?4:7)*u}" fill="${small?'#96532c':'#fff'}" stroke="#96532c" stroke-width="${2*u}" style="cursor:move"/>`;
    const ring=chosen&&!tool&&['plot','area','steps','low','pool'].includes(chosen.kind)?chosen.kind==='pool'&&boxed(chosen)?boxRing(thing().at):ringOf(chosen):null;
    const mids=ring&&chosen.kind!=='steps'&&!(chosen.kind==='pool'&&(thing().form||'rectangle')!=='rectangle'), drawing=[...points,...(hover&&tool?[hover]:[])], pulled=held?.box&&hover?boxRing([...held.box,...hover]):null;
    const treadMark=q=>{let into;try{into=poolInside(q);}catch{return '';}                      // what does not fit is said below the board
      const {treads,ladder}=into, bars=ladder?[-250,250].map(s=>{const [x,d]=ladder.at, [a,b]=ladder.way;return `M${x+b*s-a*300} ${d+a*s-b*300}L${x+b*s+a*350} ${d+a*s+b*350}`;}).join('')+(([x,d],[a,b])=>`M${x-b*250-a*120} ${d-a*250-b*120}L${x+b*250-a*120} ${d+a*250-b*120}`)(ladder.at,ladder.way):'';
      return `<path pointer-events="none" d="${treads.map(t=>t.shape.map(poly=>poly.map(path).join('')).join('')).join('')}${bars}" fill="none" stroke="#fff" stroke-width="${1.5*u}"/>`;};
    const seaMark=(path,u)=>{const c=o.shore&&shoreOf(o,plot());if(!c) return '';const {side,start,edge:e,sand,color}=c.data, k=['left','right'].includes(side)?0:1, s=Math.sign(e-start), r=bounds(plot());r[k]=Math.min(e,e+s*2500);r[k+2]=Math.max(e,e+s*2500);return `<g pointer-events="none"><path d="${path(c.region[0][0])}" fill="${sand}"/><path d="${path(boxRing(r))}" fill="${color}" fill-opacity=".6"/><text x="${(r[0]+r[2])/2}" y="${(r[1]+r[3])/2}" text-anchor="middle" dominant-baseline="middle" font-size="${12*u}" fill="#2b2a28">Sea</text></g>`;};
    const poolMark=(q,i)=>`<path ${mark('pool',i)} d="${path(poolRing(q))}" fill="${q.color||'#4fb6c9'}" stroke="#fff" stroke-width="${3*u}"/>`+treadMark(q)+(is('pool',i)&&!tool?`<path pointer-events="none" d="${path(poolRing(q))}" fill="none" stroke="#96532c" stroke-width="${2*u}"/>`:'');
    const top=levels[roofLevel(o,levels.length)], up=tool?UP.includes(tool):UP.includes(chosen?.kind), shown=up?top:levels[(!tool&&thing()?.floor||1)-1]||levels[0];      // a pool on a floor is shown between its walls, and a dormer on its slope
    const faces=up||UP.some(kind=>listOf(kind).length)?bareRoof():[];
    const house=()=>`<g pointer-events="none"><path d="${path(outline)}" fill="#fbfaf7" stroke="#8f8c85" stroke-width="${u}"/>${shown===levels[0]?'':`<path d="${path(shown.outline)}" fill="#fff" stroke="#8f8c85" stroke-width="${u}"/>`}${up?faces.map(f=>f.shape.map(q=>`<path d="${q.map(path).join('')}" fill="${roof().color||'#8f4f3c'}" fill-opacity=".35" fill-rule="evenodd" stroke="#8f4f3c" stroke-width="${u}"/>`).join('')).join(''):(shown.walls||[]).filter(w=>Array.isArray(w)&&w.length===4).map(w=>`<path d="${path(boxRing(w))}" fill="#4a4741"/>`).join('')}</g>`;
    const roofMark=(kind,q,i)=>{
      let foot=null;try{[foot]=roofFoot(faces,kind,q,'');}catch{}
      const lit=is(kind,i)&&!tool, look=`fill="${kind==='window'?'#7fa6b8':'#c9c2b4'}" ${lit?`stroke="#96532c" stroke-width="${3*u}"`:`stroke="#4a4741" stroke-width="${u}"`}`;
      return (foot?`<path ${mark(kind,i)} d="${path(foot)}" ${look}/>`:'')+(lit||!foot?`<circle ${mark(kind,i)} cx="${q.at[0]}" cy="${q.at[1]}" r="${(foot?5:9)*u}" ${look}/>`:'');
    };
    board.innerHTML=`<path ${mark('plot')} d="${path(plot())}" fill="${o.ground_color||rules.grounds[o.ground||'grass'][1]}" fill-opacity=".55" ${edge}/>`+seaMark(path,u)+
      listOf('area').map((q,i)=>`<path ${mark('area',i)} d="${path(ringOf({kind:'area',i}))}" fill="${q.color||rules.grounds[q.type]?.[1]||'#c9c2b4'}" ${q.level&&!(is('area',i)&&!tool)?`stroke="#4a4741" stroke-width="${2.5*u}"`:line('area',i)}/>`).join('')+
      listOf('area').map((q,i)=>{if(!q.level) return '';const [a,b,c,d]=bounds(ringOf({kind:'area',i}));return `<text pointer-events="none" x="${(a+c)/2}" y="${(b+d)/2}" text-anchor="middle" dominant-baseline="middle" font-size="${12*u}" fill="#2b2a28" stroke="#fbfaf7" stroke-width="${3*u}" paint-order="stroke">${q.level<0?'−':'+'}${lengthText(Math.abs(q.level))}</text>`;}).join('')+
      listOf('steps').map((q,i)=>{const [a,b,c,d]=q.at, [x,y]=GARDEN_WAYS[q.up], mid=[(a+c)/2,(b+d)/2], h=(x?c-a:d-b)/2, tip=[mid[0]+x*h,mid[1]+y*h], r=Math.min(h,7*u);let lines='';
        try{lines=gardenFlight(q,land).treads.map(t=>path(t.ring)).join('');}catch{}
        return `<path ${mark('steps',i)} d="${path(stepsRing(q))}" fill="${q.color||'#d8d2c5'}" ${line('steps',i)}/><path pointer-events="none" d="${lines}M${[mid[0]-x*h,mid[1]-y*h].join(' ')}L${tip.join(' ')}M${[tip[0]-x*r+y*r*.6,tip[1]-y*r+x*r*.6].join(' ')}L${tip.join(' ')}L${[tip[0]-x*r-y*r*.6,tip[1]-y*r-x*r*.6].join(' ')}" fill="none" stroke="#4a4741" stroke-width="${1.5*u}"/>`;}).join('')+
      listOf('low').map((q,i)=>`<path ${mark('low',i)} d="${path(ringOf({kind:'low',i}))}" fill="${q.color||rules.stone}" ${line('low',i)}/>`).join('')+
      listOf('pool').map((q,i)=>q.floor?'':poolMark(q,i)).join('')+
      house()+listOf('pool').map((q,i)=>q.floor?poolMark(q,i):'').join('')+UP.flatMap(kind=>listOf(kind).map((q,i)=>roofMark(kind,q,i))).join('')+
      listOf('plant').map((q,i)=>`<circle ${mark('plant',i)} cx="${q.at[0]}" cy="${q.at[1]}" r="${Math.max(7*u,(q.height||rules.plants[q.type]?.[1]||3000)*(q.type==='shrub'?.5:q.type==='palm'?.35:.22))}" fill="${{pine:'#3f6244',palm:'#7fa35c'}[q.type]||'#5d7f42'}" fill-opacity=".85" ${line('plant',i)}/>`).join('')+
      listOf('post').map((q,i)=>`<circle ${mark('post',i)} cx="${q.at[0]}" cy="${q.at[1]}" r="${Math.max((q.width??rules.post.width)/2,5*u)}" fill="${q.color||rules.timber}" ${is('post',i)&&!tool?`stroke="#96532c" stroke-width="${3*u}"`:`stroke="#4a4741" stroke-width="${1.5*u}"`}/>`).join('')+
      listOf('light').map((q,i)=>`<circle pointer-events="none" cx="${q.at[0]}" cy="${q.at[1]}" r="${q.type==='path'?1200:700}" fill="#ffd27a" fill-opacity=".35"/><circle ${mark('light',i)} cx="${q.at[0]}" cy="${q.at[1]}" r="${6*u}" fill="${q.type==='path'?'#ffc24d':'#fff3d6'}" ${is('light',i)&&!tool?`stroke="#96532c" stroke-width="${3*u}"`:`stroke="#4a4741" stroke-width="${1.5*u}"`}/>`).join('')+
      listOf('gate').map((q,i)=>`<path pointer-events="none" d="M${along(q.at,q.width||1200).map(p=>p.join(' ')).join('L')}" stroke="#fff" stroke-width="${6*u}"/><circle ${mark('gate',i)} cx="${q.at[0]}" cy="${q.at[1]}" r="${8*u}" fill="#fff" ${is('gate',i)&&!tool?`stroke="#96532c" stroke-width="${3*u}"`:`stroke="#4a4741" stroke-width="${1.5*u}"`}/>`).join('')+
      (ring?`<path pointer-events="none" d="${path(ring)}" fill="none" stroke="#96532c" stroke-width="${2*u}"/>`+(mids?ring.map((p,i)=>{const q=ring[(i+1)%ring.length];return dot([(p[0]+q[0])/2,(p[1]+q[1])/2],`data-mid="${i}"`,true);}).join(''):'')+ring.map((p,i)=>dot(p,`data-corner="${i}"`)).join(''):'')+
      (pulled?`<path pointer-events="none" d="${path(pulled)}" fill="#96532c22" stroke="#96532c" stroke-width="${2*u}"/>`:drawing.length?`<g pointer-events="none"><polyline points="${drawing.join(' ')}" fill="#96532c22" stroke="#96532c" stroke-width="${2*u}"/>${points.map(p=>`<circle cx="${p[0]}" cy="${p[1]}" r="${5*u}" fill="#fff" stroke="#96532c" stroke-width="${2*u}"/>`).join('')}</g>`:'');
    const size=pulled?bounds(pulled):ring?bounds(ring):null, said=size?' · '+Math.round(size[2]-size[0])+' × '+Math.round(size[3]-size[1])+' mm':'';
    $('ouPrompt').textContent=(tool?['plant','light','post'].includes(tool)?'Tap where it stands'+(tool==='light'&&$('ouNew').value==='spot'?', beside the plant it shines at':''):UP.includes(tool)?tool==='dormer'?'Tap the roof where its front stands':'Tap the roof where it goes':tool==='gate'?'Tap the edge of the plot':points.length>2?'Tap the next corner, or the first one to finish':points.length?'Tap the next corner':words[tool]+(tool==='steps'?': drag a box where they go':tool==='low'?': drag along the line where it goes, or tap its corners':': drag a box, or tap its corners'):
      chosen?words[chosen.kind]+(chosen.kind==='dormer'?': drag it. The dot is the middle of its front':ring?': drag it or its corners'+(mids?'. A small dot adds a corner':''):': drag it'):'Tap something to change it, or choose what to add')+said;
    fields();check();
  }
  const species=type=>$('ouSpecies').replaceChildren(...(rules.species[type]||[]).map(name=>new Option('',name))); // the names to choose from
  function fields(){                                               // the settings of what is chosen
    const q=tool?null:thing(), kind=q&&chosen.kind, show=(id,yes)=>{$(id+'Row').hidden=!yes;};
    $('ouChosen').hidden=!q;
    show('ouType',['area','plant','light','dormer'].includes(kind));show('ouLit',kind==='pool'&&!q.floor);show('ouFloor',kind==='pool');show('ouLong',kind==='window');show('ouForm',kind==='pool'&&!!q.at);show('ouTurned',kind==='steps');show('ouWaist',kind==='pool'&&q.form==='kidney');show('ouCorner',kind==='pool'&&!!q.at&&['l_shape','freeform'].includes(q.form));for(const id of ['ouSetUp','ouSteps','ouBench','ouShelf']) show(id,kind==='pool');for(const id of ['ouStepsForm','ouStepsAlong']) show(id,kind==='pool'&&!!q.steps);show('ouStepsFlat',kind==='pool'&&q.steps?.form==='curved');for(const id of ['ouShelfWide','ouShelfDeep']) show(id,kind==='pool'&&!!q.shelf);for(const side of ['up','down','left','right']) show('ouSpill-'+side,kind==='pool'&&!!q.at&&POOL_SIDED.includes(q.form||'rectangle'));show('ouSpill-all',kind==='pool'&&(!q.at||!!q.form));show('ouStepsWide',kind==='pool'&&!!q.steps&&q.steps.form!=='ladder');show('ouName',kind==='area'||kind==='plant'||kind==='pool'&&!q.floor);
    show('ouBloom',kind==='plant'&&q.type==='climber');show('ouUp',kind==='steps');show('ouLowFinish',kind==='low');show('ouLeaf',kind==='gate');show('ouLevel',kind==='area');show('ouStone',kind==='low'||kind==='steps'||kind==='area'&&!!q.level&&!wet());show('ouSide',kind==='pool'&&!q.floor&&wet());show('ouDepth',kind==='pool');show('ouShallow',kind==='pool');show('ouHigh',['plant','light','dormer','low','post'].includes(kind));show('ouWide',['gate','dormer','window','post'].includes(kind));for(const id of ['ouFoot','ouPostColour']) show(id,kind==='post');show('ouFootColour',kind==='post'&&!!q.foot);
    const bed=kind==='area'&&q.type==='flowerbed';show('ouBedPlant',bed);show('ouSpacing',bed);
    if(!q) return;
    const set=(id,v)=>{if(document.activeElement!==$(id)) $(id).value=v;};
    if(['area','plant','light','dormer'].includes(kind)){if($('ouType').dataset.of!==kind){choices('ouType',{area:grounds,plant:rules.plants,light:rules.lights,dormer:rules.dormers}[kind]);$('ouType').dataset.of=kind;}$('ouType').value=q.type||'gable';}
    $('ouTurned').value=q.form==='curved'?'curved':'straight';$('ouUp').value=q.up||'up';set('ouLevel',q.level??'');$('ouStone').value=(kind==='area'?q.wall_color:q.color)||(kind==='steps'?wet()?'#a67c52':'#c9c2b4':rules.stone);$('ouSide').value=q.wall_color||'#8f6b48';$('ouLowFinish').value=q.finish||'stone';$('ouLeaf').value=q.leaf||'';$('ouBloom').value=q.type==='climber'&&q.color||rules.bloom;
    $('ouFloor').value=q.floor||'';$('ouLit').checked=!!q.light;
    if(kind==='pool'){
      set('ouCorner',q.corner||'down_right');set('ouSteps',q.steps?.side||'');set('ouStepsForm',q.steps?.form||'straight');set('ouStepsAlong',q.steps?.along??50);$('ouStepsFlat').checked=!!q.steps?.platform;set('ouStepsWide',q.steps?.width??'');set('ouBench',q.bench||'');set('ouShelf',q.shelf||'');set('ouShelfWide',q.shelf_width??1800);set('ouShelfDeep',q.shelf_depth??250);for(const side of ['up','down','left','right','all']) $('ouSpill-'+side).checked=q.overflow==='all'||!!q.overflow?.includes(side);
      $('ouStepsWide').placeholder=q.steps?.form&&q.steps.form!=='straight'?'1200':'As wide as fits';$('ouSetUp').value='';
    }
    set('ouForm',q.form||'rectangle');set('ouWaist',q.waist||'up');set('ouName',q.name||'');$('ouName').placeholder=kind==='pool'?outsideName(o,chosen.i):kind==='plant'?'Optional: for the garden schedule':'Optional: a stop of the tour';
    if(kind==='plant'){species(q.type);$('ouName').setAttribute('list','ouSpecies');}else $('ouName').removeAttribute('list');
    set('ouBedPlant',q.plant||'');set('ouSpacing',q.spacing??rules.spacing.flowerbed);
    set('ouDepth',poolDepth(q));set('ouShallow',q.shallow??poolDepth(q));set('ouHigh',q.height??(kind==='dormer'?1400:kind==='low'?rules.low_wall:rules[LISTS[kind]]?.[q.type]?.[1]??''));set('ouWide',q.width??{dormer:1800,window:780,post:rules.post.width}[kind]??1200);if(kind==='post'){set('ouHigh',q.height??'');set('ouFoot',q.foot??0);$('ouPostColour').value=q.color||rules.timber;$('ouFootColour').value=q.foot_color||rules.post.foot_color;}set('ouLong',q.length??1180);
  }
  function settings(){                                             // the settings of the whole outside, from o into the fields
    const r=roof(), kind=r.type||'flat';
    $('ouRoof').value=kind;$('ouPitch').value=String(r.pitch??(kind==='shed'?10:25));$('ouOver').value=String(r.overhang??(kind==='flat'?0:500));$('ouEaves').value=String(r.eaves??topWalls());$('ouRidge').value=r.ridge||'';const ends=[r.overhang_ends??r.overhang??500].flat();$('ouEnd1').value=String(ends[0]);$('ouEnd2').value=String(ends.at(-1));const tips=[r.overhang_ridge??ends].flat();$('ouTip1').value=String(tips[0]);$('ouTip2').value=String(tips.at(-1));$('ouRoofFloor').replaceChildren(...models.map((m,i)=>new Option(m.title||'Floor '+(i+1),String(i+1))));$('ouRoofFloor').value=String(roofLevel(o,models.length)+1);$('ouRoofFloorRow').hidden=models.length<2||kind==='none';$('ouEnd1Row').hidden=$('ouEnd2Row').hidden=$('ouTip1Row').hidden=$('ouTip2Row').hidden=kind!=='gable'||!r.ridge;$('ouRise').value=r.rise||'up';
    $('ouRoofColour').value=r.color||(kind==='flat'?'#b9b4aa':r.cover==='thatch'?'#a88c60':'#8f4f3c');$('ouCover').value=r.cover||'tiles';
    $('ouWallsOn').checked=!!o.walls;$('ouWalls').value=o.walls?.color||'#ede6d9';$('ouWallsKind').value=o.walls?.kind||'paint';
    $('ouGround').value=o.ground||'grass';$('ouPlanting').value=o.planting||'simple';$('ouBeyond').value=o.beyond||'';$('ouDrop').value=String(o.drop??150);$('ouBelow').value=String(o.water_below??1500);$('ouBed').value=String(o.water_depth??1500);
    $('ouShore').value=o.shore?.side||'';$('ouBeach').value=String(o.shore?.beach??6000);$('ouTide').value=String(o.shore?.below??600);$('ouSeaBed').value=String(o.shore?.depth??2500);
    $('ouFence').value=o.fence?.type||'';$('ouFenceHigh').value=String(o.fence?.height??rules.fences[o.fence?.type]?.[1]??1800);$('ouFenceBeach').value=String(o.fence?.beach??'');
    $('ouHedgePlant').value=o.fence?.plant||'';$('ouHedgeSpacing').value=String(o.fence?.spacing??rules.spacing.hedge);
    rows();
  }
  function rows(){
    const kind=$('ouRoof').value, sloped=['gable','hip','shed'].includes(kind);
    $('ouBeyondRow').hidden=wet()||o.planting!=='realistic';$('ouPitchRow').hidden=$('ouEavesRow').hidden=$('ouCoverRow').hidden=!sloped;$('ouBelowRow').hidden=$('ouBedRow').hidden=!wet();$('ouShoreRow').hidden=wet();$('ouBeachRow').hidden=$('ouTideRow').hidden=$('ouSeaBedRow').hidden=wet()||!o.shore;$('ouOverRow').hidden=$('ouRoofColourRow').hidden=kind==='none';$('ouRidgeRow').hidden=kind!=='gable';$('ouRiseRow').hidden=kind!=='shed';
    $('ouFrameOn').checked=!!o.frame;$('ouFrameRow').hidden=models.length<2;for(const id of ['ouFrameColourRow','ouFrameHighRow','ouFrameAlongRow']) $(id).hidden=!o.frame;$('ouFrameColour').value=o.frame?.color||rules.timber;$('ouFrameHigh').value=String(o.frame?.height??rules.frame.height);$('ouFrameAlong').value=o.frame?.along||'';
    $('ouWallsRow').hidden=!$('ouWallsOn').checked;$('ouFenceHighRow').hidden=!$('ouFence').value;$('ouFenceBeachRow').hidden=!$('ouFence').value||!o.shore;$('ouHedgePlantRow').hidden=$('ouHedgeSpacingRow').hidden=$('ouFence').value!=='hedge';
  }
  const topWalls=()=>models[roofLevel(o,models.length)].ceil, LIMITS={ouPitch:rules.limits.pitch,ouEaves:rules.limits.eaves,ouOver:rules.limits.overhang,ouEnd1:rules.limits.overhang_ends,ouEnd2:rules.limits.overhang_ends,ouTip1:rules.limits.overhang_ridge,ouTip2:rules.limits.overhang_ridge,ouDrop:rules.limits.drop,ouBelow:rules.limits.water_below,ouBed:rules.limits.water_depth,ouBeach:rules.limits.beach,ouTide:rules.limits.shore_below,ouSeaBed:rules.limits.water_depth,ouFenceHigh:rules.limits.fence,ouFenceBeach:rules.limits.fence,ouDepth:rules.limits.depth,ouShallow:rules.limits.shallow,ouStepsWide:rules.limits.pool_steps,ouShelfWide:rules.limits.shelf_width,ouShelfDeep:rules.limits.shelf_depth,ouStepsAlong:[0,100],ouHigh:rules.limits.plant,ouWide:rules.limits.gate,ouLong:rules.limits.window_length,ouLevel:rules.limits.level,ouSpacing:rules.limits.spacing,ouHedgeSpacing:rules.limits.spacing,ouFoot:rules.limits.post_foot,ouFrameHigh:rules.limits.frame_height};
  const limit=id=>{const l=rules.limits, kind=chosen?.kind;return id==='ouEaves'?[l.eaves[0],topWalls()]:kind==='light'&&id==='ouHigh'&&l.light||kind==='low'&&id==='ouHigh'&&l.low_wall||kind==='post'&&{ouWide:l.post_width,ouHigh:l.post_height}[id]||kind==='dormer'&&{ouWide:l.dormer_width,ouHigh:l.dormer_height}[id]||kind==='window'&&{ouWide:l.window_width}[id]||id==='ouDepth'&&thing()?.floor&&l.raised||LIMITS[id];};
  function check(){
    let wrong='';
    if(on){
      for(const id of Object.keys(LIMITS)){const [low,high]=limit(id), row=$(id+'Row');if(row.hidden||$('ouChosen').hidden&&['ouDepth','ouShallow','ouShelfWide','ouShelfDeep','ouStepsWide','ouStepsAlong','ouHigh','ouWide','ouLong','ouLevel','ouSpacing','ouFoot'].includes(id)||(['ouLevel','ouStepsWide','ouFenceBeach'].includes(id)||id==='ouHigh'&&chosen?.kind==='post')&&!$(id).value&&!$(id).validity.badInput) continue;const v=$(id).valueAsNumber;if(!(v>=low&&v<=high)) wrong||=$(id).dataset.name+' is from '+low+' to '+high+(id==='ouPitch'?' degrees':id==='ouStepsAlong'?' percent':' mm');}
      wrong||=outsideProblem(o);
    }else wrong=roofCuts(null);
    $('ouWrong').textContent=wrong;$('ouSave').disabled=!!wrong;
  }
  const changeRoof=(key,v,usual)=>{const r={...roof()};if(v===usual||v===''||v===undefined) delete r[key];else r[key]=v;if(Object.keys(r).length) o.roof=r;else delete o.roof;};
  const change=(fn,also=paint)=>()=>{keep();fn();also();};
  $('ouOn').onchange=()=>{on=$('ouOn').checked;look();settings();paint();if(on) requestAnimationFrame(()=>{if(dialog.open) paint();});};
  $('ouRoof').onchange=change(()=>{const was=roof(), kind=$('ouRoof').value;o.roof={type:kind,...(was.floor!==undefined&&kind!=='none'&&{floor:was.floor}),...(was.color&&kind!=='none'&&{color:was.color}),...(['gable','hip','shed'].includes(kind)&&was.cover&&{cover:was.cover}),...(['gable','hip'].includes(kind)&&['gable','hip'].includes(was.type)&&was.pitch!==undefined&&{pitch:was.pitch}),...(['gable','hip','shed'].includes(kind)&&was.eaves!==undefined&&{eaves:was.eaves}),...(['gable','hip','shed'].includes(kind)&&{...(was.dormers&&{dormers:was.dormers}),...(was.windows&&{windows:was.windows})})};if(UP.includes(chosen?.kind)&&!listOf(chosen.kind)[chosen.i]) chosen=null;settings();});
  const number=(id,fn)=>{$(id).onchange=()=>{const v=$(id).valueAsNumber, [low,high]=limit(id);if(v>=low&&v<=high){keep();fn(v);}paint();};$(id).oninput=check;};
  number('ouPitch',v=>changeRoof('pitch',v));number('ouOver',v=>changeRoof('overhang',v));
  ['ouEnd1','ouEnd2'].forEach((id,i)=>number(id,v=>{const r=roof(), usual=r.overhang??500, ends=[r.overhang_ends??usual].flat(), two=[ends[0],ends.at(-1)];two[i]=v;changeRoof('overhang_ends',two[0]===two[1]?two[0]===usual?undefined:two[0]:two);settings();}));
  ['ouTip1','ouTip2'].forEach((id,i)=>number(id,v=>{const r=roof(), ends=[r.overhang_ends??r.overhang??500].flat(), tips=[r.overhang_ridge??ends].flat(), two=[tips[0],tips.at(-1)];two[i]=v;changeRoof('overhang_ridge',two[0]===ends[0]&&two[1]===ends.at(-1)?undefined:two[0]===two[1]?two[0]:two);}));
  $('ouRoofFloor').onchange=change(()=>{changeRoof('floor',Number($('ouRoofFloor').value),models.length);settings();});
  number('ouEaves',v=>changeRoof('eaves',v,topWalls()));
  $('ouRidge').onchange=change(()=>{changeRoof('ridge',$('ouRidge').value);if(!$('ouRidge').value){changeRoof('overhang_ends');changeRoof('overhang_ridge');}settings();});$('ouRise').onchange=change(()=>changeRoof('rise',$('ouRise').value));
  $('ouRoofColour').onchange=change(()=>changeRoof('color',$('ouRoofColour').value));
  const outer=()=>{if($('ouWallsOn').checked) o.walls={...o.walls,kind:$('ouWallsKind').value,color:$('ouWalls').value};else delete o.walls;if(o.walls&&o.walls.kind!=='custom') delete o.walls.image;rows();};
  for(const id of ['ouWallsOn','ouWalls','ouWallsKind']) $(id).onchange=change(outer);
  $('ouCover').onchange=change(()=>{changeRoof('cover',$('ouCover').value,'tiles');changeRoof('color');settings();});
  const endBeachFence=()=>{const top=fenceTop();if(!top) return;const left=(o.fence.gates||[]).filter(g=>!gatePoint(plot(),top,g.at).low);delete o.fence.beach;if(left.length) o.fence.gates=left;else delete o.fence.gates;};
  $('ouGround').onchange=change(()=>{o.ground=$('ouGround').value;delete o.ground_color;if(!wet()){delete o.water_below;delete o.water_depth;for(const p of o.pools||[]) delete p.wall_color;}else{endBeachFence();delete o.shore;delete o.beyond;}settings();});
  $('ouShore').onchange=change(()=>{const side=$('ouShore').value;if(side){o.shore={...o.shore,side};regate();}else{endBeachFence();delete o.shore;}settings();});
  for(const [id,key,usual] of [['ouBeach','beach',6000],['ouTide','below',600],['ouSeaBed','depth',2500]]) number(id,v=>{o.shore={...o.shore};const low=(o.fence?.gates||[]).filter(g=>gatePoint(plot(),fenceTop(),g.at).low);if(v===usual) delete o.shore[key];else o.shore[key]=v;const top=fenceTop();if(top) for(const g of low) g.at=edgePoint(top,g.at).map(Math.round);});
  for(const [id,key] of [['ouBelow','water_below'],['ouBed','water_depth']]) number(id,v=>{if(v===1500) delete o[key];else o[key]=v;});
  $('ouSide').onchange=change(()=>{const q=thing();if(q) q.wall_color=$('ouSide').value;});
  $('ouPlanting').onchange=change(()=>{if($('ouPlanting').value==='simple'){delete o.planting;delete o.beyond;}else o.planting=$('ouPlanting').value;settings();});
  $('ouBeyond').onchange=change(()=>{if($('ouBeyond').value) o.beyond=$('ouBeyond').value;else delete o.beyond;});
  number('ouDrop',v=>{if(v===150) delete o.drop;else o.drop=v;});
  $('ouFence').onchange=change(()=>{const type=$('ouFence').value, {gates,beach}=o.fence||{};if(type) o.fence={type,...(gates&&{gates}),...(beach!==undefined&&{beach})};else delete o.fence;if(chosen?.kind==='gate') chosen=null;settings();});
  number('ouFenceHigh',v=>{o.fence.height=v;});
  $('ouFenceBeach').onchange=()=>{                                  // empty: the fence ends at the beach, and so do its gates there
    const v=$('ouFenceBeach').valueAsNumber, [low,high]=rules.limits.fence;
    if(!$('ouFenceBeach').value&&!$('ouFenceBeach').validity.badInput){keep();endBeachFence();if(chosen?.kind==='gate') chosen=null;}else if(v>=low&&v<=high){keep();o.fence.beach=v;}
    paint();
  };$('ouFenceBeach').oninput=check;
  const growing=(id,of,usual)=>{                                    // what grows in a hedge or a flowerbed, and how far apart
    $(id+'Plant').onchange=change(()=>{const q=of(), name=$(id+'Plant').value.trim();if(q){if(name) q.plant=name;else delete q.plant;}});
    number(id==='ouBed'?'ouSpacing':id+'Spacing',v=>{const q=of();if(q){if(v===usual) delete q.spacing;else q.spacing=v;}});};
  growing('ouBed',()=>thing(),rules.spacing.flowerbed);growing('ouHedge',()=>o.fence,rules.spacing.hedge);
  for(const [id,kind] of [['ouBedSpecies','flowerbed'],['ouHedgeSpecies','hedge']]) $(id).replaceChildren(...rules.species[kind].map(name=>new Option('',name)));
  $('ouType').onchange=change(()=>{const q=thing();if(q){q.type=$('ouType').value;if(chosen.kind==='dormer') return;delete q.color;if(q.type!=='flowerbed'){delete q.plant;delete q.spacing;}if(['plant','light'].includes(chosen.kind)) delete q.height;if(chosen.kind==='plant') delete q.name;}});
  $('ouFloor').onchange=change(()=>{
    const q=thing(), n=+$('ouFloor').value;if(!q) return;
    if(!n){delete q.floor;return;}
    q.floor=n;delete q.name;delete q.light;delete q.wall_color;
    if(q.depth>rules.limits.raised[1]) delete q.depth;
    if(q.shallow>=poolDepth(q)) delete q.shallow;
  });
  $('ouTurned').onchange=change(()=>{const q=thing();if(q){if($('ouTurned').value==='straight') delete q.form;else q.form=$('ouTurned').value;}});
  $('ouForm').onchange=change(()=>{const q=thing();if(q){delete q.waist;delete q.corner;if(q.overflow&&!POOL_SIDED.includes($('ouForm').value)) q.overflow='all';if($('ouForm').value==='rectangle') delete q.form;else q.form=$('ouForm').value;}});
  $('ouSetUp').onchange=change(()=>{const q=thing(), type=$('ouSetUp').value;if(q&&type) setPoolType(q,type);});
  $('ouCorner').onchange=change(()=>{const q=thing();if(q){if($('ouCorner').value==='down_right') delete q.corner;else q.corner=$('ouCorner').value;}});
  $('ouSteps').onchange=change(()=>{const q=thing(), side=$('ouSteps').value;if(q){if(side) q.steps={...q.steps,side};else delete q.steps;}});
  $('ouStepsForm').onchange=change(()=>{const q=thing(), form=$('ouStepsForm').value;if(q?.steps){delete q.steps.width;if(form!=='curved') delete q.steps.platform;if(form==='straight') delete q.steps.form;else q.steps.form=form;}});
  $('ouStepsFlat').onchange=change(()=>{const s=thing()?.steps;if(s){if($('ouStepsFlat').checked) s.platform=true;else delete s.platform;}});
  number('ouStepsAlong',v=>{const s=thing()?.steps;if(s){if(v===50) delete s.along;else s.along=v;}});
  $('ouStepsWide').onchange=()=>{                                   // empty: as wide as it usually is
    const s=thing()?.steps, el=$('ouStepsWide'), v=el.valueAsNumber, [low,high]=LIMITS.ouStepsWide;
    if(s&&!el.value&&!el.validity.badInput){keep();delete s.width;}else if(s&&v>=low&&v<=high){keep();s.width=v;}
    paint();
  };$('ouStepsWide').oninput=check;
  for(const [id,key] of [['ouBench','bench'],['ouShelf','shelf']]) $(id).onchange=change(()=>{const q=thing();if(q){if($(id).value) q[key]=$(id).value;else delete q[key];if(!q.shelf){delete q.shelf_width;delete q.shelf_depth;}}});
  for(const [id,key,usual] of [['ouShelfWide','shelf_width',1800],['ouShelfDeep','shelf_depth',250]]) number(id,v=>{const q=thing();if(q){if(v===usual) delete q[key];else q[key]=v;}});
  for(const side of ['up','down','left','right']) $('ouSpill-'+side).onchange=change(()=>{const q=thing(), over=['up','down','left','right'].filter(k=>$('ouSpill-'+k).checked);if(q){if(over.length) q.overflow=over;else delete q.overflow;}});
  $('ouSpill-all').onchange=change(()=>{const q=thing();if(q){if($('ouSpill-all').checked) q.overflow='all';else delete q.overflow;}});
  $('ouLit').onchange=change(()=>{const q=thing();if(q){if($('ouLit').checked) q.light=true;else delete q.light;}});
  $('ouWaist').onchange=change(()=>{const q=thing();if(q){if($('ouWaist').value==='up') delete q.waist;else q.waist=$('ouWaist').value;}});
  $('ouName').onchange=change(()=>{const q=thing(), name=$('ouName').value.trim();if(q){if(name) q.name=name;else delete q.name;}});
  number('ouDepth',v=>{const q=thing();if(q) q.depth=v;});number('ouShallow',v=>{const q=thing();if(q){if(v===poolDepth(q)) delete q.shallow;else q.shallow=v;}});
  number('ouHigh',v=>{const q=thing();if(q) q.height=v;});
  const higher=$('ouHigh').onchange;$('ouHigh').onchange=()=>{const q=thing();if(chosen?.kind!=='post'||$('ouHigh').value||$('ouHigh').validity.badInput) return higher();keep();delete q.height;paint();}; // empty: a post goes up to the floor above it
  number('ouFoot',v=>{const q=thing();if(q){if(v) q.foot=v;else{delete q.foot;delete q.foot_color;}}});
  $('ouPostColour').onchange=change(()=>{const q=thing();if(q) q.color=$('ouPostColour').value;});$('ouFootColour').onchange=change(()=>{const q=thing();if(q) q.foot_color=$('ouFootColour').value;});
  $('ouFrameOn').onchange=change(()=>{if($('ouFrameOn').checked) o.frame={};else delete o.frame;settings();});
  $('ouFrameColour').onchange=change(()=>{o.frame={...o.frame,color:$('ouFrameColour').value};});
  number('ouFrameHigh',v=>{o.frame={...o.frame};if(v===rules.frame.height) delete o.frame.height;else o.frame.height=v;});
  $('ouFrameAlong').onchange=change(()=>{o.frame={...o.frame};if($('ouFrameAlong').value) o.frame.along=$('ouFrameAlong').value;else delete o.frame.along;});
  number('ouWide',v=>{const q=thing();if(q) q.width=v;});number('ouLong',v=>{const q=thing();if(q) q.length=v;});
  $('ouUp').onchange=change(()=>{const q=thing();if(q) q.up=$('ouUp').value;});
  $('ouLevel').onchange=()=>{                                       // empty: it lies on what is under it
    const q=thing(), v=$('ouLevel').valueAsNumber, [low,high]=LIMITS.ouLevel;
    if(q&&!$('ouLevel').value&&!$('ouLevel').validity.badInput){keep();delete q.level;delete q.wall_color;}else if(q&&v>=low&&v<=high){keep();q.level=v;if(!v) delete q.wall_color;}
    paint();
  };$('ouLevel').oninput=check;
  $('ouLeaf').onchange=change(()=>{const q=thing();if(q){if($('ouLeaf').value) q.leaf=$('ouLeaf').value;else delete q.leaf;}});
  $('ouLowFinish').onchange=change(()=>{const q=thing();if(!q) return;if($('ouLowFinish').value==='stone') delete q.finish;else q.finish=$('ouLowFinish').value;});
  $('ouBloom').onchange=change(()=>{const q=thing();if(q) q.color=$('ouBloom').value;});
  $('ouStone').onchange=change(()=>{const q=thing();if(q) q[chosen.kind==='area'?'wall_color':'color']=$('ouStone').value;});
  $('ouNew').onchange=()=>{$('ouNewName').value='';paint();};
  $('ouFrameAlong').replaceChildren(new Option('The short way',''),...Object.entries(rules.along).map(([k,name])=>new Option(name,k)));$('ouBeyond').replaceChildren(new Option('Open land',''),...Object.entries(rules.beyond).map(([k,name])=>new Option(name,k)));choices('ouRoof',rules.roofs);choices('ouCover',rules.covers);choices('ouGround',Object.fromEntries(Object.entries(rules.grounds).filter(([k])=>k!=='flowerbed')));choices('ouForm',rules.forms);choices('ouCorner',rules.corners);choices('ouStepsForm',rules.entries);$('ouSetUp').replaceChildren(new Option('Choose a type…',''),...Object.entries(POOL_TYPES).map(([k,[name]])=>new Option(name,k)));choices('ouTurned',rules.steps);choices('ouPlanting',rules.planting);
  $('ouFence').innerHTML='<option value="">None</option>'+Object.entries(rules.fences).map(([k,v])=>`<option value="${k}">${v[0]}</option>`).join('');
  $('ouWallsKind').innerHTML=rules.walls.map(k=>`<option value="${k}">${DATA.photos[k]?escapeText(DATA.photos[k].name):title(k)}</option>`).join('');
  $('openOutside').onclick=()=>{
    levels=all.floors||[all];outline=levels[0].outline;
    $('ouFloor').replaceChildren(new Option('In the garden',''),...levels.map((l,i)=>new Option('On '+(l.name||'the floor'),i+1)));
    o=copy(all.outside||{roof:{type:'hip'},planting:'realistic'});       // a new garden has realistic plants. One without the setting keeps its simple ones
    start=JSON.stringify(all.outside??null);on=!!all.outside;chosen=null;tool=null;points=[];hover=held=null;undone=[];
    $('ouOn').checked=on;$('ouType').dataset.of='';
    look();settings();dialog.showModal();dialog.scrollTop=0;paint();
  };
  for(const kind of Object.keys(words)) $('ouDraw-'+kind).onclick=()=>{tool=tool===kind?null:kind;points=[];hover=null;chosen=null;if(['area','plant','light'].includes(tool)) choices('ouNew',{area:grounds,plant:rules.plants,light:rules.lights}[tool]);if(tool==='area') $('ouNew').value=wet()?'decking':'paving';if(tool==='plant'){$('ouNew').value=planted.type;$('ouNewName').value=planted.name;}paint();};
  $('ouDelete').onclick=()=>{
    if(!chosen) return;
    keep();if(chosen.kind==='plot') delete o.plot;else setList(chosen.kind,listOf(chosen.kind).filter((_,i)=>i!==chosen.i));
    chosen=null;look();paint();
  };
  $('ouUndo').onclick=()=>{if(undone.length){o=JSON.parse(undone.pop());chosen=null;points=[];look();settings();paint();}};
  board.onpointerdown=e=>{
    if(e.button!==0||held) return;
    e.preventDefault();board.focus({preventScroll:true});board.setPointerCapture(e.pointerId);
    const p=under(e), d=e.target.dataset||{};
    if(tool==='plant'||tool==='light'){const type=$('ouNew').value, name=tool==='plant'?$('ouNewName').value.trim():'';if(tool==='plant') planted={type,name};const at=p.map(near);
      add(tool,{type,at,...(name&&{name})});
      if(tool==='plant'&&$('ouCluster').checked){
        const shrubs=aroundPlant(o,outline,at);
        setList('plant',[...listOf('plant'),...shrubs]);
        o.planting='realistic';
        settings();
        tool=null;paint();
        $('ouPrompt').textContent=shrubs.length?'Added '+shrubs.length+' shrubs. Select any plant to edit it.':'No clear space for shrubs. Added the selected plant only.';
        return;
      }
      tool=null;return paint();}
    if(tool==='post'){add('post',{at:p.map(near)});tool=null;return paint();}
    if(UP.includes(tool)){add(tool,{at:p.map(near),...(tool==='dormer'&&dormerFits(p.map(near)))});tool=null;return paint();}
    if(tool==='gate'){add('gate',{at:onEdge(p),width:1200});tool=null;return paint();}
    if(tool){held={id:e.pointerId,from:p,box:points.length?null:snapped(p),fresh:true};return;}
    if(d.corner===undefined&&d.mid===undefined) chosen=d.kind?{kind:d.kind,...(d.i===undefined?{}:{i:+d.i})}:null;
    if(chosen){
      const q=thing(), was=JSON.stringify(o);let corner=d.corner===undefined?null:+d.corner, ring=null, box=false;
      if(!q||!['plant','light','post','gate',...UP].includes(chosen.kind)){
        box=boxed(chosen);ring=copy(chosen.kind==='pool'&&box?boxRing(q.at):ringOf(chosen));
        if(d.mid!==undefined){const i=+d.mid, r=ring[(i+1)%ring.length];ring.splice(i+1,0,[(ring[i][0]+r[0])/2,(ring[i][1]+r[1])/2]);corner=i+1;box=false;}
      }
      held={id:e.pointerId,from:p,ring,corner,box_:box,at:q?.at&&[...q.at],was};
      if(chosen.kind==='plot'&&corner===null) held.still=true;      // the plot is changed by its corners, so that a tap beside things does not move it
    }
    paint();
  };
  board.onpointermove=e=>{
    const p=under(e);
    if(tool){
      if(['plant','light','post','gate',...UP].includes(tool)) return;
      hover=snapped(p);
      if(held&&held.fresh&&Math.hypot(p[0]-held.from[0],p[1]-held.from[1])<=6*px()) return;
      if(held) held.fresh=false;
      return paint();
    }
    if(held?.id!==e.pointerId||held.still) return;
    const dx=p[0]-held.from[0], dy=p[1]-held.from[1];
    if(!held.moved&&Math.hypot(dx,dy)<=4*px()) return;
    held.moved=true;
    if(!held.ring) thing().at=chosen.kind==='gate'?onEdge(p):[near(held.at[0]+dx),near(held.at[1]+dy)];
    else if(held.corner!==null){
      const q=held.ring[held.corner], to=snapped([q[0]+dx,q[1]+dy],chosen);
      if(held.box_){const far=held.ring[(held.corner+2)%4];put(chosen,[far,to],true);}
      else put(chosen,held.ring.map((r,i)=>i===held.corner?to:r),false);
    }else{const to=snapped([held.ring[0][0]+dx,held.ring[0][1]+dy],chosen), by=[to[0]-held.ring[0][0],to[1]-held.ring[0][1]];put(chosen,held.ring.map(r=>[r[0]+by[0],r[1]+by[1]]),held.box_);}
    paint();
  };
  board.onpointerup=e=>{
    if(held?.id!==e.pointerId) return;
    const was=held, at=tool&&snapped(under(e));held=null;
    if(tool){
      if(was.box&&!was.fresh) return finish(boxRing([...was.box,...at]),true);
      if(points.length>2&&Math.hypot(at[0]-points[0][0],at[1]-points[0][1])<=9*px()) return finish(points,false);
      if(!points.length||Math.hypot(at[0]-points.at(-1)[0],at[1]-points.at(-1)[1])>2*px()) points.push(at);
      return paint();
    }
    if(was.moved){
      if(!was.ring||simpleRing(ringOf(chosen))) undone.push(was.was);
      else{o=JSON.parse(was.was);paint();$('ouPrompt').textContent='Its sides cannot cross, and it cannot be that small';return;}
      if(chosen.kind==='plot') look();
    }
    paint();
  };
  board.onpointercancel=()=>{if(held?.was) o=JSON.parse(held.was);held=null;paint();};
  dialog.oncancel=e=>{if(tool){e.preventDefault();points=[];tool=null;hover=null;paint();}};
  dialog.onkeydown=e=>{
    e.stopPropagation();
    if(['INPUT','SELECT'].includes(e.target.tagName)) return;
    if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='z'){e.preventDefault();$('ouUndo').click();}
    else if(e.key==='Backspace'||e.key==='Delete'){e.preventDefault();if(points.length){points.pop();paint();}else if(tool){tool=null;paint();}else $('ouDelete').click();}
    else if(e.target===board&&e.key.startsWith('Arrow')&&chosen&&chosen.kind!=='plot'&&!tool){
      const by={ArrowLeft:[-50,0],ArrowRight:[50,0],ArrowUp:[0,-50],ArrowDown:[0,50]}[e.key], q=thing();
      e.preventDefault();keep();
      if(q.shape) q.shape=q.shape.map(p=>[p[0]+by[0],p[1]+by[1]]);else if(chosen.kind==='gate') q.at=onEdge([q.at[0]+by[0],q.at[1]+by[1]]);else q.at=q.at.map((v,k)=>v+by[k%2]);
      paint();
    }
  };
  $('ouCancel').onclick=()=>dialog.close();
  $('ouSave').onclick=()=>{
    check();if($('ouSave').disabled) return;
    if(JSON.stringify(on?o:null)!==start) edit(()=>{
      const before=outsideNames(), after=on?outsideNames({outside:o}):[];
      if(on) all.outside=copy(o);else delete all.outside;
      if(on){const doc=roofJoins(o,all);if(doc!==all){if(doc.floors) all.floors=doc.floors;else all.rooms=doc.rooms;plan=planAt(floor);}}       // rooms that the roof now cuts through follow it
      if(all.tour){                                                 // a tour with an order of its own gets the new places at its end, and loses those that are gone
        const rooms=(all.floors||[all]).flatMap(l=>l.rooms||[]).map(r=>String(r.name));
        all.tour=[...all.tour.filter(t=>rooms.includes(String(t))||after.includes(String(t))||!before.includes(String(t))),...after.filter(n=>!before.includes(n)&&!all.tour.includes(n))];
        if(!all.tour.length) delete all.tour;
      }
    });
    dialog.close();
  };
}
