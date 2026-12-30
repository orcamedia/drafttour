// NOAA General Solar Position Calculations. East longitude and offsets east
// of UTC are positive. The date is local civil time, independent of this device.
function siteSun(date,time,latitude,longitude,offset,north=0){
  const day=Date.parse(date+'T00:00:00Z'),year=new Date(day).getUTCFullYear();
  if(!Number.isFinite(day)||year<1000||new Date(day).toISOString().slice(0,10)!==date||
    !/^([01]\d|2[0-3]):[0-5]\d$/.test(time))throw Error('Enter a valid local date and time.');
  for(const [name,value,min,max] of [['Latitude',latitude,-90,90],['Longitude',longitude,-180,180],['UTC offset',offset,-12,14]]){
    if(!Number.isFinite(value)||value<min||value>max)throw Error(name+' must be between '+min+' and '+max+'.');
  }
  const [hours,minutes]=time.split(':').map(Number),local=hours*60+minutes;
  const start=Date.UTC(year,0,1),days=(Date.UTC(year+1,0,1)-start)/86400000;
  const rad=Math.PI/180,g=2*Math.PI/days*((day-start)/86400000+local/1440-.5);
  const c=Math.cos,s=Math.sin;
  const eq=229.18*(.000075+.001868*c(g)-.032077*s(g)-.014615*c(2*g)-.040849*s(2*g));
  const dec=.006918-.399912*c(g)+.070257*s(g)-.006758*c(2*g)+.000907*s(2*g)-.002697*c(3*g)+.00148*s(3*g);
  const angle=((local+eq+4*longitude-60*offset)/4-180)*rad,lat=latitude*rad;
  const east=-c(dec)*s(angle),up=s(lat)*s(dec)+c(lat)*c(dec)*c(angle);
  const pole=c(lat)*s(dec)-s(lat)*c(dec)*c(angle);
  const altitude=Math.atan2(up,Math.hypot(east,pole))/rad,azimuth=(Math.atan2(east,pole)/rad+360)%360;
  return {azimuth,altitude,vector:sunVector(azimuth+north,altitude)};
}
function setupSolar(){
  const now=new Date(),local=new Date(now-now.getTimezoneOffset()*60000).toISOString();
  $('sunDate').value=local.slice(0,10);
  $('sunTime').value='12:00';
  $('sunZone').value=-now.getTimezoneOffset()/60;
  const read=()=>{
    try{
      const result=siteSun($('sunDate').value,$('sunTime').value,$('sunLat').valueAsNumber,
        $('sunLon').valueAsNumber,$('sunZone').valueAsNumber,all.north??0);
      $('sunResult').textContent='Azimuth '+result.azimuth.toFixed(1)+'° · Elevation '+result.altitude.toFixed(1)+'° · Plan north '+(all.north??0)+'°';
      if(result.vector[1]<=0)throw Error('Sun below the horizon. Choose daylight hours or use Night preview.');
      return result.vector;
    }catch(e){$('sunResult').textContent=e.message;}
  };
  for(const id of ['sunDate','sunTime','sunZone','sunLat','sunLon'])$(id).oninput=read;
  $('sunMale').onclick=()=>{
    $('sunLat').value=4.1755;$('sunLon').value=73.5093;$('sunZone').value=5;read();
  };
  $('sunApply').onclick=()=>{
    const vector=read();
    if(vector)changeLight(()=>{all.sun=vector;});
  };
}
