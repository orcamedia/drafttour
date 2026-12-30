// Tiles in two colours, for the editor. As drafttour/tilings.py, which says what they are: keep the two alike.
const TILE_SURFACE=['roughness','metalness','relief','normal','roughness_map']; // how rough or shiny it is stays with it
const TILE_JOINT='#9b968c', tilingLight=v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4, tilingSeen=v=>v<=.0031308?v*12.92:1.055*v**(1/2.4)-.055;
const tilingRgb=c=>[1,3,5].map(k=>tilingLight(parseInt(c.slice(k,k+2),16)/255)), tilingByte=v=>Math.floor(255*tilingSeen(Math.min(1,Math.max(0,v)))+.5);
// The finish of a surface as the tour shows it. Any other kind stays as it is.
function laidTiling(kinds,s){
  const q=kinds[s?.kind];
  if(!q) return s;
  const a=String(s.color??q.color).toLowerCase(), b=String(s.second??q.second).toLowerCase(), three=[a,b,TILE_JOINT].map(tilingRgb);
  const mean=[0,1,2].map(k=>three.reduce((n,c,i)=>n+c[k]*q.share[i],0));
  return {...Object.fromEntries(TILE_SURFACE.filter(k=>k in s).map(k=>[k,s[k]])),kind:s.kind+' '+a+' '+b,color:'#'+mean.map(v=>tilingByte(v).toString(16).padStart(2,'0')).join(''),scale:s.scale??q.size,rotation:s.rotation??0};
}
// What is painted: {color, gain, paint: [[red, green, blue], ring, places]}, the ground first
function tilingShapes(kinds,kind){
  const [name,a,b]=kind.split(' '), q=kinds[name], [first,second,joint]=[a,b,TILE_JOINT].map(tilingRgb), color=laidTiling(kinds,{kind:name,color:a,second:b}).color;
  const mean=tilingRgb(color).map(v=>Math.max(v,1e-4)), tone=t=>(t<0?joint:first.map((v,k)=>v+(second[k]-v)*t)).map((v,k)=>v/mean[k]);
  const gain=Math.max(...[0,...q.shapes.map(([t])=>t)].flatMap(tone)), ink=t=>tone(t).map(v=>tilingByte(v/gain));
  return {color,gain:Math.round(gain*1e4)/1e4,paint:[[ink(0),[[0,0],[1,0],[1,1],[0,1]],[[0,0]]],...q.shapes.map(([t,ring,at])=>[ink(t),ring,at])]};
}
function tilingPicture(kinds,kind){
  const q=kinds[kind.split(' ')[0]], {color,gain,paint}=tilingShapes(kinds,kind), c=document.createElement('canvas'), n=512;
  c.width=c.height=n;const g=c.getContext('2d');
  for(const [rgb,ring,at] of paint) for(const [x,y] of at){
    g.fillStyle='rgb('+rgb+')';g.beginPath();ring.forEach(([u,v],i)=>g[i?'lineTo':'moveTo']((u+x)*n,(v+y)*n));g.fill();
  }
  return {name:q.name,like:q.like,color,size:q.size,gain,rough:q.rough,map:c.toDataURL('image/png')};
}
// The same for a surface of this plan. Its picture is made on the first use, and the last ones are kept
const tilingsMade=[];
function laidFinish(s){
  const q=laidTiling(DATA.tilings,s);
  if(q===s||finishPhotos[q.kind]) return q;
  finishPhotos[q.kind]=tilingPicture(DATA.tilings,q.kind);tilingsMade.push(q.kind);
  if(tilingsMade.length>80) delete finishPhotos[tilingsMade.shift()];
  return q;
}
