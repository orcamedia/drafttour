// A run is stored in the ordinary model/above rows. A unit of the library size is just its name. A unit with a width,
// a height or a number of fronts of its own is {unit, width, ...} (cabinets.py). Numeric spacers centre smaller fittings
// (especially mirrors). Here a bay is {base, w, n, top}: w its width, n its fronts (0: chosen by width), and one line, high, is
// the top of all wall and tall cabinets. topN: the doors of a wall cabinet, which only the YAML can set. They are kept.
// topFrom: where it starts above the floor when that is not where the other wall units start, or 0.
// over: drawers above the doors of a base unit. topNiche: the open niche below a wall cabinet, in mm.
const cabinetBases={base_unit:'Doors',drawer_unit:'Drawers',sink_unit:'Sink',tall_unit:'Tall cupboard',
  'tall_unit+hanging':'Wardrobe: long rail','tall_unit+double_hanging':'Wardrobe: two rails','tall_unit+shelves':'Wardrobe: shelves','tall_unit+hanging_drawers':'Wardrobe: rail over drawers',
  'drawer_unit+gas_hob':'Gas hob on drawers','base_unit+gas_hob':'Gas hob on doors',
  'drawer_unit+induction_hob':'Induction hob on drawers','base_unit+induction_hob':'Induction hob on doors',
  'base_unit+1_over':'Drawer over doors','base_unit+2_over':'Two drawers over doors',
  washing_machine:'Washer',oven_unit:'Oven & hob','oven_unit+black_oven':'Black oven & hob',dishwasher:'Dishwasher',tall_oven:'Tall oven','tall_oven+black_oven':'Black tall oven',filler:'Filler',side_panel:'Side panel',fridge:'Fridge',tower:'Fridge + cupboards',
  'fridge+black_doors':'Black fridge','tower+black_doors':'Black fridge + cupboards',
  'fridge+black_bottom_freezer':'Black fridge-freezer','tower+black_bottom_freezer':'Black fridge-freezer + cupboards'};
const cabinetTops={'':'None',wall_unit:'Wall cabinet','wall_unit+glass_doors':'Glass doors','wall_unit+framed_glass':'Framed glass','wall_unit+open_shelves':'Open shelves','wall_unit+hood':'Slim hood','wall_unit+niche':'Cabinet + niche','wall_unit+glass_doors+niche':'Glass + niche','wall_unit+framed_glass+niche':'Framed + niche',wall_filler:'Wall filler',arched_mirror:'Mirror',cooker_hood:'Hood'};
// What a unit is made with (with in the plan) follows its name after a +. In a bay it is add, or topAdd for the unit above.
const cabinetKey=(name,add)=>add?name+'+'+add:name;
const cabinetHigh=2220, cabinetWall=1500, cabinetNiche=200;
const cabinetBaseKey=b=>cabinetKey(b.base,b.add)+(b.over?'+'+b.over+'_over':'');
const cabinetTopKey=b=>cabinetKey(b.top,b.topAdd)+(b.topNiche?'+niche':'');
const cabinetRise=['tall_unit','side_panel','tall_oven'], cabinetHangs=top=>['wall_unit','wall_filler'].includes(top); // these end at the line high
const cabinetBoard=name=>Object.hasOwn(DATA.cabinetRules.boards,name);
const cabinetModel=base=>base==='tower'?'fridge':base;
const cabinetSizes=name=>cabinetBoard(name)?[DATA.cabinetRules.boards[name],{filler:900,side_panel:cabinetHigh,wall_filler:720}[name],600]:library[cabinetModel(name)].size.map(Math.round);
const cabinetInside=add=>DATA.cabinetRules.inside.includes(add); // a wardrobe that shows what is in it. Its doors are glass, and without a number it has none
const cabinetTall=name=>cabinetSizes(name)[1]>1500;
// [name, width, how it is made] of one entry in a row, as cabinets.py reads it.
function cabinetUnit(u){
  if(typeof u==='number')return [null,u];
  if(typeof u==='string')return cabinetBoard(u)?[u,cabinetSizes(u)[0],{}]:[u,cabinetSizes(u)[0]];
  const made={},n=u[DATA.cabinetRules.split[u.unit]];
  if(n)made.fronts=n;
  if(u.height)made.height=u.height;
  if(u.with)made.with=u.with;
  if(u.unit==='base_unit'&&u.drawers)made.drawers=u.drawers;
  if(u.niche)made.niche=u.niche;
  if(u.start)made.start=u.start;
  return [u.unit,u.width||cabinetSizes(u.unit)[0],made];
}
// Upper units get the wall_start of their run, unless they have a start. As hung() in cabinets.py.
const hungUnits=(units,start)=>start?units.map(([name,w,made])=>name?[name,w,{start,...made}]:[name,w]):units;
const cabinetWidths=name=>{
  const {limits,split}=DATA.cabinetRules;
  if(cabinetBoard(name))return limits.board;
  return name==='tower'||!split[name]?limits.stretch.map(k=>Math.round(cabinetSizes(name)[0]*k)):limits.width;
};
const cabinetTopWidth=({top,w})=>{
  if(top==='arched_mirror')return cabinetSizes(top)[0];
  const [low,high]=cabinetWidths(top);
  return Math.min(high,Math.max(low,w));
};
function cabinetEntry(name,w,{n,height,add,over,niche,start}={}){
  const u={unit:cabinetModel(name)};
  if(w!==cabinetSizes(name)[0])u.width=w;
  if(n)u[DATA.cabinetRules.split[name]]=n;
  if(height)u.height=height;
  if(over)u.drawers=over;
  if(niche)u.niche=niche;
  if(start)u.start=start;
  if(add)u.with=add;
  return Object.keys(u).length>1?u:u.unit;
}
function cabinetBase({base,w,n,add,over},high=cabinetHigh){
  const height=base==='tower'?high:cabinetRise.includes(base)&&high!==cabinetHigh?high:0;
  return cabinetEntry(base,w,{n,height,add,over});
}
function cabinetAbove(bays,high=cabinetHigh,start=cabinetWall){
  const row=[];
  function gap(n){
    if(n<=0)return;
    if(typeof row.at(-1)==='number')row[row.length-1]+=n;
    else row.push(n);
  }
  for(const bay of bays){
    if(!bay.top){gap(bay.w);continue;}
    const wide=cabinetTopWidth(bay),margin=(bay.w-wide)/2,from=bay.topFrom||start;
    gap(margin);
    row.push(cabinetEntry(bay.top,wide,{n:bay.topN,add:bay.topAdd,niche:bay.topNiche,height:cabinetHangs(bay.top)&&high-from!==cabinetHigh-cabinetWall?high-from:0,start:from!==start&&from}));
    gap(margin);
  }
  if(typeof row.at(-1)==='number')row.pop();
  return row;
}
// How much the units of a joined kitchen stretch: k along the main run and k2 along its sides. As fit() in cabinets.py.
// A corner reaches as far along one wall as the cabinets on the other wall are deep, and a little more.
const cabinetCorner=(o,side)=>o.corner||(o[side]?.depth||o.depth||600)+DATA.cabinetRules.filler;
function joinedFit(obj,wide,deep){
  const read=q=>q.model.map(cabinetUnit),sides={},C=cabinetCorner(obj);
  let free=wide;
  for(const s of ['left','right'])if(obj[s]){sides[s]=read(obj[s]);free-=cabinetCorner(obj,s)+(obj[s].overhang||0);}
  return {sides,k:Math.max(100,free)/reach(read(obj)),k2:Math.max(100,deep-C)/Math.max(...Object.values(sides).map(reach))};
}
// Only offer editing for rows that this designer writes the same way again, so nothing moves or gets lost.
function cabinetRun(obj){
  if(!['cabinet','kitchen'].includes(obj.type)||!Array.isArray(obj.model))return null;
  const heights=new Set(),start=obj.wall_start||cabinetWall,sides={},free={},deep={};
  for(const [side,run] of [['main',obj],['left',obj.left],['right',obj.right],['back',obj.island?.model&&obj.island]])if(run){
    sides[side]=cabinetBays(run,heights,start);
    if(!sides[side])return null;
    if(run.overhang)free[side]=run.overhang;
    if(side!=='main'&&run.depth)deep[side]=run.depth;
  }
  const island=obj.island;
  if(island){
    if(Object.values(sides).flat().some(b=>!cabinetLow(b)))return null;
    if(island.overhang)free.back=island.overhang;
  }
  return heights.size>1?null:{sides,free,deep,high:[...heights][0]||cabinetHigh,start:obj.wall_start||cabinetWall};
}
function cabinetBays(obj,heights,start){
  const name=u=>u.unit||u;
  if(obj.model.length>12||!obj.model.every(u=>typeof u!=='number'&&name(u)!=='tower'&&Object.hasOwn(cabinetBases,name(u))))return null;
  const bays=obj.model.map(cabinetUnit).map(([base,w,made])=>{
    if(made?.height)heights.add(made.height);
    else if(cabinetRise.includes(base))heights.add(cabinetHigh);
    return {base:base==='fridge'&&made?.height?'tower':base,w,n:made?.fronts||0,add:made?.with||'',over:made?.drawers||0,top:'',topAdd:'',topNiche:0,topFrom:0};
  });
  if(!bays.every(b=>Object.hasOwn(cabinetBases,cabinetBaseKey(b))))return null;
  if(obj.above?.some(u=>typeof u==='number'&&u<2))return null; // a gap that only keeps a corner open. The designer would leave it out
  let x=0;
  for(const u of obj.above||[]){
    const [top,width,made]=cabinetUnit(typeof u==='number'||cabinetBoard(name(u))||Object.hasOwn(library,name(u))?u:0);
    if(!top){x+=width;continue;}
    if(!Object.hasOwn(cabinetTops,cabinetTopKey({top,topAdd:made?.with,topNiche:made?.niche})))return null;
    if(cabinetHangs(top))heights.add((made?.start||start)+(made?.height||cabinetHigh-cabinetWall));
    let end=0;
    const bay=bays.find(({w})=>(end+=w)>x);
    if(!bay||bay.top||cabinetTall(bay.base)||Math.abs(end-(bay.w+width)/2-x)>1)return null;
    bay.top=top;bay.topN=made?.fronts;bay.topAdd=made?.with||'';bay.topNiche=made?.niche||0;bay.topFrom=made?.start&&made.start!==start?made.start:0;
    if(Math.abs(cabinetTopWidth(bay)-width)>1)return null;
    x+=width;
  }
  return bays;
}
const cabinetLow=({base,top})=>DATA.cabinetRules.low.includes(base)&&!top; // fits in an island
const cabinetOutline=i=>i.left||i.right?'M'+cabinetRing(i).map(p=>p.join(' ')).join('L')+'Z':'M'+(-i.w/2)+' '+(-i.l/2)+'h'+i.w+'v'+i.l+'h'+(-i.w)+'Z';
// The floor under a joined kitchen on the plan. What lies inside the L or the U stays free.
function cabinetFootprint(obj,x,y,w,h){
  const turn=faces.indexOf(obj.face||'down'),[wide,deep]=turn%2?[h,w]:[w,h],a=turn*Math.PI/2-(obj.angle||0)*Math.PI/180,c=Math.cos(a),s=Math.sin(a);
  return cabinetRing({...obj,...rowOf(obj,wide,deep),w:wide,l:deep}).map(([p,q])=>[x+w/2+p*c+q*s,y+h/2-p*s+q*c]);
}
// The lines between the units, the sink, the hob, and a cross for what is tall.
function cabinetPlan(item){
  let path='';
  const joined=item.left||item.right||item.island;
  if(item.island){ // the back of its cabinets, under the worktop
    const {end,over,back,step}=islandParts(item),x=item.w/2-end;
    for(const v of new Set([step?step+UPSTAND:over,over+back]))if(v)path+='M'+(-x)+' '+(v-item.l/2)+'H'+x;
  }
  for(const q of cabinetLegs(item)){
    const c=[1,0,-1,0][(q.turn+4)%4],s=[0,1,0,-1][(q.turn+4)%4],l=q.l;
    const front=q.tall-l/2; // tall cabinets can be deeper than the rest
    const at=(x,z)=>(q.x+x*c+z*s)+' '+(q.z-x*s+z*c),line=(...points)=>'M'+points.map(p=>at(...p)).join('L');
    let x=-q.w/2;
    if(joined)path+=line([x,-l/2],[x,l/2])+line([-x,-l/2],[-x,l/2]);
    for(const [name,wide,made] of q.units){
      const centre=x+wide/2;
      if(x>-q.w/2)path+=line([x,-l/2],[x,l/2]);
      if(name==='sink_unit')path+=line([centre-wide*.38,-l*.3],[centre+wide*.38,-l*.3],[centre+wide*.38,l*.3],[centre-wide*.38,l*.3])+'Z';
      if(name==='oven_unit'||made?.with?.endsWith('_hob'))for(const a of [-1,1])for(const b of [-1,1]){
        const r=Math.min(l,wide)*.11,[u,v]=at(centre+a*wide*.21,b*l*.2).split(' ').map(Number);
        path+='M'+(u-r)+' '+v+'a'+r+' '+r+' 0 1 0 '+(2*r)+' 0a'+r+' '+r+' 0 1 0 '+(-2*r)+' 0';
      }
      if(TALL_UNITS.includes(name)&&name!=='side_panel')path+=line([x,-l/2],[x+wide,front])+line([x+wide,-l/2],[x,front]);
      x+=wide;
    }
  }
  return path;
}
// Search around the view centre, using the same obstacles as furniture placement.
function cabinetPosition(w,h){
  const blocks=walkObstacles(true);
  const left=Math.round(cx-w/2),top=Math.round(cy-h/2);
  const step=Math.max(100,Math.round(span/100));
  for(let r=0;r<=12;r++)for(let i=-r;i<=r;i++)for(let j=-r;j<=r;j++){
    if(Math.max(Math.abs(i),Math.abs(j))!==r)continue;
    const x=left+i*step,y=top+j*step,box=[x,y,x+w,y+h],centre=[x+w/2,y+h/2];
    if(!insideRing(M.outline,centre)||crossesFootprint(M.outline,box))continue;
    if(!blocks.some(q=>Array.isArray(q[0])?insideRing(q,centre)||crossesFootprint(q,box):overlaps(box,q)))return {x,y};
  }
  return {x:left,y:top,occupied:true};
}
function setupCabinetry(){
  const dialog=$('cabDialog'), list=$('cabRows'), width=$('cabWidth'),depth=$('cabDepth'),top=$('cabTop'),long=$('cabLong'),corner=$('cabCorner'),free=$('cabFree'),ends=$('cabEnds'),splash=$('cabSplash'),sideDepth=$('cabSideDepth'),tallDepth=$('cabTall'),handles=$('cabHandles'),plinth=$('cabPlinth'),board=$('cabPanel'),lights=$('cabLights'),wood=$('cabWood'),hood=$('cabHood'),bar=$('cabBar');
  const {limits,split,colours,filler,joined,hob,flue,knees,ends:thick}=DATA.cabinetRules;
  dialog.onkeydown=e=>e.stopPropagation();
  // sides holds the bays of every run. bays are those of the run on screen, side is its name
  let sides,side,bays,overhang={},deep={},target,paint={},cover={},wasIsle=false;
  const round=()=>sides.left||sides.right, isle=()=>$('cabShape').value.startsWith('island'), names={main:'Along the back',left:'Left side',right:'Right side'}, called=s=>isle()?s==='back'?'Back of the island':'Front of the island':names[s], runs=()=>['left','main','right','back'].filter(s=>sides[s]);
  const cornerSize=s=>Number(corner.value)||(deep[s]||Number(depth.value))+filler; // along the main run. Without a side: along the sides
  const start=$('cabStart'),each=$('cabEach'),starts=()=>start.value===''?cabinetWall:Number(start.value),fromOf=b=>b.topFrom||starts();
  function show(name){side=name;bays=sides[name];}
  function turn(name){ // the tabs of a joined kitchen
    show(name);
    $('cabSides').innerHTML=runs().map(s=>'<button type="button" role="tab" data-side="'+s+'" aria-selected="'+(s===side)+'">'+called(s)+'</button>').join('');
    $('cabSides').hidden=runs().length<2;$('cabJoin').hidden=!round();
    $('cabFreeRow').hidden=!isle()&&side==='main';
    $('cabSideDeep').hidden=side==='main';$('cabEndsRow').hidden=$('cabIsleRow').hidden=!isle();
    $('cabSideWord').textContent=isle()?'Back cabinets deep (mm)':'Depth of this side (mm)';sideDepth.placeholder=isle()?'Half':'As the back';
    $('cabFreeWord').textContent=isle()?'Overhang for stools (mm)':'Stands free, overhang (mm)';free.placeholder=isle()?'None':'Against the wall';
    for(const id of ['cabTopRow','cabStartRow','cabWallRow','cabBoardLabel','cabHue-wall','cabHue-tall','cabAboveWord'])$(id).hidden=isle(); // they need a wall
    free.value=overhang[isle()?'back':side]||'';sideDepth.value=deep[side]||'';
  }
  const plain=key=>key==='plinth'?'#1b1b1c':key==='splashback'?colour('worktop'):all.palette?.[key==='worktop'?'stone':'char']||(key==='worktop'?'#d3cabd':'#3b3a38');
  const made=key=>cover[key]||(key==='splashback'&&!paint.splashback?cover.worktop:undefined);  // wood or stone. A splashback goes with the worktop
  const colour=key=>paint[key]||(made(key)?DATA.photos[made(key)].color:plain(key));
  $('cabColours').innerHTML=colours.map(k=>'<label id="cabHue-'+k+'">'+({base:'Base fronts',wall:'Wall fronts',tall:'Tall fronts',worktop:'Worktop',splashback:'Splashback',plinth:'Plinth'})[k]+'<input type="color" id="cab-'+k+'"><select id="cabMade-'+k+'" aria-label="Material of the '+k+(['base','wall','tall'].includes(k)?' fronts':'')+'"><option value="">'+(k==='splashback'?'As the worktop':'Painted')+'</option>'+
    COVERS.filter(([group])=>group!=='Fabric').map(([group,kinds])=>'<optgroup label="'+group+'">'+kinds.map(kind=>'<option value="'+kind+'">'+escapeText(DATA.photos[kind].name)+'</option>').join('')+'</optgroup>').join('')+'</select></label>').join('');
  const total=s=>(sides[s]||[]).reduce((sum,b)=>sum+b.w,0);
  const natural=()=>isle()?Math.max(total('main'),total('back'))+2*(thick[ends.value]||0):total('main')+['left','right'].reduce((sum,s)=>sum+(sides[s]?cornerSize(s)+(overhang[s]||0):0),0);
  const naturalLong=()=>round()?cornerSize()+Math.max(total('left'),total('right')):0;
  const refit=()=>{width.value=natural();long.value=naturalLong();};
  function problem(){
    const wideDepth=Number(depth.value),high=Number(top.value),wide=Number(width.value);
    const numbers=[[splash,'splashback height',...joined.splashback],[plinth,'plinth height',...joined.plinth],[board,'height of the board above',...joined.top_panel]];
    if(round())numbers.push([corner,'corner size',Math.max(wideDepth,...['left','right'].filter(s=>sides[s]).map(s=>deep[s]||wideDepth))+filler,1500],[tallDepth,'depth of tall cabinets',...joined.tall_depth]);
    if(isle())numbers.push([hood,'width of the hood',...joined.hood],[bar,'height of the bar',...joined.bar]);
    for(const s of ['left','right'])if(sides[s]&&deep[s]&&!(deep[s]>=joined.depth[0]&&deep[s]<=joined.depth[1]))return names[s]+': enter a depth from '+joined.depth[0]+' to '+joined.depth[1]+' mm, or leave it empty.';
    for(const [input,word,low,most] of numbers)if(input.value!==''&&!(+input.value>=low&&+input.value<=most))return 'Enter a '+word+' from '+low+' to '+most+' mm, or leave it empty.';
    for(const s of ['left','right'])if(sides[s]&&overhang[s]){
      if(!(overhang[s]>=joined.overhang[0]&&overhang[s]<=joined.overhang[1]))return names[s]+': enter an overhang from '+joined.overhang[0]+' to '+joined.overhang[1]+' mm, or leave it empty.';
      if(sides[s].some(b=>b.top))return names[s]+': a side with an overhang stands free of the wall. Set everything above it to None.';
    }
    if(isle()){
      const over=overhang.back||(sides.back?0:20),back=sides.back?deep.back||(wideDepth-over)/2:0,ok=v=>v>=joined.depth[0]&&v<=joined.depth[1];
      if(overhang.back&&!(overhang.back>=joined.overhang[0]&&overhang.back<=joined.overhang[1]))return 'Enter an overhang from '+joined.overhang[0]+' to '+joined.overhang[1]+' mm, or leave it empty.';
      if(hood.value!==''&&!hoodOver())return 'A hood needs a hob below it. Choose a base unit with a hob.';
      if(hood.value!==''&&M.ceil-(target?.obj.above_floor||0)<HOOD_LOW+flue)return 'The ceiling is too low for a hood. It needs '+(HOOD_LOW+flue)+' mm.';
      if(bar.value!==''&&!(overhang.back>=knees))return 'A raised bar needs an overhang of '+knees+' mm or more, for the knees.';
      if(bar.value!==''&&sides.back?.some(b=>cooks(b)||b.base==='sink_unit'))return 'A sink or a hob at the back would be under the raised bar. Move it to the front.';
      if(sides.back&&!ok(back))return 'The cabinets at the back would be '+back+' mm deep. They can be '+joined.depth[0]+' to '+joined.depth[1]+' mm.';
      if(!ok(wideDepth-over-back))return 'The cabinets at the front would be '+(wideDepth-over-back)+' mm deep. They can be '+joined.depth[0]+' to '+joined.depth[1]+' mm. Change the depth of the island.';
      if(sides.back&&Math.min(total('main'),total('back'))<total('main')*.75||total('main')<total('back')*.75)return 'The units at the front are '+total('main')+' mm wide together and those at the back '+total('back')+' mm. Both sides are as wide as the island, so bring them closer.';
    }else if(!(wideDepth>=350&&wideDepth<=900))return 'Enter a depth from 350 to 900 mm.';
    for(const s of runs()){
      const error=runProblem(sides[s],high);
      if(error)return (runs().length>1?called(s)+' · ':'')+error;
    }
    for(const [value,ideal,word] of [[wide,natural(),'width'],...(round()?[[Number(long.value),naturalLong(),'length']]:[])])
      if(!(value>=ideal*.75&&value<=ideal*1.25))return 'Enter a '+word+' from '+Math.ceil(ideal*.75)+' to '+Math.floor(ideal*1.25)+' mm.';
    if(round()){
      const fixed=natural()-total('main');
      if(wide-fixed<total('main')*.75)return 'Enter a width of '+Math.ceil(fixed+total('main')*.75)+' mm or more, so that the units fit between the corners.';
    }
    return '';
  }
  const cooks=b=>b.base==='oven_unit'||!!b.add?.endsWith('_hob'),hoodOver=()=>['main','back'].find(s=>sides[s]?.some(cooks)); // the side with the hob that the hood hangs over
  function runProblem(bays,high){
    for(const [i,{base,w,n,add}] of bays.entries()){
      const [least,most]=cabinetWidths(base),low=add?.endsWith('_hob')?Math.max(least,hob):least,at='Unit '+(i+1)+': ';
      if(!(w>=low&&w<=most))return at+'enter a width from '+low+' to '+most+' mm.';
      const kind=split[base],range=limits[kind];
      if(n&&!(Number.isInteger(n)&&n>=range[0]&&n<=range[1]))return at+'enter '+range[0]+' to '+range[1]+' '+kind+', or leave it empty.';
      if(kind==='doors'&&n*100>w)return at+n+' doors need a width of '+n*100+' mm or more.';
    }
    const low=bays.some(b=>b.base==='tall_oven')?cabinetHigh:limits.tall[0];
    const wrong=bays.findIndex(b=>b.top&&!(fromOf(b)>=limits.start[0]&&fromOf(b)<=limits.start[1]));
    if(wrong>=0)return (bays[wrong].topFrom?'Unit '+(wrong+1)+': enter':'Enter')+' where wall units start, from '+limits.start[0]+' to '+limits.start[1]+' mm.';
    const lines=bays.some(b=>cabinetHangs(b.top)||[...cabinetRise,'tower'].includes(b.base));
    const most=Math.min(limits.tall[1],...(bays.some(b=>cabinetHangs(b.top))?[Math.min(...bays.filter(b=>cabinetHangs(b.top)).map(fromOf))+limits.wall[1]]:[]));
    if(lines&&!(high>=low&&high<=most))return 'Enter a top from '+low+' to '+most+' mm.';
    const small=bays.findIndex(b=>cabinetHangs(b.top)&&high-fromOf(b)<limits.wall[0]);
    if(small>=0)return 'Unit '+(small+1)+': its wall cabinet needs '+limits.wall[0]+' mm. Let it start at '+(high-limits.wall[0])+' mm or lower.';
    const niche=bays.find(b=>b.topNiche&&high-fromOf(b)-b.topNiche<250);
    if(niche)return 'An open niche of '+niche.topNiche+' mm needs a top of '+(fromOf(niche)+niche.topNiche+250)+' mm or more.';
    const end=high+(lines?+board.value:0);
    const reach=Math.max(...bays.flatMap(b=>[[...cabinetRise,'tower'].includes(b.base)?end:cabinetSizes(b.base)[1],
      cabinetHangs(b.top)?end:b.top?fromOf(b)+cabinetSizes(b.top)[1]:0]));
    return reach+(target?.obj.above_floor||0)>M.ceil?'This run is taller than the ceiling.':'';
  }
  function planView(){ // the whole kitchen from above, with the run on screen marked
    const obj=built(),long_=isle()?+depth.value:+long.value,run={...obj,...rowOf(obj,+width.value,long_),w:+width.value,l:long_},q=cabinetLegs(run).find(q=>q.side===side);
    const [w,l]=q.turn%2?[q.l,q.w]:[q.w,q.l];
    return '<svg aria-hidden="true" viewBox="'+[-run.w/2-40,-run.l/2-40,run.w+80,run.l+80].join(' ')+'" stroke="#5b554d" stroke-width="18"><path fill="#fff" d="'+cabinetOutline(run)+'"/><rect fill="#e3cdbc" x="'+(q.x-w/2)+'" y="'+(q.z-l/2)+'" width="'+w+'" height="'+l+'"/><path fill="none" d="'+cabinetPlan(run)+'"/></svg>';
  }
  function built(){ // the settings of the plan that the designer decides
    const high=+top.value,run=bays=>{
      const above=cabinetAbove(bays,high,starts());
      return {model:bays.map(b=>cabinetBase(b,high)),...(above.length&&{above})};
    };
    const obj={type:$('cabKind').value==='kitchen'?'kitchen':'cabinet',...run(sides.main)};
    for(const s of ['left','right'])if(sides[s])obj[s]={...run(sides[s]),...(overhang[s]&&{overhang:overhang[s]}),...(deep[s]&&{depth:deep[s]})};
    if(isle())obj.island={...(sides.back&&{model:run(sides.back).model}),...(overhang.back&&{overhang:overhang.back}),...(sides.back&&deep.back&&{depth:deep.back}),...(ends.value&&{ends:ends.value}),...(hood.value!==''&&{hood:+hood.value}),...(bar.value!==''&&{bar:+bar.value})};
    if(round()&&+depth.value!==600)obj.depth=+depth.value;
    if(round()&&tallDepth.value!=='')obj.tall_depth=+tallDepth.value;
    if(round()&&corner.value!=='')obj.corner=+corner.value;
    if(splash.value!=='')obj.splashback=+splash.value;
    if(!isle()&&starts()!==cabinetWall&&runs().some(s=>sides[s].some(b=>b.top)))obj.wall_start=starts();
    if(handles.value)obj.handles=handles.value;
    if(plinth.value!=='')obj.plinth=+plinth.value;
    if(lights.value)obj.under_lights=true;
    if(wood.value)obj.wood=true;
    if(board.value!=='')obj.top_panel=+board.value;
    const own=Object.fromEntries(Object.entries(paint).filter(([k])=>k!=='splashback'||splash.value!==''));
    if(Object.keys(own).length)obj.fronts=own;
    const finishes=Object.fromEntries(Object.entries(cover).filter(([k])=>k!=='splashback'||splash.value!==''));
    if(Object.keys(finishes).length)obj.finishes=finishes;
    return obj;
  }
  function preview(){
    const units=total(side),high=Number(top.value),error=problem();
    const wide=round()||isle()?units:Number(width.value);
    $('cabError').textContent=error;
    $('cabApply').disabled=!!error;
    $('cabSize').textContent=(runs().length>1?called(side)+' · units ':'Units together ')+units+' mm';
    for(const k of colours){$('cab-'+k).value=colour(k);$('cabMade-'+k).value=cover[k]||'';}
    $('cabHue-splashback').hidden=splash.value==='';
    if(!(units>0&&units<20000&&high<5000))return false;
    const roof=Math.max(2350,high+60+Number(board.value));
    let x=0,art=splash.value>0&&!overhang[side]?'<rect x="0" y="'+(roof-900-splash.value)+'" width="'+units+'" height="'+Number(splash.value)+'" fill="'+escapeText(colour('splashback'))+'"/>':'';
    const panel=(left,bottom,w,h,color)=>'<rect x="'+left+'" y="'+(roof-bottom-h)+'" width="'+Math.max(0,w)+'" height="'+Math.max(0,h)+'" fill="'+escapeText(color)+'" rx="10"/>';
    const across=(w,n,low,h,color)=>{for(let j=0;j<n;j++)art+=panel(x+j*w/n+7,low,w/n-14,h,color);};
    if(isle()&&+bar.value>930)art+=panel(0,900,units,bar.value-930,colour('base'))+panel(0,bar.value-30,units,30,colour('worktop'));
    const under=isle()&&+hood.value>0&&hoodOver()===side?bays.findIndex(cooks):-1;
    for(const [nth,bay] of bays.entries()){
      if(nth===under){const mid=x+bay.w/2,wide=Math.min(+hood.value,units),left=Math.max(0,Math.min(units-wide,mid-wide/2));art+=panel(left+wide/2-150,HOOD_LOW+60,300,roof-HOOD_LOW-60,'#aab4b8')+panel(left,HOOD_LOW,wide,60,'#8b9da5');}
      const {base,w,add,over}=bay,steel=add?.startsWith('black')?'#25282b':'#aab4b8',tall=cabinetTall(base),n=bay.n||(w>500?2:1);
      if(tall){
        const own=base==='tall_unit'?high:cabinetSizes(base)[1],color=colour('tall');
        art+=panel(x,0,w,base==='fridge'?own:high,color);
        if(board.value>0&&base!=='fridge')art+=panel(x,high,w,+board.value,color);
        if(base==='side_panel');
        else if(cabinetInside(add)){ // rails, shelves and drawers, and the frames of glass doors
          const q=insideOf(add,high,Number(plinth.value)||100),dark='#8d857a';
          art+=panel(x+18,q.floor,w-36,high-18-q.floor,dark);
          for(const y of q.shelves)art+=panel(x+18,y,w-36,18,color);
          for(const y of q.rails)art+=panel(x+18,y,w-36,25,'#d5dadd');
          for(const [a,b] of q.drawers)art+=panel(x+18,a+2,w-36,b-a-24,color);
          for(let j=0;j<(bay.n||0);j++)art+='<rect x="'+(x+j*w/bay.n+12)+'" y="'+(roof-high+8)+'" width="'+(w/bay.n-24)+'" height="'+(high-120)+'" fill="#cfe3e8" fill-opacity=".45" stroke="#1d1e20" stroke-width="20"/>';
        }
        else if(base==='tall_unit'){across(w,n,105,1120,color);across(w,n,1235,high-1240,color);}
        else if(base==='tall_oven'){
          for(const y of [700,1300])art+=panel(x+10,y,w-20,y===700?590:380,add?'#1d1e20':'#193946');
          if(high>own)across(w,n,own,high-own-5,color);
        }else{
          art+=add==='black_doors'?[0,1].map(j=>panel(x+8+j*(w-16)/2,30,(w-16)/2,own-40,steel)).join(''):panel(x+8,30,w-16,660,steel)+panel(x+8,700,w-16,own-710,steel);
          if(base==='tower')across(w,w>500?2:1,own,high-own-5,color);
        }
      }else{
        const color=colour('base'),rows=base==='drawer_unit'?bay.n||3:1;
        art+=panel(x,0,w,870,color);
        if(over){across(w,n,105,580,color);across(w,over,695,165,color);}
        else if(base!=='filler')for(let j=0;j<rows;j++)across(w,['base_unit','sink_unit'].includes(base)?n:1,105+j*760/rows,760/rows-8,color);
        if(['oven_unit','washing_machine','dishwasher'].includes(base))art+=panel(x+60,180,w-120,510,add?'#1d1e20':'#193946');
        art+=panel(x,865,w,35,colour('worktop'));
        if(add?.endsWith('_hob'))art+=panel(x+w*.08,900,w*.84,add==='gas_hob'?42:14,'#25282b');
        if(base==='sink_unit')art+=panel(x+w/2-12,900,24,295,'#335966')+panel(x+w/2,1170,120,25,'#335966');
      }
      if(bay.top){
        const tw=cabinetTopWidth(bay),left=x+(w-tw)/2,from=fromOf(bay);
        if(board.value>0&&cabinetHangs(bay.top))art+=panel(left,high,tw,+board.value,colour('wall'));
        if(bay.top==='wall_filler')art+=panel(left,from,tw,high-from,colour('wall'));
        else if(bay.top==='wall_unit'){const low=from+(bay.topNiche||0);
          art+=panel(left,from,tw,high-from,colour('wall'));if(bay.topNiche)art+=panel(left+18,from+18,tw-36,bay.topNiche-18,'#8d857a');
          across(tw,bay.topN||(tw>500?2:1),low+5,high-low-10,{glass_doors:'#cfe3e8',framed_glass:'#cfe3e8',open_shelves:'#8d857a'}[bay.topAdd]||colour('wall'));
          if(bay.topAdd==='open_shelves'){const n=Math.round((high-from)/340);for(let j=1;j<n;j++)art+=panel(left+7,from+j*(high-from)/n,tw-14,22,colour('wall'));}
          if(bay.topAdd==='hood')art+=panel(left,from-6,tw,46,'#8b9da5');}
        else art+=panel(left,from,tw,cabinetSizes(bay.top)[1],bay.top==='arched_mirror'?'#c6e4ea':'#8b9da5');
      }
      x+=w;
    }
    const shown=error?units:wide;
    $('cabView').innerHTML='<svg aria-hidden="true" viewBox="-50 0 '+(shown+100)+' '+roof+'" stroke="#fff" stroke-width="8"><g transform="scale('+(shown/units)+' 1)">'+art+'</g></svg>'+((round()||isle())&&!error?planView():'');
    return !error;
  }
  function rows(){
    const options=(names,value)=>Object.entries(names).map(([n,label])=>'<option value="'+n+'"'+(n===value?' selected':'')+'>'+label+'</option>').join('');
    const bath=$('cabKind').value!=='kitchen',fits=([name])=>!isle()||DATA.cabinetRules.low.includes(name.split('+')[0]);
    const choices=(names,key)=>Object.fromEntries(Object.entries(names).filter(([name])=>!bath||name===key||
      !/hob|oven|dishwasher|fridge|tower|hood/.test(name)));
    list.innerHTML=bays.map((bay,i)=>[bay,i,cabinetBaseKey(bay),cabinetTopKey(bay)]).map(([{base,w,n,add},i,key,topKey])=>'<div><select aria-label="Base '+(i+1)+'" data-base="'+i+'">'+options(Object.fromEntries(Object.entries(choices(cabinetBases,key)).filter(fits)),key)+'</select>'+
      '<input type="number" data-mm step="any" required aria-label="Width of unit '+(i+1)+' in mm" data-wide="'+i+'" value="'+w+'">'+
      '<input type="number" step="1" min="1" placeholder="'+(cabinetInside(add)?'Open':'Auto')+'" aria-label="Doors or drawers of unit '+(i+1)+'" data-fronts="'+i+'" value="'+(n||'')+'"'+(split[base]?'':' disabled')+'>'+
      '<select'+(isle()?' style="visibility:hidden"':'')+' aria-label="Above '+(i+1)+'" data-top="'+i+'"'+(cabinetTall(base)||isle()?' disabled':'')+'>'+options(Object.fromEntries(Object.entries(choices(cabinetTops,topKey)).filter(([k])=>!k||k===topKey||(k==='wall_filler')===(base==='filler'))),topKey)+'</select>'+
      '<button type="button" data-left="'+i+'" aria-label="Move unit '+(i+1)+' left"'+(!i?' disabled':'')+'>←</button>'+
      '<button type="button" data-remove="'+i+'" aria-label="Remove unit '+(i+1)+'"'+(bays.length===1?' disabled':'')+'>×</button>'+
      (each.checked&&bays[i].top?'<label class="cabFrom">Starts at <input type="number" data-mm step="any" aria-label="Start of the wall unit above unit '+(i+1)+' in mm" data-from="'+i+'" placeholder="'+starts()+'" value="'+(bays[i].topFrom||'')+'"></label>':'')+'</div>').join('');
    $('cabMore').disabled=bays.length>=12;
    preview();
  }
  function change(fn){
    const before=[natural(),naturalLong()].join();
    fn();
    if(before!==[natural(),naturalLong()].join())refit();
    rows();
  }
  list.onchange=({target:{dataset:d,value}})=>change(()=>{
    if(d.base!==undefined){
      const bay=bays[d.base],[base,add='']=value.split('+'),over=add.endsWith('_over');bay.base=base;bay.add=over?'':add;bay.over=over?parseInt(add):0;bay.w=cabinetSizes(base)[0];bay.n=bay.topN=0;
      if(cabinetTall(base)||bay.top&&(bay.top==='wall_filler')!==(base==='filler')){bay.top=bay.topAdd='';bay.topNiche=0;}
    }else if(d.top!==undefined){const bay=bays[d.top];const [top,...more]=value.split('+');bay.top=top;bay.topAdd=more.find(k=>k!=='niche')||'';bay.topNiche=more.includes('niche')?bay.topNiche||cabinetNiche:0;bay.topN=0;}
    else if(d.wide!==undefined){bays[d.wide].w=Number(value);bays[d.wide].topN=0;}
    else if(d.fronts!==undefined)bays[d.fronts].n=Number(value);
    else if(d.from!==undefined)bays[d.from].topFrom=Number(value)||0;
  });
  list.onclick=({target:{dataset:d}})=>{
    if(d.remove!==undefined&&bays.length>1)change(()=>bays.splice(+d.remove,1));
    if(+d.left>0)change(()=>bays.splice(+d.left-1,0,...bays.splice(+d.left,1)));
  };
  const bay=(base,top='')=>({base,top,w:cabinetSizes(base)[0],n:0});
  $('cabMore').onclick=()=>{if(bays.length<12)change(()=>bays.push(bay('base_unit')));};
  // Sides start with units that suit most kitchens. The run between the corners keeps its own.
  const sideStart=s=>$('cabKind').value!=='kitchen'?[bay('drawer_unit')]:s==='left'?[bay('fridge'),bay('base_unit','wall_unit')]:[bay('base_unit','wall_unit'),bay('drawer_unit','wall_unit')];
  $('cabShape').onchange=()=>change(()=>{
    const shape=$('cabShape').value;
    if(isle()){ // it has no wall behind it, so only what lies under a worktop stays
      splash.value=lights.value=board.value='';top.value=cabinetHigh;
      for(const b of sides.main){b.top=b.topAdd='';b.topNiche=0;if(!cabinetLow(b))Object.assign(b,bay('base_unit'));}
    }else ends.value=hood.value=bar.value='';
    if(shape==='island2')sides.back??=sides.main.map(b=>({...bay('base_unit'),w:Math.min(limits.width[1],Math.max(limits.width[0],b.w))}));else{delete sides.back;delete deep.back;}
    if(isle())overhang.back??=300;else delete overhang.back;
    if(isle()!==wasIsle)depth.value=isle()?600+(sides.back?350:0)+overhang.back:$('cabKind').value==='kitchen'?600:500;
    else if(isle())depth.value=+depth.value+(sides.back?1:-1)*350;
    if(sides.back)deep.back??=350;
    wasIsle=isle();
    for(const s of ['left','right']){
      if(shape===s||shape==='both')sides[s]??=sideStart(s);
      else{delete sides[s];delete overhang[s];delete deep[s];}
    }
    turn(sides[side]?side:'main');
  });
  $('cabSides').onclick=({target:{dataset:{side:s}}})=>{if(s){turn(s);rows();}};
  free.oninput=()=>{if(isle()){overhang.back=Number(free.value)||0;preview();return;}overhang[side]=Number(free.value)||0;if(overhang[side])for(const b of bays){b.top=b.topAdd='';b.topNiche=0;}refit();rows();};
  sideDepth.oninput=()=>{deep[side]=Number(sideDepth.value)||0;refit();preview();};
  ends.onchange=()=>{refit();preview();};
  corner.oninput=()=>{refit();preview();};
  function preset(){
    const kitchen=$('cabKind').value==='kitchen',robe=$('cabKind').value==='wardrobe';
    overhang={};deep={};wasIsle=false;hood.value=bar.value=ends.value=corner.value=lights.value=splash.value=tallDepth.value=handles.value=plinth.value=board.value='';$('cabShape').value='';
    sides={main:kitchen?[bay('drawer_unit','wall_unit'),bay('sink_unit'),bay('oven_unit','cooker_hood'),bay('base_unit','wall_unit')]:
      robe?[['hanging',900],['double_hanging',900],['shelves',600],['hanging_drawers',900]].map(([add,w])=>({...bay('tall_unit'),add,w})):[bay('sink_unit','arched_mirror'),bay('drawer_unit')]};
    turn('main');
    paint={};cover={};top.value=cabinetHigh;start.value='';each.checked=false;
    depth.value=kitchen||robe?600:500;if(robe)lights.value='on';refit();
    rows();
  }
  $('cabKind').onchange=preset;
  $('cabFit').onclick=()=>change(()=>{for(const b of Object.values(sides).flat()){b.w=cabinetSizes(b.base)[0];b.topN=0;}refit();});
  $('cabCeil').onclick=()=>{top.value=Math.min(M.ceil-(target?.obj.above_floor||0)-board.value,limits.tall[1],Math.min(starts(),...runs().flatMap(s=>sides[s].filter(b=>cabinetHangs(b.top)).map(fromOf)))+limits.wall[1]);preview();};
  each.onchange=()=>{if(!each.checked)for(const b of Object.values(sides).flat())b.topFrom=0;rows();};
  start.oninput=()=>{preview();for(const e of list.querySelectorAll?.('[data-from]')||[])e.placeholder=starts();};
  for(const k of colours)$('cab-'+k).oninput=()=>{const v=$('cab-'+k).value;if(v===(made(k)?DATA.photos[made(k)].color:plain(k)))delete paint[k];else paint[k]=v;preview();};
  for(const k of colours)$('cabMade-'+k).onchange=()=>{const v=$('cabMade-'+k).value;if(v)cover[k]=v;else delete cover[k];delete paint[k];preview();}; // it starts in the colour of its photo
  depth.oninput=()=>{if(round())refit();preview();};
  width.oninput=long.oninput=top.oninput=splash.oninput=tallDepth.oninput=plinth.oninput=board.oninput=hood.oninput=bar.oninput=handles.onchange=lights.onchange=preview;
  $('cabCancel').onclick=()=>dialog.close();
  $('cabForm').onsubmit=e=>{
    e.preventDefault();
    if(!preview())return;
    const turned=['left','right'].includes(target?.obj.face),deep=round()?+long.value:+depth.value;
    const [w,h]=turned?[deep,+width.value]:[+width.value,deep];
    const {x,y,occupied}=target||cabinetPosition(w,h);
    const {model,above,left,right,island,depth:d,tall_depth,corner:c,splashback,wall_start,handles:h1,plinth:p1,under_lights,top_panel,wood:w1,fronts,finishes:f1,...kept}=target?.obj||{};
    const made={...kept,...built(),at:[x,y,x+w,y+h]}, keys=new Set([...Object.keys(target?.obj||{}),...Object.keys(made)]);
    const obj=Object.fromEntries([...keys].filter(k=>k in made).map(k=>[k,made[k]])); // the settings stay in the order they had
    dialog.close();
    if(layer!=='objects')chooseLayer('objects');
    edit(()=>{
      const items=plan.items??=[],index=target?target.i:items.length;
      items[index]=obj;selected='items-'+index;
    });
    $('hint').textContent=occupied?'No clear spot nearby · Drag the run to clear space before exporting':'Cabinetry saved · Drag into place or rotate to face the room';
  };
  function open(o){
    target=o;
    $('cabKind').value=o?o.obj.type:'kitchen';
    $('cabApply').textContent=o?'Apply changes':'Add to plan';
    if(o){
      const run=cabinetRun(o.obj);
      sides=run.sides;overhang=run.free;deep=run.deep;top.value=run.high;start.value=run.start===cabinetWall?'':run.start;each.checked=Object.values(sides).flat().some(b=>b.topFrom);paint={...o.obj.fronts};cover={...o.obj.finishes};
      corner.value=o.obj.corner??'';splash.value=o.obj.splashback??'';
      tallDepth.value=o.obj.tall_depth??'';plinth.value=o.obj.plinth??'';board.value=o.obj.top_panel??'';lights.value=o.obj.under_lights?'on':'';handles.value=['channel','brass'].includes(o.obj.handles)?o.obj.handles:'';wood.value=o.obj.wood?'on':'';
      $('cabShape').value=sides.left&&sides.right?'both':sides.left?'left':sides.right?'right':o.obj.island?sides.back?'island2':'island':'';
      ends.value=o.obj.island?.ends??'';hood.value=o.obj.island?.hood??'';bar.value=o.obj.island?.bar??'';wasIsle=isle();
      const [w,l]=['left','right'].includes(o.obj.face)?[o.h,o.w]:[o.w,o.h];
      width.value=w;long.value=l;depth.value=round()?o.obj.depth??600:l;
      turn('main');
      rows();
    }else preset();
    dialog.showModal();
  }
  $('cabNew').onclick=()=>open(null);
  return open;
}
