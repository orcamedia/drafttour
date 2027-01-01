// Moving in the 3D views: zooming to the pointer, sliding the picture, and the sign that a view is being made.
let viewShift=[0,0], viewWait=null, viewKind='';           // viewShift: mm, in Decorate and from outside. The cutaway turns around cx, cy as the plan does
function wholePlot(){                                      // the middle and the zoom that show all of the garden on the floor plan
  if(floor||!all.outside||layer!=='objects') return null;
  const [a,b,c,d]=bounds([...outsidePlot(all.outside,M.outline),...M.outline]), pad=span*.12;
  return {cx:(a+c)/2,cy:(b+d)/2,zoom:Math.min(1,(X+2*pad)/(c-a+2*pad),(Y+2*pad)/(d-b+2*pad))};
}
const leastZoom=()=>modelView()||wallView||walking?.3:Math.min(.3,wholePlot()?.zoom??.3);
const ownCentre=()=>!!decorating||outsideOn();
const viewLevel=()=>decorating?500:outsideOn()?1000:0;     // the height that each camera looks at, in mm
function viewArea(){
  return decorating?.bounds||outsideParts()?.bounds||[0,0,X,Y];
}
function shiftView([dx,dy]){                               // the middle of the picture stays over what there is to see
  if(!modelView()){cx+=dx;cy+=dy;return;}
  const [a,b,c,d]=viewArea(), keep=(v,low,high)=>Math.max(low,Math.min(high,v));
  if(ownCentre()){
    const [x,y]=[(a+c)/2,(b+d)/2];
    viewShift=[keep(x+viewShift[0]+dx,a,c)-x,keep(y+viewShift[1]+dy,b,d)-y];
  }else{cx=keep(cx+dx,a,c);cy=keep(cy+dy,b,d);}
}
function viewCentre(){
  if(!modelView()||!ownCentre()) return [cx,cy];
  const [a,b,c,d]=viewArea();
  return [(a+c)/2+viewShift[0],(b+d)/2+viewShift[1]];
}
// What is under the pointer stays under it
function zoomAt(e,by){
  const at=wallView||walking&&e.target===canvas?null:modelView()?modelLevel(e,viewLevel()):(({x,y})=>[x,y])(point(e));
  const next=Math.min(8,Math.max(leastZoom(),zoom*by)), mid=viewCentre();
  if(at) shiftView(at.map((v,i)=>(v-mid[i])*(1-zoom/next)));
  magnify(next/zoom);
}
const wheelZoom=e=>{e.preventDefault();zoomAt(e,e.deltaY<0?1.1:1/1.1);};
function slideView(e){                                     // the place that was pressed follows the pointer
  const now=modelLevel(e,viewLevel());
  if(now) shiftView(orbit.at.map((v,i)=>v-now[i]));
}
// ---------- making a view can take seconds: say so before the work starts, as nothing is drawn during it
function viewBusy(on){
  const sign=$('viewBusy');
  if(on){canvas.after(sign);sign.style.left=canvas.offsetLeft+canvas.offsetWidth/2+'px';sign.style.top=canvas.offsetTop+canvas.offsetHeight/2+'px';}
  sign.hidden=!on;
}
function nextPicture(){return new Promise(done=>{const late=setTimeout(done,120);requestAnimationFrame(()=>requestAnimationFrame(()=>{clearTimeout(late);done();}));});} // a page behind another gets no frames
const viewNow=()=>[floor,walking,!!wallView,!!decorating,outsideOn(),inYard()].join();
