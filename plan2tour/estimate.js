// Shared by the editor and client packet. Calculate in hundredths of the project
// currency. Round each percentage once, to the nearest hundredth, half up.
function estimateCosts(pricing,placements){
  const cents=n=>Math.round((n??0)*100);
  const charge=(base,rate)=>Number((BigInt(base)*BigInt(cents(rate))+5000n)/10000n);
  const groups=new Map(),rooms=new Map();
  let furniture=0,missing=0;
  for(const {key,name,level,room} of placements){
    const unit=Object.hasOwn(pricing.prices||{},key)?cents(pricing.prices[key]):null;
    const id=JSON.stringify([level,room]);
    if(!groups.has(key))groups.set(key,{key,name,unit,qty:0,locations:new Map()});
    if(!rooms.has(id))rooms.set(id,{level,room,total:0,missing:0});
    const group=groups.get(key),place=rooms.get(id);
    group.qty++;
    group.locations.set(place,(group.locations.get(place)||0)+1);
    if(unit===null){missing++;place.missing++;}
    else{furniture+=unit;place.total+=unit;}
  }
  const delivery=cents(pricing.delivery),installation=cents(pricing.installation),other=cents(pricing.other);
  const base=furniture+delivery+installation+other;
  const tax=charge(base,pricing.tax),reserve=charge(base,pricing.contingency);
  const total=base+tax+reserve;
  if(!Number.isSafeInteger(total))throw Error('Project amount is too large.');
  const lines=[['Furniture',furniture],['Delivery',delivery],['Installation',installation],['Other costs',other],
    ['Tax ('+(pricing.tax||0)+'%)',tax],['Contingency ('+(pricing.contingency||0)+'%)',reserve]];
  return {currency:pricing.currency||'USD',groups:[...groups.values()],rooms:[...rooms.values()],lines,
    count:placements.length,missing,total,balance:pricing.budget==null?null:cents(pricing.budget)-total};
}
function costText(cents){
  return (cents/100).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
}
