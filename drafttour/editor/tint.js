// Clear glass in a colour of its own, for a bathtub and for the bowls of a basin (tubs.py): what they are made of and the fields.
const TINTS=[['#b5651d','Amber'],['#3f8f8a','Sea green'],['#3d6fa8','Blue'],['#a8596b','Rose'],['#6f7a78','Smoke']];
const takesTint=o=>o.key==='items'&&!o.obj.model&&(o.obj.type==='tub'||o.obj.type==='basin'&&(o.obj.design==='vanity'||wideOf(o)>=750));
function tintFields(o){
  if(!takesTint(o)) return '';
  const now=o.obj.tint?.toLowerCase(),own=now&&!TINTS.some(([c])=>c===now);
  return `<label>${o.obj.type==='tub'?'Tub':'Bowl'} made of<select id="tintKind"><option value="">White china</option>`+
    TINTS.map(([c,t])=>`<option value="${c}"${c===now?' selected':''}>${t} glass</option>`).join('')+
    `<option value="own"${own?' selected':''}>Glass in your own colour</option></select></label>`+
    (now?`<label>Colour of the glass<input type="color" id="tintColour" value="${escapeText(now)}"></label>`:'');
}
function wireTint(){
  if(!$('tintKind')) return;
  const set=v=>edit(()=>{const a=current().obj;if(v)a.tint=v;else delete a.tint;});
  $('tintKind').onchange=()=>{const v=$('tintKind').value;set(v==='own'?'#8a9a5b':v);};
  if($('tintColour')) $('tintColour').onchange=()=>set($('tintColour').value);
}
