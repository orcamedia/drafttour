// Regenerate with node drafttour/library/originals.cjs. Original static meshes,
// in millimetres with +Y up and +Z facing the room. No external assets.
'use strict';
const T=require('../vendor/three.min.js'), fs=require('node:fs'), path=require('node:path');
const target=file=>path.join(__dirname,file);
const styles=[
  ['Atoll','Tropical','ae7042','f5edda','337e74','593e30'],
  ['Lagoon','Luxury resort','815338','fff5e6','39758a','b58a52'],
  ['Birch','Scandinavian','d6ae80','ece9de','7c98a9','525858'],
  ['Reed','Japandi','ad885f','e1d5bc','969880','48372c'],
  ['Arc','Contemporary','715343','d7c7b5','ac6046','262c32'],
  ['Line','Minimalist','c8b499','f1eee8','b5b2a9','444541'],
  ['Forge','Industrial','936341','aab1ae','a55330','303738'],
  ['Cove','Mediterranean','ba854f','fff3db','456fa4','8a5937']
];
const manifest=JSON.parse(fs.readFileSync(target('models.json')));
const catalog=Object.fromEntries(Object.entries(manifest).filter(([,m])=>m.source!=='originals.cjs'));
const signs=[-1,1], tau=2*Math.PI, {sin,cos}=Math;
let pieces, palette;
const cube=new T.BoxGeometry(1,1,1), sphere=new T.SphereGeometry(.5,12,8);
// A round part gets the sides that its size needs. A leg of 40 mm is round with 16, and a table top of two metres shows
// every corner with them. Each count is one shape, shared by all the parts of a model that use it.
const shared={};
const sides=d=>d<250?16:d<650?32:d<1300?48:64;
const cylinder=d=>shared['c'+sides(d)]||=new T.CylinderGeometry(.5,.5,1,sides(d));
// What glows shows only its outline, so a globe needs more of them than a ball that is shaded.
const fine=d=>d<120?[12,8]:d<220?[20,14]:[28,18];
const ball=d=>shared['b'+fine(d)]||=new T.SphereGeometry(.5,...fine(d));
function part(shape,mat,x,y,z,w,h,d,rx=0,ry=0,rz=0){
  if(![w,h,d].every(n=>n>0))throw Error('Nonpositive dimensions');
  const q=new T.Quaternion().setFromEuler(new T.Euler(rx,ry,rz));
  pieces.push({shape,mat,translation:[x/1000,y/1000,z/1000],scale:[w/1000,h/1000,d/1000],rotation:q.toArray()});
}
const box=(...args)=>part(cube,...args);
const oval=(m,x,y,z,w,h,d,...r)=>part(m==='light'?ball(Math.max(w,h,d)):sphere,m,x,y,z,w,h,d,...r);
const disc=(m,x,y,z,w,h,d=w,...r)=>part(cylinder(Math.max(w,d)),m,x,y,z,w,h,d,...r);
function rod(m,start,end,diameter){
  const a=new T.Vector3(...start), b=new T.Vector3(...end), delta=b.clone().sub(a);
  const q=new T.Quaternion().setFromUnitVectors(new T.Vector3(0,1,0),delta.clone().normalize());
  part(cylinder(diameter),m,...a.lerp(b,.5).toArray(),diameter,delta.length(),diameter);
  pieces.at(-1).rotation=q.toArray();
}
// Soft upholstery with flat centres, rounded edges and shared corner normals. steps: how many pieces round an edge
// from a face to the middle of the edge. One is enough for a seat cushion. A pouf is all cushion and needs more.
function pad(m,x,y,z,w,h,d,rx=0,ry=0,rz=0,steps=1){
  const across=2*steps+1, g=new T.BoxGeometry(w,h,d,across,across,across), r=Math.min(w,h,d)*.3;
  const {position:p,normal:n}=g.attributes, half=[w/2,h/2,d/2];
  for(let i=0;i<p.count;i++){
    const v=new T.Vector3().fromBufferAttribute(p,i);
    // Along each side the corners lie on a grid: its middle piece is the flat centre, the others turn the edge.
    const at=half.map((s,k)=>Math.round((v.getComponent(k)/s+1)/2*across));
    const side=at.map(j=>j>steps?1:-1), turn=at.map(j=>j>steps?j-steps-1:steps-j);
    const core=half.map((s,k)=>side[k]*(s-r));
    const normal=new T.Vector3(...turn.map((j,k)=>j===0?0:side[k]*(j===steps?1:Math.tan(Math.PI/4*j/steps)))).normalize();
    n.setXYZ(i,...normal.toArray());
    p.setXYZ(i,...core.map((c,k)=>c+r*normal.getComponent(k)));
  }
  part(g,m,x,y,z,1,1,1,rx,ry,rz);
}
function lathe(m,x,y,z,profile,segments=20){
  // Radii and elevations trace the outer skin upwards and the inner skin back down.
  const points=profile.map(([r,h])=>new T.Vector2(r,h));
  part(new T.LatheGeometry(points,segments),m,x,y,z,1,1,1);
}
function ring(m,x,y,z,r,t,vertical=false){
  part(new T.TorusGeometry(r,t,6,24),m,x,y,z,1,1,1,vertical?0:Math.PI/2);
}
function legs(w,d,h,i,mat='wood',s=42){
  for(const a of signs)for(const b of signs){
    const x=a*(w/2-s),z=b*(d/2-s),spread=i===1||i===3?35:0;
    if(i===0||i===4)box(mat,x,h/2,z,s,h,s);
    else rod(mat,[x+a*spread,0,z+b*spread],[x,h,z],s);
  }
}
function supports(w,d,h,i){
  switch(i){
    case 0: legs(w,d,h,i);break;
    case 1: disc('wood',0,h/2,0,d*.32,h);disc('metal',0,16,0,d*.74,32);break;
    case 2: for(const a of signs)box('wood',a*w*.32,h/2,0,60,h,d*.84);break;
    case 3: for(const a of signs)for(const b of signs)rod('metal',[-a*w*.35,0,b*d*.35],[a*w*.35,h,b*d*.35],45);break;
    case 4: for(const a of signs)disc('wood',a*w*.255,h/2,0,Math.min(d*.56,w*.28),h);break;
  }
}
function bars(x,y,z,w,h,n,mat='wood',s=22){
  for(let j=0;j<n;j++)box(mat,x+w*((j+.5)/n-.5),y,z,s,h,s);
}

// Reuse primitive accessors and mesh instances inside each binary glTF.
function glb(){
  const data=[], views=[], accessors=[], meshes=[], materials=[], shapes=new Map(), mats=new Map();
  let length=0;
  function store(attr,position=false){
    const bytes=Buffer.from(attr.array.buffer,attr.array.byteOffset,attr.array.byteLength);
    const info={buffer:0,byteOffset:length,byteLength:bytes.length};
    const a={bufferView:views.length,componentType:attr.itemSize===1?5123:5126,count:attr.count,type:attr.itemSize===1?'SCALAR':'VEC3'};
    if(position){
      const bounds=new T.Box3().setFromBufferAttribute(attr);
      a.min=bounds.min.toArray();a.max=bounds.max.toArray();
    }
    const padding=(4-bytes.length%4)%4;
    views.push(info);data.push(bytes,Buffer.alloc(padding));length+=bytes.length+padding;
    return accessors.push(a)-1;
  }
  const nodes=pieces.map(({shape,mat,...node})=>{
    if(!mats.has(mat)){
      const color=new T.Color('#'+palette[mat]).toArray();
      mats.set(mat,materials.length);
      materials.push({doubleSided:mat==='leaf'||mat==='tip',name:mat==='wood'?'palette oak':mat==='cloth'?'palette fabric':mat,
        pbrMetallicRoughness:{baseColorFactor:[...color,1],roughnessFactor:{metal:.38,china:.12,amber:.18}[mat]??.74,metallicFactor:mat==='metal' ? .55 : 0}});
    }
    if(!shapes.has(shape))shapes.set(shape,{attributes:{POSITION:store(shape.attributes.position,true),NORMAL:store(shape.attributes.normal)},indices:store(shape.index)});
    const geo=shapes.get(shape),material=mats.get(mat);
    let mesh=meshes.findIndex(v=>v.primitives[0].indices===geo.indices&&v.primitives[0].material===material);
    if(mesh<0)mesh=meshes.push({primitives:[{...geo,material}]})-1;
    return {...node,mesh};
  });
  const doc={asset:{version:'2.0',generator:'DraftTour Originals'},scene:0,scenes:[{nodes:nodes.map((_,i)=>i)}],
    nodes,meshes,materials,accessors,bufferViews:views,buffers:[{byteLength:length}]};
  const text=Buffer.from(JSON.stringify(doc)),json=Buffer.concat([text,Buffer.alloc((4-text.length%4)%4,32)]);
  const ints=(...values)=>{const b=Buffer.alloc(values.length*4);values.forEach((v,i)=>b.writeUInt32LE(v,i*4));return b;};
  return Buffer.concat([ints(0x46546c67,2,28+json.length+length,json.length,0x4e4f534a),json,ints(length,0x004e4942),...data]);
}
// Every kind is drawn once in each of the eight styles. i chooses the design and u the size. The first five go up in
// both together. The last three take one of the five designs in a size between theirs. grow is for a kind whose designs
// have one size each, such as a chandelier: the whole piece is made a little smaller or larger instead.
const others=[[[3,.5],[0,2.5],[2,3.5]],[[1,.5],[4,2.5],[0,3.5]]];
let family=0;
function series(group,name,type,draw,{grow,...flags}={}){
  const offset=family%8,rest=others[family++%2];
  for(let k=0;k<8;k++){
    const [i,u]=k<5?[k,k]:rest[k-5];
    const [line,style,wood,cloth,accent,metal]=styles[group==='Outdoor'?[0,1,3,7,2,4,5,6][k]:(offset+k)%8];
    const key=line.toLowerCase()+'_'+name.replaceAll(' ','_');
    if(catalog[key])throw Error('Duplicate '+key);
    pieces=[];
    palette={wood,cloth,accent,metal,stone:'d7c7b0',ceramic:'f4f0e7',dark:'302926',gold:'bd9355',light:'ffe3a6',
      leaf:'387451',tip:'86a357',clay:'b56747',water:'82baba',chrome:'b6c1c2',china:'f6f5f1',amber:'5a3216',paper:'f4f1ea'};
    draw(i,u);
    if(grow&&k>4)for(const p of pieces)for(const f of ['translation','scale'])p[f]=p[f].map(v=>v*[.9,1.12,1.06][k-5]);
    // A lamp that stands gives its light from under its bulb: lampAt is that height above its foot, in mm.
    const bulbs=pieces.filter(p=>p.mat==='light').map(p=>(p.translation[1]-p.scale[1]/2)*1000);
    const lamp=flags.lampWatts&&!flags.hangs?{lampAt:Math.round(Math.min(...bulbs))}:{};
    catalog[key]={type,group,...(name==='sectional'?{long:i%2?'right':'left'}:{}),style,source:'originals.cjs',by:'DraftTour',...flags,...lamp};
    fs.writeFileSync(target(key+'.glb'),glb());
  }
}

function sofa(i,u,n,chaise=false){
  const unit=570+u*28,w=n*unit+220,low=110+i*10;
  legs(w-80,780,low,i,'metal',50);
  pad('cloth',0,low+85,0,w,170,850);
  for(const a of signs)pad('cloth',a*(w/2-60),435,0,120,360+i*26,850);
  for(let j=0;j<n;j++){
    const x=(j-(n-1)/2)*unit,extension=chaise&&j===(i%2?n-1:0)?560+i*50:0;
    if(extension){
      pad('cloth',x,low+85,425+extension/2,unit,170,extension);
      for(const a of signs)box('metal',x+a*(unit/2-55),low/2,extension+360,45,low,45);
    }
    pad('cloth',x,low+245,75+extension/2,unit-6,155,700+extension);
    pad('cloth',x,low+425,-322,unit-4,510+i*20,200,-.11);
    if(i===1||i===4||j===0)pad('accent',x-unit*.14,low+475,-86,290,295,115,-.22,0,.16);
  }
}
series('Seating','loveseat','sofa',(i,u)=>sofa(i,u,2));
series('Seating','sectional','sofa',(i,u)=>sofa(i,u,3,true));
series('Seating','lounge chair','chair',(i,u)=>{
  const w=645+30*u;
  legs(w,680,310,i);
  pad('cloth',0,365,0,w,124,690);
  pad('accent',0,625,-290,w-20,545,132,-.18);
  for(const a of signs){
    const x=a*(w/2-20);
    box('wood',x,563,0,55,40,650);
    if(i%2)bars(x,448,240,30,210,1,'wood',38);
    else box('wood',x,423,0,36,250,530);
  }
});
series('Seating','window bench','bench',(i,u)=>{
  const w=1050+175*u;
  supports(w,440,365,i);
  box('wood',0,385,0,w,40,440);
  pad('cloth',0,448,0,w-35,90,420);
});
series('Seating','pouf','box',(i,u)=>{
  const d=465+52*u,h=315+u*28;
  disc('metal',0,35,0,d*.82,70);
  if(i%2)pad('accent',0,70+h/2,0,d,h,d,0,0,0,3);
  else lathe('accent',0,70,0,[[0,0],[d*.43,0],[d*.5,42],[d*.5,h-42],[d*.43,h],[0,h]]);
  if(i%2===0)ring('cloth',0,h+27,0,d*.5,6);
});

function table(i,w,d,h){
  supports(w,d,h-40,i);
  if(i===1||i===4)disc('stone',0,h-20,0,w,40,d);
  else pad('wood',0,h-20,0,w,40,d);
}
series('Tables','dining table','coffee_table',(i,u)=>table(i,1350+u*195,820+u*35,755));
series('Tables','bistro table','coffee_table',(i,u)=>table(i,650+u*70,650+u*70,730));
function chair(i,u,high){
  // The seat of a counter stool is 650 above the floor, for a counter of 900 to 940. 750 would be for a bar.
  const w=440+u*14,h=high?648:452;
  legs(w,450,h-65,i,'wood',36);
  pad('cloth',0,h-33,0,w,70,455);
  const back=high?200+i*22:370+i*22;
  for(const a of signs){
    box('wood',a*(w/2-28),h+back/2-40,-199,34,back+80,34);
    if(high)box('metal',0,h-460,a*185,w-64,24,25);
  }
  if(i===1||i===3)pad('accent',0,h+back*.65,-182,w,back*.72,65);
  else{
    bars(0,h+back/2,-199,w-85,back,4+i);
    box('wood',0,h+back,-199,w,48,42);
  }
}
series('Seating','dining chair','chair',(i,u)=>chair(i,u,false));
series('Seating','counter stool','chair',(i,u)=>chair(i,u,true));

function bed(i,w,posts){
  const d=2050,h=810+i*85;
  legs(w,d,145,i,'wood',65);
  box('wood',0,230,0,w+70,170,d);
  pad('ceramic',0,425,0,w,220,d);
  pad('cloth',0,536,246,w+28,104,d-455);
  pad('accent',0,595,662,w+48,52,405);
  const n=w>1200?2:1;
  for(let j=0;j<n;j++)pad('ceramic',(j-(n-1)/2)*w/n,594,-722,w/n-95,155,405,.11);
  if(i%2)pad('cloth',0,h/2,-d/2-48,w+90,h,130);
  else{
    bars(0,h/2,-d/2-35,w,h,10+i*2,'wood',48);
    box('wood',0,h-38,-d/2-35,w,76,62);
  }
  if(posts){
    for(const a of signs){
      for(const b of signs)box('wood',a*(w/2+30),1100,b*1010,55,2200,55);
      box('wood',a*(w/2+30),2175,0,55,50,2050);
      box('wood',0,2175,a*1010,w+60,50,55);
      for(let k=0;k<4;k++)disc('cloth',a*(w/2+10),1140,-940+k*70,86,2020);
    }
  }
}
series('Bedroom','single bed','bed',(i,u)=>bed(i,850+50*u,false));
series('Bedroom','platform bed','bed',(i,u)=>bed(i,1400+125*u,false));
series('Bedroom','canopy bed','bed',(i,u)=>bed(i,1500+100*u,true));

function casework(i,w,d,h,cols,rows,mode){
  const lift=70+i*23,t=22,cw=(w-t)/cols,ch=(h-lift-t)/rows;
  legs(w,d,lift,i,'metal',38);
  box('wood',0,(h+lift)/2,-d/2+6,w,h-lift,12);
  for(let c=0;c<=cols;c++)box('wood',-w/2+t/2+c*cw,(h+lift)/2,0,t,h-lift,d);
  for(let c=0;c<cols;c++){
    const x=(c-(cols-1)/2)*cw;
    for(let r=0;r<=rows;r++){
      const y=lift+t/2+ch*r;
      box('wood',x,y,0,cw-t,t,d);
      if(r===rows||mode==='open'||(mode==='mixed'&&r>0&&(r+c+i)%3))continue;
      box(i%2?'cloth':'wood',x,y+ch/2,d/2-10,cw-t-5,ch-t-5,20);
      if(mode==='tall')box('metal',x+cw*.34,y+ch/2,d/2+12,14,315,24);
      else box('metal',x,y+ch*.72,d/2+12,Math.min(cw*.38,170),14,24);
    }
  }
}
series('Bedroom','nightstand','cabinet',(i,u)=>casework(i,425+u*37,395,560+u*23,1,1+i%3,i===3?'mixed':'closed'));
series('Storage','wardrobe','cupboard',(i,u)=>casework(i,940+u*280,610,2020+u*56,2+Math.floor(u/2),1,'tall'));
series('Storage','library shelves','cupboard',(i,u)=>casework(i,800+u*175,330,1510+u*160,2+i%2,4+i%3,'open'));
series('Storage','sideboard','cabinet',(i,u)=>casework(i,1250+200*u,450,760+30*u,3+i%3,2,'mixed'));
series('Storage','drawer chest','cabinet',(i,u)=>casework(i,700+u*130,510,860+u*112,1+i%2,3+Math.round(u),'closed'));

series('Office','writing desk','coffee_table',(i,u)=>{
  const w=1150+u*165;
  if(i===1){
    legs(w,650,710,i);
    pad('wood',0,730,0,w,40,650);
    box('wood',0,655,40,w-210,110,520);
    for(const a of signs){
      box('cloth',a*270,655,307,524,94,20);
      box('metal',a*270,667,327,125,16,22);
    }
  }else{
    table(i,w,650,750);
    const rail=i===4?w*.6:w; // an oval top is narrower at its back
    box('wood',0,853,-242,rail,205,22);
    box('wood',0,958,-178,rail,24,148);
  }
});
series('Office','task chair','chair',(i,u)=>{
  for(let k=0;k<5;k++){
    const a=k*tau/5,x=300*sin(a),z=300*cos(a);
    rod('metal',[0,120,0],[x,60,z],41);
    oval('dark',x,38,z,76,76,76);
  }
  disc('chrome',0,255,0,66,350);
  pad('cloth',0,458,0,535,105,510);
  pad('accent',0,735+u*21,-230,480,515+u*52,100,-.12);
  if(i%2===0)for(const a of signs){
    box('metal',a*251,561,0,26,240,45);
    pad('dark',a*251,686,0,62,39,290);
  }
  if(i>2)pad('cloth',0,1040+u*49,-251,300,141,100);
});
series('Office','file pedestal','cabinet',(i,u)=>casework(i,410+u*27,545,580+u*25,1,2+i,'closed'));

series('Kitchen','serving island','cabinet',(i,u)=>{
  const w=1300+u*220;
  casework(i,w,780,880,3+i%2,2+i%2,'closed');
  box('stone',0,907,0,w+94,54,875);
});
series('Kitchen','pantry','cupboard',(i,u)=>casework(i,690+u*115,520,1900+u*92,2,4+i%3,'mixed'));
series('Kitchen','tea trolley','cabinet',(i,u)=>{
  const w=560+u*65,h=720+u*38;
  for(const a of signs)for(const b of signs){
    const x=a*(w/2-20),z=b*184;
    oval('dark',x,37,z,60,74,74);
    box('metal',x,h/2+35,z,26,h-50,26);
  }
  const n=i%2+3;
  for(let j=0;j<n;j++){
    const y=110+(h-110)*j/(n-1);
    box('wood',0,y,0,w,23,410);
    box('metal',0,y+38,-194,w,55,15);
  }
});

function bowl(x,y,z,d,h,m='ceramic'){
  lathe(m,x,y,z,[[0,0],[d*.31,0],[d*.45,h*.45],[d*.5,h],[d*.45,h],[d*.39,h*.5],[d*.27,h*.18],[0,h*.18]]);
}
// Bathrooms. China is glazed, so its curves have to be true: every profile here turns in small steps.
function basin(x,y,z,d,h){
  const r=d/2,skin=[[0,0],[r*.5,0],[r*.57,h*.05],[r*.75,h*.25],[r*.91,h*.55],[r*.985,h*.85],[r,h*.97],[r-3,h],[r-8,h],[r-12,h*.96],[r*.97-12,h*.8],[r*.87-12,h*.5],[r*.68-12,h*.27],[r*.42-10,h*.17],[r*.2,h*.15],[0,h*.15]];
  lathe('china',x,y,z,skin,32);
  disc('chrome',x,y+h*.15+2,z,44,5);
}
function pipe(m,points,d){
  part(new T.TubeGeometry(new T.CatmullRomCurve3(points.map(p=>new T.Vector3(...p))),12,d/2,8),m,0,0,0,1,1,1);
}
function tap(x,y,z,h,far=145){
  disc('metal',x,y+4,z,52,8);
  disc('metal',x,y+h/2,z,34,h);
  disc('metal',x,y+h+9,z,36,14);
  box('metal',x,y+h+22,z+24,14,8,76,-.12);
  pipe('metal',[[x,y+h*.76,z],[x,y+h*.85,z+far*.35],[x,y+h*.85,z+far*.75],[x,y+h*.7,z+far]],21);
}
function bottle(x,y,z){
  lathe('amber',x,y,z,[[0,0],[27,0],[30,4],[30,108],[26,118],[13,124],[13,132],[0,132]],24);
  disc('paper',x,y+58,z,61,54);
  disc('dark',x,y+143,z,20,22);
  box('dark',x+12,y+162,z,46,8,12);
}
// A towel over a rung: down to the front it lies on the ladder, which leans back by lean, and behind it hangs free.
function drape(m,x,y,z,w,front,back,lean){
  const t=11,r=22,path=[];
  for(let k=0;k<=8;k++)path.push([-front*(1-k/8),1,front*(1-k/8)*lean]);
  for(let k=1;k<8;k++)path.push([r*sin(Math.PI*k/8),cos(Math.PI*k/8),0]);
  for(let k=0;k<=6;k++)path.push([-back*k/6,-1,0]);
  const across=10,P=[],I=[],row=2*path.length;
  for(let a=0;a<=across;a++){
    const u=a/across-.5;
    for(const out of [t,0])for(const [h,side,shift] of path){
      const fold=5*sin(a*2.1)*Math.min(1,Math.max(0,-h)/200);
      P.push(x+u*w,y+h+(h>0?out*h/r:0),z+shift+side*(r+out)+fold);
    }
  }
  const quad=(a,b,c,d)=>I.push(a,b,c,a,c,d),n=path.length;
  for(let a=0;a<across;a++)for(let k=0;k<n-1;k++){
    const p=a*row+k,q=p+row;
    quad(p,q,q+1,p+1);quad(p+n,p+n+1,q+n+1,q+n);
  }
  for(const k of [0,n-1])for(let a=0;a<across;a++){const p=a*row+k,q=p+row;k?quad(p,q,q+n,p+n):quad(p,p+n,q+n,q);}
  for(const a of [0,across])for(let k=0;k<n-1;k++){const p=a*row+k;a?quad(p,p+n,p+n+1,p+1):quad(p,p+1,p+n+1,p+n);}
  const g=new T.BufferGeometry();
  g.setAttribute('position',new T.Float32BufferAttribute(P,3));g.setIndex(I);g.computeVertexNormals();
  part(g,m,0,0,0,1,1,1);
}
series('Bathroom','wash stand','basin',(i,u)=>{
  const w=760+205*u;
  casework(i,w,520,690,2+i%2,2,'closed');
  pad('stone',0,707,0,w+40,34,565);
  for(const x of u>2?[-w/4,w/4]:[0]){
    basin(x,724,48,411,136);
    tap(x,724,-207,235);
  }
  bottle(u>2?0:-w/2+75,724,-150);
});
series('Bathroom','soaking tub','box',(i,u)=>{
  const w=1510+92*u,h=540+24*u,deep=.73+u*.04;
  const skin=[[0,0],[.31,0],[.335,6],[.35,20],[.385,h*.18],[.425,h*.42],[.46,h*.7],[.485,h*.9],[.496,h-26],[.5,h-13],[.497,h-4],[.49,h],[.476,h],[.468,h-4],[.462,h-14],[.45,h*.86],[.43,h*.66],[.4,h*.42],[.37,h*.27],[.33,118],[.28,100],[.2,93],[0,90]];
  lathe('china',0,0,0,skin,48);
  pieces.at(-1).scale=[w/1000,.001,deep];
  disc('chrome',w*.24,94,0,62,7);
  disc('chrome',w*.437,h*.75,0,58,7,58,0,0,Math.PI/2-.16);
  // the tap stands on the floor behind the tub, with a hand shower beside its spout
  const z=-(w*deep/2+70),top=h+185;
  disc('metal',0,6,z,110,12);
  disc('metal',0,top/2,z,34,top);
  pipe('metal',[[0,top-14,z],[0,top+8,z+60],[0,top+4,z+150],[0,top-40,z+205]],27);
  box('metal',0,top-120,z,190,30,30);
  for(const a of signs)disc('metal',a*95,top-120,z,40,34,40,0,0,Math.PI/2);
  rod('metal',[62,top-96,z+22],[62,top+118,z+22],22);
  pipe('metal',[[62,top-96,z+22],[80,top-260,z+30],[52,top-330,z+34],[20,top-230,z+26],[12,top-130,z+16]],9);
});
series('Bathroom','towel ladder','box',(i,u)=>{
  const w=420+40*u,h=1300+u*140,n=4+i;
  for(const a of signs)rod('wood',[a*w/2,0,110],[a*w/2,h,-110],38);
  const at=j=>[h*j/(n+1),110-220*j/(n+1)];
  for(let j=1;j<=n;j++){
    const [y,z]=at(j);
    rod('wood',[-w/2,y,z],[w/2,y,z],26);
  }
  const hang=(m,j,wide,long,x=0)=>{const [y,z]=at(j);drape(m,x,y,z,wide,Math.min(long,y-60),Math.min(long*.7,y-90),220/h);};
  const long=470+u*24,low=n-Math.ceil((long+40)/(h/(n+1)));   // the small one hangs below the end of the large one
  hang('cloth',n,w*.74,long);
  if(low>1)hang('accent',low,w*.5,300,-w*.1);
});

series('Outdoor','sun lounger','bench',(i,u)=>{
  const w=700+34*u,t=.29+i*.13;
  legs(w,1860,220,i,'wood',52);
  box('wood',0,248,0,w,56,1940);
  for(let j=0;j<10;j++)box('wood',0,291,910-j*114,w-32,29,98);
  pad('cloth',0,350,400,w-65,96,1100);
  pad('cloth',0,350+390*sin(t),-150-390*cos(t),w-65,96,780,t);
  pad('accent',0,350+610*sin(t)+80*cos(t),-150-610*cos(t)+80*sin(t),w*.68,110,220,t);
});
series('Outdoor','pool daybed','sofa',(i,u)=>{
  const w=1800+u*130,d=1100+u*85;
  legs(w,d,198,i,'wood',72);
  box('wood',0,224,0,w,70,d);
  pad('cloth',0,350,0,w-80,182,d-64);
  for(const a of signs){
    box('wood',a*(w/2-25),425,0,50,356,d);
    rod('accent',[a*(w/2-148),532,-d/2+150],[a*(w/2-148),532,d/2-65],180);
  }
  for(let j=0;j<11+i;j++)box('wood',(j/(10+i)-.5)*(w-180),500,-d/2,62,530,45);
  box('wood',0,765,-d/2,w,52,60);
  for(let j=0;j<2+i%2;j++){
    const span=(w-410)/(2+i%2);
    pad(j%2?'accent':'cloth',(j-(1+i%2)/2)*span,633,148-d/2,span-10,405,192,-.18);
  }
});
series('Outdoor','pool cabana','box',(i,u)=>{
  const w=2150+u*175,h=2210+65*u;
  for(const a of signs){
    for(const b of signs)box('wood',a*(w/2-60),h/2,b*1080,114,h,114);
    box('wood',0,h-60,a*1080,w,120,115);
    for(let j=0;j<5+i;j++)disc('cloth',a*(w/2-55),h/2,-922+j*70,100,h-180,86);
  }
  for(let k=0;k<15+i;k++)box('wood',w*(k/(14+i)-.5),h+32,0,68,64,2430);
  box('wood',0,156,0,w-262,312,2010);
  pad('cloth',0,395,0,w-290,180,2000);
  for(const a of signs)pad('accent',a*w*.21,565,-680,w*.37,176,440,.18);
});
series('Outdoor','garden shower','box',(i,u)=>{
  const w=860+62*u;
  for(let k=0;k<10;k++)box('wood',w*(k/10-.45),35,0,w/10-8,70,900);
  bars(0,1100,-382,w,2200,9+i,'wood',54);
  for(const y of [240,1850])box('wood',0,y,-420,w,52,46);
  disc('metal',0,1160,-312,35,2200);
  box('metal',0,2250,-90,39,32,470);
  disc('metal',0,2216,120,200+u*26,42);
  disc('chrome',0,1040,-278,82,64,82,Math.PI/2);
});
series('Outdoor','terrace parasol','box',(i,u)=>{
  const d=1920+240*u,n=8+2*i;
  disc('stone',0,68,0,540,136);
  disc('wood',0,1250,0,54,2500);
  lathe('cloth',0,0,0,[[0,2400],[d*.5,1980],[d*.5,2010],[d*.24,2330],[32,2460],[0,2460]],n);
  for(let j=0;j<n;j++)rod('wood',[0,1650,0],[sin(tau*j/n)*d*.42,2060,cos(tau*j/n)*d*.42],18);
});

function shade(i,y,d,x=0,z=0){
  const h=d*(.44+i*.06);
  lathe('cloth',x,y,z,[[d*.48,0],[d*.5,0],[d*(.26+i*.04),h],[d*(.26+i*.04)-7,h],[d*.48,0]],16+4*i);
  ring('gold',x,y,z,d*.49,7);
  oval('light',x,y+h*.35,z,d*.36,d*.43,d*.36);
}
series('Lighting','floor lamp','box',(i,u)=>{
  disc('metal',0,20,0,350,40);
  const h=1190+u*85;
  if(i%2)for(let j=0;j<3;j++)rod('wood',[sin(j*tau/3)*290,0,cos(j*tau/3)*290],[0,h,0],38);
  else disc('metal',0,h/2,0,31,h);
  shade(i,h-55,445+u*42);
},{lampWatts:18});
series('Lighting','table lamp','decor',(i,u)=>{
  const h=220+u*52;
  lathe('accent',0,0,0,[[0,0],[76,0],[122,h*.36],[44,h*.76],[35,h],[0,h]]);
  shade(i,h,295+u*27);
},{rests:true,lampWatts:9});
series('Lighting','woven pendant','decor',(i,u)=>{
  const d=340+66*u,h=650+80*u;
  disc('metal',0,h/2,0,9,h);
  disc('gold',0,h-20,0,115,40);
  shade(i,0,d);
  for(let j=0;j<24;j++){
    const a=tau*j/24,b=d*(.27+i*.04);
    rod('wood',[sin(a)*d*.5,0,cos(a)*d*.5],[sin(a)*b,d*(.44+i*.06),cos(a)*b],9);
  }
},{hangs:'ceiling',lampWatts:20});

function planter(i,d,h){
  lathe(i%2?'stone':'clay',0,0,0,[[0,0],[d*.34,0],[d*.49,h-30],[d*.5,h],[d*.42,h],[d*.41,h-42],[0,h-42]]);
  disc('dark',0,h-31,0,d*.84,20);
}
series('Plants','potted palm','plant',(i,u)=>{
  const h=915+u*180;
  planter(i,420,375);
  rod('wood',[0,330,0],[0,h,0],63);
  // Folded leaflets along arching ribs. Each frond starts at the crown,
  // with younger, more upright leaves in the centre.
  for(let j=0;j<10+i;j++){
    const a=j*2.4,reach=635-31*(j%5)**1.45,lift=510+53*(j%5);
    const point=(t,x=0,drop=0)=>[x,lift*t-470*t*t+90*(j%5)*t-drop,reach*t];
    const vertices=[],indices=[];
    function strip(left,right){
      const n=vertices.length/3;
      vertices.push(...left,...right);
      indices.push(n-2,n-1,n,n,n-1,n+1);
    }
    vertices.push(...point(0,-6),...point(0,6));
    for(let k=1;k<=10;k++)strip(point(k/10,-5),point(k/10,5));
    for(const side of signs)for(let k=1;k<=9;k++){
      const t=k/11,w=side*100*sin(Math.PI*t)**.65;
      vertices.push(...point(t),...point(t+.082));
      strip(point(t+.045,w*.65,16),point(t+.116,w*.68,13));
      strip(point(t+.17,w,69),point(t+.18,w,68));
    }
    const frond=new T.BufferGeometry();
    frond.setAttribute('position',new T.Float32BufferAttribute(vertices,3));
    frond.setIndex(indices);frond.computeVertexNormals();
    part(frond,j%3?'leaf':'tip',0,h,0,1,1,1,0,a);
  }
});
series('Plants','cactus','plant',(i,u)=>{
  planter(i,300,266);
  oval('leaf',0,515+u*32,0,135,580+u*64,145);
  for(const a of signs){
    const y=390+u*34+(a+1)*55;
    rod('leaf',[0,y,0],[a*165,y+42,0],70);
    oval('tip',a*152,y+130,0,90,264,98);
    if(i%2)oval('accent',a*152,y+263,0,80,55,80);
  }
});
series('Plants','herb pot','plant',i=>{
  planter(i,162+i*15,144);
  for(let j=0;j<8+i*2;j++){
    const a=j*2.4,r=43+j*3;
    oval(j%2?'leaf':'tip',sin(a)*r,196+j%3*28,cos(a)*r,64,197,38);
    pieces.at(-1).rotation=new T.Quaternion().setFromEuler(new T.Euler(.54+j%3*.22,a,0,'YXZ')).toArray();
  }
},{rests:true,grow:true});

series('Decor','stoneware vase','decor',(i,u)=>{
  const h=265+u*68,r=88+u*7;
  lathe('accent',0,0,0,[[0,0],[r*.58,0],[r,h*(.25+i*.1)],[r*.72,h*.72],[r*.31,h*.81],[r*.38,h],[r*.28,h],[r*.22,h*.81],[r*.58,h*.68],[0,20]]);
  ring('gold',0,h-6,0,r*.37,4);
},{rests:true});
series('Decor','fruit bowl','decor',(i,u)=>{
  const n=4+Math.round(u);
  bowl(0,0,0,285+u*33,96+u*10,'wood');
  for(let j=0;j<n;j++){
    const a=j*tau/(n),r=61+11*u;
    oval(j%2?'clay':'gold',r*cos(a),89+u*9,r*sin(a),71,77,71);
  }
  oval('tip',0,117+u*9,0,111,105,110);
},{rests:true});
series('Decor','halo sculpture','decor',(i,u)=>{
  box('stone',0,29,0,270+u*33,58,130);
  for(let j=0;j<=i+1;j++)ring(j%2?'metal':'gold',0,181+u*22,0,125+u*22-j*19,8,true);
  disc('metal',0,114,0,16,144);
},{rests:true});
series('Decor','wall relief','decor',(i,u)=>{
  const w=635+u*88,h=770+u*62;
  box('wood',0,h/2,0,w,h,32);
  box('cloth',0,h/2,20,w-52,h-52,12);
  disc('clay',-w*.13,h*.65,34,w*.39,14,w*.39,Math.PI/2);
  for(let j=0;j<4+i;j++)box(j%2?'accent':'gold',w*(j/(3+i)-.5)*.64,h*.34,48,28,h*.41,18,0,0,-.37);
},{hangs:1100});
// Backplates face -Z. Mounting heights measure to the lowest point of the
// mesh, so the light source stays below the shade even when resized.
function backplate(w,h){
  pad('metal',0,h/2,12,w,h,24);
}
function globe(x,y,z,d){
  oval('light',x,y,z,d,d,d);
}
series('Lighting','wall sconce','decor',i=>{
  if(i===0){ // Eclipse, with the lamp floating in front of a brass disc
    disc('gold',0,140,12,280,24,280,Math.PI/2);
    rod('metal',[0,140,20],[0,140,110],32);
    globe(0,140,115,174);
  }else if(i===1){ // Turned timber arm and linen cone
    backplate(84,260);
    box('wood',0,65,118,34,30,212);
    disc('gold',0,100,200,42,60);
    lathe('cloth',0,120,200,[[132,0],[138,0],[76,178],[70,178],[132,0]]);
    globe(0,150,200,94);
  }else if(i===2){ // Fluted vertical lantern
    backplate(92,320);
    disc('light',0,160,81,116,284);
    for(const y of [17,303])disc('wood',0,y,81,140,34);
    for(let j=0;j<12;j++)disc('wood',65*sin(j*tau/12),160,81+65*cos(j*tau/12),7,266);
  }else if(i===3){ // Offset pair
    backplate(78,356);
    for(const s of signs){
      rod('metal',[0,178,15],[s*84,178+s*87,90],18);
      globe(s*84,178+s*87,90,145);
    }
  }else{
    backplate(60,445);
    box('gold',0,222,46,38,409,48);
    pad('light',0,222,73,32,392,22);
  }
},{hangs:1450,lampWatts:14,grow:true});

series('Lighting','vanity light','decor',i=>{
  const w=[480,620,780,920,1080][i];
  if(i===1||i===3){
    backplate(w,78);
    if(i===1){
      pad('light',0,39,46,w-28,46,55);
      for(const s of signs)box('wood',s*(w/2-12),39,44,24,65,58);
    }else{
      for(const y of [18,60])rod('light',[-w/2,y,50],[w/2,y,50],25);
      for(const x of [-400,0,400])box('gold',x,39,35,14,75,42);
    }
  }else{
    const n=3+i/2;
    backplate(w,75);
    for(let j=0;j<n;j++){
      const x=(j/(n-1)-.5)*(w-145);
      rod('gold',[x,38,18],[x,38,104],34);
      if(i===4){
        disc('metal',x,67,96,104,78);
        disc('light',x,16,96,92,32);
      }else globe(x,38,102,108+i*10);
    }
  }
},{hangs:1950,lampWatts:22,grow:true});

series('Lighting','flush ceiling light','decor',i=>{
  if(i===0){
    disc('wood',0,74,0,360,40);
    oval('light',0,53,0,318,106,318);
  }else if(i===1){
    for(let j=0;j<3;j++){
      const a=j*tau/3;
      disc('metal',130*cos(a),80,130*sin(a),206,80);
      disc('light',130*cos(a),28,130*sin(a),192,56);
    }
  }else if(i===2){
    pad('metal',0,45,0,442,54,442);
    pad('light',0,14,0,412,28,412);
  }else if(i===3){
    disc('metal',0,69,0,475,32);
    for(const r of [92,199])ring('light',0,38,0,r,22);
  }else{
    disc('wood',0,128,0,540,24);
    disc('light',0,63,0,462,115);
    for(let j=0;j<32;j++){
      const a=j*tau/32;
      box('wood',252*sin(a),61,252*cos(a),15,122,30,0,a);
    }
  }
},{hangs:'ceiling',lampWatts:32,grow:true});

series('Lighting','chandelier','decor',i=>{
  const top=660+i*55;
  disc('metal',0,top-15,0,156,30);
  if(i===0){ // Two floating halos
    for(const [r,y] of [[380,185],[225,25]]){
      ring('gold',0,y+21,0,r,18);
      ring('light',0,y,0,r,15);
      for(let j=0;j<3;j++){
        const a=j*tau/3;
        rod('metal',[r*cos(a),y+25,r*sin(a)],[60*cos(a),top-20,60*sin(a)],5);
      }
    }
  }else if(i===1){ // Staggered glass drops
    for(let j=0;j<7;j++){
      const a=j*tau/7,r=246,y=94+j*55;
      rod('gold',[r*sin(a),y,r*cos(a)],[58*sin(a),top-25,58*cos(a)],6);
      globe(r*sin(a),y,r*cos(a),184);
    }
  }else if(i===2){ // Linear island fixture
    box('metal',0,223,0,1340,38,44);
    for(const s of signs)rod('metal',[s*470,230,0],[s*60,top-24,0],10);
    for(let j=-2;j<=2;j++){
      disc('gold',j*285,177,0,34,82);
      lathe('metal',j*285,58,0,[[107,0],[114,0],[40,92],[0,92],[0,86],[36,86],[107,0]]);
      globe(j*285,69,0,125);
    }
  }else{
    const n=i===3?8:6,r=i===3?442:395;
    disc('metal',0,(top+194)/2,0,32,top-194);
    disc('gold',0,204,0,98,82);
    for(let j=0;j<n;j++){
      const a=j*tau/n,x=r*cos(a),z=r*sin(a),y=i===3?104+(j%2)*185:90;
      rod(i===3?'metal':'wood',[0,204,0],[x,y,z],i===3?19:32);
      if(i===3)globe(x,y,z,176);
      else{
        disc('gold',x,121,z,44,86);
        shade(0,155,210,x,z);
      }
    }
  }
},{hangs:'ceiling',lampWatts:44,grow:true});
series('Tables','coffee table','coffee_table',(i,u)=>{
  const w=900+u*95,d=520+u*30;
  table(i,w,d,390);
  if(i===0)box('wood',0,130,0,w-90,22,d-90); // a shelf between the legs
});
if(family!==46)throw Error('Unexpected number of families');
fs.writeFileSync(target('models.json'),'{\n'+Object.entries(catalog).map(([key,val])=>
  '  '+JSON.stringify(key)+': '+JSON.stringify(val).replaceAll('":','": ').replaceAll(',"',', "')).join(',\n')+'\n}\n');
