// Openings with a curved top, and passages without a door. The same sums as drafttour/arches.py: keep the two alike. The 3D view draws them with viewer/scene.js.
const ARCHES={round:'Round',shallow:'Shallow curve',pointed:'Pointed',corners:'Rounded corners'};
const archUsual=(shape,wide)=>Math.round(({round:wide/2,shallow:wide/6,pointed:wide*.75,corners:Math.min(200,wide/2)})[shape]*10)/10;
const archOf=(o,wide)=>ARCHES[o.arch]?{shape:o.arch,rise:o.rise??archUsual(o.arch,wide)}:undefined;
const holeLong=g=>g.v?g.hole[3]-g.hole[1]:g.hole[2]-g.hole[0];
const doorArch=o=>archOf(o,holeLong(doorGeometry(o)));
const windowArch=o=>{const [a,b,c,d]=(flat(o)?{at:flat(o)}:upright(o)).at;return archOf(o,Math.max(c-a,d-b));};
function archHeight({shape,rise:r},wide,u){ // how far the curve is above the straight sides, u mm from one side
  const a=wide/2, x=Math.min(Math.abs(u-a),a), root=v=>Math.sqrt(Math.max(0,v));
  if(shape==='round') return r*root(1-(x/a)**2);
  if(shape==='shallow'){const R=(a*a+r*r)/(2*r);return root(R*R-x*x)-R+r;}
  if(shape==='pointed'){const R=(a*a+r*r)/(2*a);return root(R*R-(x+R-a)**2);}
  const d=a-x;return d>=r?r:root(r*r-(r-d)**2);
}
const archable=(o,key)=>key==='windows'||!onGlass(o)&&o.slide!=='panel'&&!o.fold;
function archProblem(o,key){
  if(key==='doors'&&o.passage&&(o.slide||o.fold||'glass' in o||o.curtains||o.inset)) return 'A passage has no door: its door settings have to go';
  if(key==='doors'&&o.passage&&onGlass(o)) return 'A passage goes in a wall. Use a gap in a glass partition';
  if(!('arch' in o)) return '';
  if(!archable(o,key)) return 'A door in a glass wall, or one that folds or slides in panels, needs a flat top';
  const door=key==='doors', wide=door?holeLong(doorGeometry(o)):0, q=door?doorArch(o):windowArch(o), span=door?wide:(([a,b,c,d])=>Math.max(c-a,d-b))((flat(o)?{at:flat(o)}:upright(o)).at);
  const [sill,head]=door?[0,o.height??M.doorH]:windowHeights(o), low=q.shape==='pointed'?span/2:20, most=['shallow','corners'].includes(q.shape)?span/2:span;
  if(!(q.rise>=low-.1&&q.rise<=most+.1)) return `The rise of this arch must be from ${Math.round(low)} to ${Math.round(most)} mm`;
  const left=head-sill-q.rise;
  return left<(door?1000:0)?`The arch leaves ${Math.round(left)} mm for its straight sides${door?', and a door needs 1000 mm':''}. Give it less rise, or make the opening higher`:'';
}
function archFields(o){
  if(!['windows','doors'].includes(o.key)) return '';
  if(o.obj.shape) return ''; // it has an outline of its own
  const a=o.obj, door=o.key==='doors', q=door?doorArch(a):windowArch(a);
  return (door&&!onGlass(a)?`<label class="check"><input id="doorPassage" type="checkbox"${a.passage?' checked':''}> No door, only an opening</label>`:'')+
    (archable(a,o.key)||a.arch?'<div class="numbers"><label>Top<select id="archShape"><option value="">Flat</option>'+Object.entries(ARCHES).map(([k,t])=>`<option value="${k}"${a.arch===k?' selected':''}>${t}</option>`).join('')+'</select></label>'+
      (q?`<label>Rise of the curve<input id="archRise" type="number" data-mm step="any" min="20" value="${q.rise}"></label>`:'')+'</div>':'');
}
function wireArches(){
  if($('doorPassage')) $('doorPassage').onchange=e=>edit(()=>{const a=current().obj;if(e.target.checked){for(const k of ['slide','fold','glass','curtains','inset','panels','tracks','finish','color','frame','frame_width']) delete a[k];a.passage=true;}else delete a.passage;});
  if($('archShape')) $('archShape').onchange=e=>edit(()=>{const a=current().obj;delete a.rise;if(e.target.value)a.arch=e.target.value;else delete a.arch;});
  if($('archRise')) $('archRise').onchange=e=>{
    const v=e.target.valueAsNumber;if(!Number.isFinite(v)){refresh();return;}
    edit(()=>{const {key,obj:a}=current();delete a.rise;if((key==='doors'?doorArch(a):windowArch(a)).rise!==v)a.rise=v;});
  };
}
