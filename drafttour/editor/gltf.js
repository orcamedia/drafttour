// Read local glTF 2 assets into the same portable primitives used by models.py.
// Never hand a model URI to fetch or to an image element.
function modelBase64(bytes){
  let s='';
  for(let i=0;i<bytes.length;i+=16384) s+=String.fromCharCode(...bytes.subarray(i,i+16384));
  return btoa(s);
}
function modelContainer(bytes){
  const json=b=>JSON.parse(new TextDecoder().decode(b));
  const v=new DataView(bytes.buffer,bytes.byteOffset,bytes.length);
  if(bytes.length<4||v.getUint32(0,true)!==0x46546c67) return [json(bytes)];
  if(bytes.length<20||v.getUint32(4,true)!==2||v.getUint32(8,true)!==bytes.length) throw Error('Invalid GLB 2 header.');
  let doc,bin;
  for(let i=12;i<bytes.length;){
    const length=v.getUint32(i,true),type=v.getUint32(i+4,true);
    i+=8;
    if(length%4||length>bytes.length-i) throw Error('Truncated GLB chunk.');
    const chunk=bytes.subarray(i,i+length);
    if(type===0x4e4f534a) doc=json(chunk);
    if(type===0x004e4942) bin=chunk;
    i+=length;
  }
  return [doc,bin];
}
async function readFurniture(files){
  try{return await readModel(files);}
  catch(e){
    if(e.name==='Error') throw e; // one of the messages below
    throw Error('This file is damaged or is not a complete glTF 2.0 model. Export it again.');
  }
}
async function readModel(files){
  const roots=files.filter(f=>/\.gl(?:b|tf)$/i.test(f.name));
  if(roots.length!==1) throw Error('Choose one GLB or glTF and its companion files together.');
  const limit=24*1024*1024;
  if(files.reduce((s,f)=>s+f.size,0)>limit) throw Error('Choose a smaller model (24 MB maximum).');
  const [g,bin]=modelContainer(new Uint8Array(await roots[0].arrayBuffer()));
  if(g?.asset?.version!=='2.0') throw Error('Expected a glTF 2.0 model.');
  const unsupported=(g.extensionsRequired||[]).filter(x=>!['KHR_mesh_quantization','KHR_materials_ior','KHR_materials_specular','KHR_materials_clearcoat','KHR_materials_sheen','KHR_materials_emissive_strength'].includes(x));
  if(unsupported.length) throw Error('Export without '+unsupported.join(', ')+'.');
  async function resource(uri){
    if(/^data:[^,]*;base64,/i.test(uri)) return Uint8Array.from(atob(uri.slice(uri.indexOf(',')+1)),c=>c.charCodeAt(0));
    const path=decodeURIComponent(uri);
    if(/[:\\]|^\/|(^|\/)\.\.(\/|$)/.test(path)) throw Error('Use local companion files only.');
    const matches=files.filter(f=>f!==roots[0]&&f.name===path.split('/').pop());
    if(matches.length!==1) throw Error('Select '+path+' alongside the model.');
    return new Uint8Array(await matches[0].arrayBuffer());
  }
  function check(ok){if(!ok) throw Error('Invalid model data. Export a static, uncompressed triangle mesh.');}
  const uint=n=>Number.isSafeInteger(n)&&n>=0, heavy='Reduce the model to 200,000 triangles or fewer.';
  const buffers=[];
  let total=0;
  for(const b of g.buffers||[]){
    check(uint(b.byteLength)&&(total+=b.byteLength)<=limit);
    const bytes=b.uri===undefined&&!buffers.length?bin:await resource(b.uri);
    check(bytes&&bytes.length>=b.byteLength);
    buffers.push(bytes.subarray(0,b.byteLength));
  }
  function view(i){
    const {buffer,byteOffset:start=0,byteLength:n}=g.bufferViews[i],b=buffers[buffer];
    check(uint(start)&&uint(n)&&start+n<=b.length);
    return b.subarray(start,start+n);
  }
  const T=THREE,parts=[],seen=new Set(),bounds=new T.Box3();
  let vertices=0,triangles=0;
  function attribute(i,type,count){
    const a=g.accessors[i],w={SCALAR:1,VEC2:2,VEC3:3}[type];
    check(a.type===type&&!a.sparse&&uint(a.count)&&a.count>0&&a.count<=600000&&(count===undefined||a.count===count));
    const [size,get,max]=({5120:[1,'getInt8',127],5121:[1,'getUint8',255],5122:[2,'getInt16',32767],
      5123:[2,'getUint16',65535],5125:[4,'getUint32',4294967295],5126:[4,'getFloat32']})[a.componentType]||[];
    const b=view(a.bufferView),step=g.bufferViews[a.bufferView].byteStride??w*size,off=a.byteOffset??0;
    check(size&&uint(step)&&step>=w*size&&uint(off)&&off+(a.count-1)*step+w*size<=b.length);
    if(w===1) check(!a.normalized&&[5121,5123,5125].includes(a.componentType));
    const v=new DataView(b.buffer,b.byteOffset,b.length),out=new (w===1?Uint32Array:Float32Array)(a.count*w);
    for(let j=0;j<a.count;j++) for(let k=0;k<w;k++){
      const x=v[get](off+j*step+k*size,true);
      out[j*w+k]=a.normalized?Math.max(-1,x/max):x;
    }
    check(out.every(Number.isFinite));
    return new T.BufferAttribute(out,w);
  }
  function walk(i,parent,depth){
    check(uint(i)&&depth<=60&&!seen.has(i)&&seen.size<10000);
    seen.add(i);
    const node=g.nodes[i],matrix=new T.Matrix4();
    check(node.skin===undefined);
    if(node.matrix) matrix.fromArray(node.matrix);
    else matrix.compose(new T.Vector3(...(node.translation||[0,0,0])),new T.Quaternion(...(node.rotation||[0,0,0,1])),new T.Vector3(...(node.scale||[1,1,1])));
    matrix.premultiply(parent);
    check(matrix.elements.every(Number.isFinite));
    for(const p of node.mesh===undefined?[]:g.meshes[node.mesh].primitives){
      if((p.mode??4)!==4) continue;
      check(parts.length<512&&!p.extensions?.KHR_draco_mesh_compression);
      if(triangles+g.accessors[p.indices??p.attributes.POSITION].count/3>200000) throw Error(heavy);
      const a=p.attributes,geo=new T.BufferGeometry(),pos=attribute(a.POSITION,'VEC3');
      check((vertices+=pos.count)<=600000);
      const idx=p.indices===undefined?Uint32Array.from({length:pos.count},(_,j)=>j):attribute(p.indices,'SCALAR').array;
      check(idx.length%3===0&&idx.every(j=>j<pos.count));
      if((triangles+=idx.length/3)>200000) throw Error(heavy);
      if(matrix.determinant()<0) for(let j=0;j<idx.length;j+=3) [idx[j],idx[j+2]]=[idx[j+2],idx[j]];
      geo.setIndex(new T.BufferAttribute(idx,1)).setAttribute('position',pos);
      if(a.NORMAL!==undefined) geo.setAttribute('normal',attribute(a.NORMAL,'VEC3',pos.count));
      if(a.TEXCOORD_0!==undefined) {
        const uv=attribute(a.TEXCOORD_0,'VEC2',pos.count);
        check(uv.array.every(v=>Math.abs(v)<=1e8)); // as models.py
        geo.setAttribute('uv',uv);
      }
      geo.applyMatrix4(matrix);
      if(!geo.attributes.normal) geo.computeVertexNormals();
      check(pos.array.every(Number.isFinite)&&geo.attributes.normal.array.every(Number.isFinite));
      bounds.union(new T.Box3().setFromBufferAttribute(pos));
      parts.push([geo,p.material===undefined?{}:g.materials[p.material]]);
    }
    for(const child of node.children||[]) walk(child,matrix,depth+1);
  }
  for(const i of g.scenes[g.scene??0].nodes) walk(i,new T.Matrix4(),0);
  if(!parts.length) throw Error('This model has no triangles to show.');
  const size=bounds.getSize(new T.Vector3()).toArray().map(v=>Math.round(v*10000)/10);
  if(!size.every(v=>v>=1&&v<=100000)) throw Error('Expected a 3D object between 1 mm and 100 m on every axis. Check the export units.');
  const centre=bounds.getCenter(new T.Vector3());
  function small({array,itemSize:w}){
    const lo=Array(w).fill(Infinity),hi=Array(w).fill(-Infinity);
    array.forEach((x,i)=>{lo[i%w]=Math.min(lo[i%w],x);hi[i%w]=Math.max(hi[i%w],x);});
    const k=hi.map((x,i)=>(x-lo[i])/65535||1);
    const data=Uint16Array.from(array,(x,i)=>Math.round((x-lo[i%w])/k[i%w]));
    return {lo,k,d:modelBase64(new Uint8Array(data.buffer))};
  }
  const pictures=new Map();
  let imageBytes=0;
  async function picture(index){
    const id=g.textures[index].source;
    if(!pictures.has(id)){
      const image=g.images[id],bytes=image.uri?await resource(image.uri):view(image.bufferView);
      const mime=bytes[0]===137?'png':bytes[0]===255?'jpeg':bytes[0]===82?'webp':null;
      if(!mime) throw Error('Use PNG, JPEG or WebP textures.');
      const img=new Image();
      img.src='data:image/'+mime+';base64,'+modelBase64(bytes);
      await img.decode();
      check(img.naturalWidth*img.naturalHeight<=16000000);
      const canvas=document.createElement('canvas'),scale=Math.min(1,768/Math.max(img.naturalWidth,img.naturalHeight));
      canvas.width=Math.max(1,Math.round(img.naturalWidth*scale));
      canvas.height=Math.max(1,Math.round(img.naturalHeight*scale));
      canvas.getContext('2d').drawImage(img,0,0,canvas.width,canvas.height);
      const url=canvas.toDataURL('image/webp',.85);
      // The cutaway and baked lighting use the average surface colour.
      canvas.width=canvas.height=1;
      const ctx=canvas.getContext('2d');
      ctx.drawImage(img,0,0,1,1);
      pictures.set(id,{url,rgb:ctx.getImageData(0,0,1,1).data});

    }
    const {url,rgb}=pictures.get(id);
    check((imageBytes+=url.length)<=limit);
    return {url,rgb};
  }
  const prims=[];
  for(const [geo,mat] of parts){
    geo.translate(-centre.x,-bounds.min.y,-centre.z);
    const {position,normal,uv}=geo.attributes,n=position.count;
    const indices=n<65536?new Uint16Array(geo.index.array):geo.index.array;
    const pbr=mat.pbrMetallicRoughness||{},color=pbr.baseColorFactor||[1,1,1,1];
    const r=pbr.roughnessFactor??1,m=pbr.metallicFactor??1;
    check(color.length===4&&[...color,r,m,mat.alphaCutoff??.5].every(x=>Number.isFinite(x)&&x>=0&&x<=1));
    const c='#'+new T.Color().fromArray(color).getHexString();
    const p={n,c,mean:c,r,m,pos:small(position),idx:modelBase64(new Uint8Array(indices.buffer)),
      nor:modelBase64(new Uint8Array(Int8Array.from(normal.array,x=>Math.round(x*127)).buffer))};
    if(uv){
      p.uv=small(uv);
      for(const [key,texture] of Object.entries({map:pbr.baseColorTexture,bump:mat.normalTexture,rough:pbr.metallicRoughnessTexture}))
        if(texture){
          const {url,rgb}=await picture(texture.index);
          p[key]=url;
          if(key==='map') p.mean='#'+[0,1,2].map(i=>Math.round(rgb[i]*parseInt(c.slice(1+i*2,3+i*2),16)/255).toString(16).padStart(2,'0')).join('');
        }
    }
    if(mat.doubleSided) p.two=1;
    if(mat.alphaMode&&mat.alphaMode!=='OPAQUE') p.holes=mat.alphaCutoff??.5;
    prims.push(p);
  }
  return {size,triangles,prims};
}

// Keep assets outside edit history. A plan owns one copy of each model in use.
function placedModels(docs=[all]){
  const used={};
  for(const doc of docs) for(const level of doc.floors||[doc]) for(const {model} of level.items||[])
    if(typeof model==='string'&&DATA.catalog[model]?.group==='Imported') used[model]=library[model];
  return Object.keys(used).length?'custom_models: '+JSON.stringify(used)+'\n':'';
}
// In Studio a model goes into the studio's library, where every project finds it again: a .glb as it is, a .gltf
// packed with its files, OBJ, STL and PLY read by Studio, and FBX and USD converted by Blender. The editor as a file without Studio
// keeps a .glb or .gltf inside this plan.
const MODEL_KINDS=['glb','gltf','fbx','obj','stl','ply','usd','usda','usdc','usdz'];
const FOREIGN_KINDS=['dae','3ds','blend','skp','max','c4d','3dm']; // known, and not read: they are exported first
const fileKind=name=>(/\.([a-z0-9]+)$/i.exec(name)||[])[1]?.toLowerCase()||'';
const isModelFile=name=>[...MODEL_KINDS,...FOREIGN_KINDS].includes(fileKind(name));
const MODEL_ROOM=32*1024*1024; // one model with the files it names, so that the request stays below Studio's limit
async function keepModels(files){
  const button=$('importModel'),status=$('modelStatus'),added=[],said=[],failed=[],asked=[];
  const takes=DATA.studio.libraryTakes||['glb'],chosen=files.filter(f=>isModelFile(f.name)),others=files.filter(f=>!isModelFile(f.name));
  if(materialsOpen) showMaterials(false);
  if(lightingOpen) showLighting(false);
  if(checkOpen) showLayoutCheck(false);
  if(guidesOpen) showGuidelines(false);
  if($('importDialog').open) $('importDialog').close();
  showFurniture(true);
  if(!chosen.length){status.textContent='Choose a model: a GLB, glTF, FBX, OBJ, STL, PLY or USD file, together with the pictures it uses.';return;}
  button.disabled=true;
  const read=async f=>modelBase64(new Uint8Array(await f.arrayBuffer()));
  let extra; // the pictures, buffers and materials that the models name, read once
  for(const [i,file] of chosen.entries()){
    const kind=fileKind(file.name),count=chosen.length>1?(i+1)+' of '+chosen.length+': ':'';
    status.textContent=(['glb','gltf'].includes(kind)?'Adding ':'Converting ')+count+file.name+'…';
    try{
      if(FOREIGN_KINDS.includes(kind)) throw Error('Export it as GLB, glTF, FBX or OBJ first.');
      if(!takes.includes(kind)) throw Error('FBX and USD files are converted with Blender, which is free. Install it from blender.org, start Studio again, then add the file.');
      const own=kind==='glb'?[]:others;
      if(kind==='glb'?file.size>24*1024*1024:file.size+own.reduce((n,f)=>n+f.size,0)>MODEL_ROOM)
        throw Error(kind==='glb'?'Choose a smaller model (24 MB maximum).':'With the files chosen beside it, it is larger than 32 MB. Choose fewer files at a time, or make the pictures smaller.');
      if(own.length) extra??=await Promise.all(own.map(async f=>({name:f.name,data:await read(f)})));
      const {id,entry,notes,units:ways}=await studioLibrary({do:'add',name:file.name,data:await read(file),files:own.length?extra:[]});
      const name=studioModel(id);
      if(!DATA.catalog[name]){
        studioEntry(id,entry);
        furnitureTypes[name]=DATA.catalog[name].type;
        buildCatalog([name]);
      }
      added.push(name);
      const about=[...notes||[],...(entry.triangles>20000?[entry.triangles.toLocaleString()+' triangles, which may be slow on phones']:[])];
      if(about.length) said.push(entry.name+': '+about.join('; ')+'.');
      if(ways?.length) asked.push(unitQuestion(entry.name,ways,way=>resizeStudioPiece(name,way.width)));
    }catch(e){failed.push(e.message.includes(file.name)?e.message:file.name+': '+e.message);} // Studio names the file itself
  }
  button.disabled=false;
  if(added.length){
    resetCatalog();
    shelf='Studio';
    filterFurniture();
  }
  status.textContent=[added.length===1?pieceLabel(added[0])+' is in your studio library. Choose a place for it.':
    added.length?added.length+' models are in your studio library.':'',...said,...failed].filter(Boolean).join(' ');
  status.append(...asked);
  const card=added.length===1&&[...$('catalogList').children].map(tile=>tile.children[0]).find(c=>c.dataset.model===added[0]);
  if(card) library[added[0]]?choosePiece(added[0],card):loadPiece(added[0],card);
}
async function importFurniture(files){
  const button=$('importModel'),status=$('modelStatus');
  if(button.disabled) return;
  if(DATA.studio?.library) return keepModels(files);
  if(materialsOpen) showMaterials(false);
  if(lightingOpen) showLighting(false);
  if(checkOpen) showLayoutCheck(false);
  if(guidesOpen) showGuidelines(false);
  if($('importDialog').open) $('importDialog').close(); // the model would be hidden behind it
  button.disabled=true;
  status.textContent='Reading model…';
  try{
    const model=await readFurniture(files);
    const file=files.find(f=>/\.gl(?:b|tf)$/i.test(f.name));
    const stem=file.name.replace(/\.[^.]+$/,'').toLowerCase().replace(/[^a-z0-9]+/g,'_').slice(0,48).replace(/^_|_$/g,'')||'model';
    let name='custom_'+stem;
    for(let i=2;Object.hasOwn(library,name);i++) name='custom_'+stem+'_'+i;
    library[name]=model;
    furnitureTypes[name]='box';
    DATA.catalog[name]={type:'box',group:'Imported'};
    resetCatalog('Imported');
    if($('catalogList').children.length) buildCatalog([name]);
    showFurniture(true);
    status.textContent=pieceLabel(name)+' · '+model.triangles.toLocaleString()+' triangles'+
      (model.triangles>20000?' · May be slow on mobile':'')+'. Place it to save it with the plan.';
  }catch(error){
    showFurniture(true);
    status.textContent='Import failed. '+error.message;
  }finally{button.disabled=false;}
}
