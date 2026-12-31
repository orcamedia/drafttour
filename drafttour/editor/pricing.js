// Prices belong to the project. A grouped run of units is one placement, or one for each cabinet when the project prices them so.
function costPlacements(byCabinet=!!all.pricing?.cabinets){
  return (all.floors||[all]).flatMap((level,i)=>(level.items||[]).flatMap(item=>{
    const model=typeof item.model==='string'?item.model:null;
    const at=item.at.length===2?item.at:middle(item.at);
    const room=level.rooms.find(r=>inRoom(r,at));
    const place={level:'Floor '+(i+1)+(all.floors&&level.name?' · '+level.name:''),room:room?.name||'Other spaces'};
    if(byCabinet&&Array.isArray(item.model))return cabinetCosts(item).map(part=>({...part,...place}));
    return [{key:model?'model:'+model:'type:'+item.type,name:pieceLabel(model||item.type),...place}];
  }));
}
function liveEstimate(id,c,prefix=''){
  const node=$(id);
  node.hidden=!c;
  if(!c){node.innerHTML='';return;}
  const {total,balance,currency,missing}=c;
  const budget=balance===null?null:total+balance;
  const percent=budget?Math.min(100,Math.round(100*total/budget)):total?100:0;
  const meter=budget===null?'':'<progress value="'+percent+'" max="100" aria-label="Budget used"></progress>';
  const status=balance===null?'':balance<0?' · '+costText(-balance)+' over budget':
    ' · '+costText(balance)+(missing?' left before missing prices':' left');
  node.classList.toggle('over',balance!==null&&balance<0);
  node.innerHTML=meter+prefix+escapeText(currency)+' '+costText(total)+(missing?' · '+missing+' unpriced':'')+status;
}
function costSummary(){
  if(libraryOpen)for(const tile of $('catalogList').children){
    const card=tile.children[0];
    const value=all.pricing?.prices?.['model:'+card.dataset.model];
    const tag=card.querySelector('.piecePrice');
    tag.hidden=value==null;
    if(!tag.hidden)tag.textContent=(all.pricing.currency||'USD')+' '+costText(Math.round(value*100));
  }
  const c=all.pricing&&estimateCosts(all.pricing,costPlacements());
  liveEstimate('liveCost',c);
  liveEstimate('decorCost',c);
  if(!c){$('costBadge').textContent='Set prices';return;}
  $('costBadge').textContent=c.currency+' '+costText(c.total)+(c.missing?' · partial':'');
}
function costCsv(c){
  const amount=n=>(n/100).toFixed(2);
  const rows=[['Floor','Room','Item','Price key','Quantity','Unit price','Amount', 'Currency']];
  for(const g of c.groups)for(const [place,n] of g.locations){
    rows.push([place.level,place.room,g.name,g.key,n,g.unit===null?'Unpriced':amount(g.unit),
      g.unit===null?'':amount(g.amounts.get(place)),c.currency]);
  }
  for(const [key,value] of [...c.lines,[c.missing?'Partial estimate':'Project estimate',c.total]]){
    rows.push(['','',key,'','','',amount(value),c.currency]);
  }
  const quote=v=>{
    const s=String(v);
    return '"'+(/^\s*[=+@-]/.test(s)?"'":'')+s.replaceAll('"','""')+'"';
  };
  return rows.map(row=>row.map(quote).join(',')).join('\r\n')+'\r\n';
}
function costInput(id,label,max=99999999.99){
  const value=$(id).value.trim();
  if(value==='')return undefined;
  if(!/^\d+(?:\.\d{1,2})?$/.test(value)||Number(value)>max)
    throw Error(label+' needs a number between 0 and '+max+' with up to two decimals.');
  return Number(value);
}
function setupPricing(){
  const dialog=$('costDialog'),save=$('costSave'),csv=$('costDownload');
  const settings={budget:'Budget',delivery:'Delivery',installation:'Installation',other:'Other costs',tax:'Tax',contingency:'Contingency'};
  let placements,groups,draft,result,book; // book: the prices the form started from
  function update(){
    save.disabled=csv.disabled=true;
    try{
      const currency=$('costCurrency').value.trim().toUpperCase();
      if(!/^[A-Z]{3}$/.test(currency))throw Error('Enter a three-letter currency code such as USD or MVR.');
      const prices={...book};
      groups.forEach(({key,name},i)=>{
        const value=costInput('price-'+i,name);
        if(value===undefined)delete prices[key];
        else prices[key]=value;
      });
      draft={currency,prices,share:$('costShare').checked,...($('costCabinets').checked&&{cabinets:true})};
      for(const [key,label] of Object.entries(settings)){
        const value=costInput('cost-'+key,label,['tax','contingency'].includes(key)?100:undefined);
        if(value!==undefined)draft[key]=value;
      }
      result=estimateCosts(draft,placements);
      const {total,missing,count,balance,rooms,lines}=result;
      $('costAmount').textContent=currency+' '+costText(total);
      $('costStatus').textContent=missing?'Partial estimate · '+missing+' of '+count+' placements unpriced':count+' placements · All priced';
      $('costStatus').classList.toggle('partial',!!missing);
      $('costBalance').textContent=balance===null?'':balance<0?costText(-balance)+' over budget':
        costText(balance)+(missing?' left before missing prices':' remaining');
      $('costBalance').classList.toggle('over',balance<0);
      result.groups.forEach(({unit,amount},i)=>$('extension-'+i).textContent=unit===null?'—':costText(amount));
      const line=(label,value)=>'<div><span>'+escapeText(label)+'</span><b>'+escapeText(value)+'</b></div>';
      $('costLines').innerHTML=lines.map(([k,v])=>line(k,costText(v))).join('');
      $('costRooms').innerHTML=rooms.map(r=>line(r.level+' / '+r.room,costText(r.total)+(r.missing?' · '+r.missing+' unpriced':''))).join('');
      save.disabled=csv.disabled=false;
    }catch(e){
      $('costRawError').textContent=e.message;
      $('costAmount').textContent='—';
      for(const id of ['costStatus','costBalance','costLines','costRooms'])$(id).textContent='';
      groups.forEach((g,i)=>{if(g.qty)$('extension-'+i).textContent='—';});
      return;
    }
    $('costRawError').textContent='';
  }
  function list(prices){ // a row for everything that is priced
    placements=costPlacements($('costCabinets').checked);
    groups=estimateCosts({prices},placements).groups;
    const each=key=>key.startsWith('model:')?'model':key.startsWith('type:')?'type':/^unit:(worktop|splashback) /.test(key)?'metre':'cabinet';
    $('costRows').innerHTML=groups.map(({key,name,qty},i)=>
      '<div><label for="price-'+i+'">'+escapeText(name)+'<small>'+qty+' × '+each(key)+'</small></label>'+
      '<input id="price-'+i+'" inputmode="decimal" placeholder="Unpriced" aria-label="'+escapeText(name)+' unit price">'+
      '<b id="extension-'+i+'"></b></div>').join('')||'<p>Add furniture to price individual pieces.</p>';
    const used=new Set(groups.map(g=>g.key));
    const unused=Object.keys(furnitureTypes).sort().filter(n=>!used.has('model:'+n));
    $('costLibrary').open=false;
    $('costUnused').innerHTML=unused.map((name,i)=>
      '<label>'+escapeText(pieceLabel(name))+'<input id="price-'+(groups.length+i)+'" inputmode="decimal" placeholder="Unpriced"></label>').join('');
    for(const name of unused)groups.push({key:'model:'+name,name:pieceLabel(name)});
    groups.forEach(({key},i)=>$('price-'+i).value=String(prices?.[key]??''));
  }
  $('costCabinets').onchange=()=>{update();if(draft)book=draft.prices;list(book);update();};
  $('openCosts').onclick=()=>{
    const pricing=all.pricing||{};
    draft=null;book={...pricing.prices};
    $('costCabinets').checked=!!pricing.cabinets;
    $('costByCabinet').hidden=!(all.floors||[all]).some(f=>f.items?.some(i=>Array.isArray(i.model)));
    $('costCurrency').value=pricing.currency||'USD';
    $('costShare').checked=!!pricing.share;
    for(const key of Object.keys(settings))$('cost-'+key).value=String(pricing[key]??'');
    list(book);
    update();dialog.showModal();dialog.scrollTop=0;
  };
  dialog.oninput=update;
  dialog.onkeydown=e=>e.stopPropagation();
  $('costCancel').onclick=()=>dialog.close();
  save.onclick=()=>{
    update();if(save.disabled)return;
    if(JSON.stringify(draft)!==JSON.stringify(all.pricing))edit(()=>{all.pricing=draft;});
    dialog.close();
  };
  csv.onclick=()=>{
    update();if(csv.disabled)return;
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([costCsv(result)],{type:'text/csv;charset=utf-8'}));
    a.download='project-estimate.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  };
}
