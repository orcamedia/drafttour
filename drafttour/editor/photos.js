// Your own photos of the rooms, for the client packet. The plan keeps only a file name: Studio puts the picture in the project folder.
function setupPhotos(){
  const dialog=$('photosDialog'),says=(text,bad)=>{$('photosStatus').textContent=text;$('photosStatus').classList.toggle('bad',!!bad);};
  $('openPhotos').hidden=!savable();
  if(!savable()) return;
  let target,busy=false;
  const levels=()=>all.floors||[all];
  const roomAt=([level,i])=>levels()[level].rooms[i];
  function show(){
    $('photosList').replaceChildren(...levels().flatMap((level,f)=>level.rooms.map((room,i)=>{
      const row=document.createElement('div'),label=document.createElement('span'),place=all.floors?(level.name||'Floor '+(f+1))+' · ':'';
      const button=(text,act)=>{const b=document.createElement('button');b.type='button';b.textContent=text;b.disabled=busy;b.setAttribute('aria-label',text+' photo · '+place+room.name);b.onclick=act;row.append(b);};
      row.className='photoRow';
      if(room.photo){
        const image=document.createElement('img');
        image.alt='Photo of '+room.name;
        image.src='/p/'+encodeURIComponent(DATA.studio.folder)+'/photo/'+encodeURIComponent(room.photo);
        image.onerror=()=>{label.append(' · the picture cannot be found');image.remove();};
        row.append(image);
      }
      label.textContent=place+room.name;
      row.append(label);
      button(room.photo?'Replace':'Choose',()=>{target=[f,i];$('photoFile').click();});
      if(room.photo) button('Remove',()=>{edit(()=>{delete roomAt([f,i]).photo;});says('');show();});
      return row;
    })));
  }
  $('openPhotos').onclick=()=>{
    if(dragging()||dialog.open) return;
    if(walking) stopSteps();
    if(DATA.studio.example) return void savePlan(); // a project of your own first
    says('');show();
    dialog.showModal();
  };
  dialog.onkeydown=e=>e.stopPropagation();
  dialog.oncancel=e=>{if(busy) e.preventDefault();};
  $('closePhotos').onclick=()=>dialog.close();
  $('photoFile').onchange=async e=>{
    const file=e.target.files[0],at=target;
    e.target.value='';
    if(!file||busy) return;
    busy=$('closePhotos').disabled=true;
    show();says('Adding '+file.name+'…');
    try{
      const picture=await smallPicture(file,1920,'image/jpeg');
      const response=await studioRequest('photo',JSON.stringify({data:picture.split(',')[1]})).catch(e=>{throw e instanceof TypeError?Error('Studio is not running. Start it again, then choose the photo.'):e;});
      const {name}=await response.json();
      if(roomAt(at).photo!==name) edit(()=>{roomAt(at).photo=name;});
      says('Added. Build files puts it in the client packet.');
    }catch(error){says(error.message,true);}
    finally{busy=$('closePhotos').disabled=false;show();}
  };
}
