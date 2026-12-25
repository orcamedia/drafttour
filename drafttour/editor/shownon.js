// Where a size and a gap are shown. A dimension can have a mark after its number, such as * for a figure in doubt,
// and can be for the tour only: drawn on the floor there and left off the drawing. The gaps of a partition can be
// left off the drawing too: the drawing then has an unbroken line, and the gaps stay open in 3D and in the tour.
const MARK_LONGEST=12;
const dimensionMark=dim=>String(dim.suffix??'');
const dimensionDash=(dim,px)=>dim.tour_only?` stroke-dasharray="${7*px} ${5*px}"`:''; // a broken line: not on the drawing
const gapsHidden=partition=>partition.gaps_on_plan===false;
// The mark and the tick of a chosen dimension, above its Delete button.
function dimensionSets(o){
  $('remove').insertAdjacentHTML('beforebegin','<label>Mark after the number · * for a figure in doubt<input type="text" id="d-mark" maxlength="'+MARK_LONGEST+'" value="'+escapeText(dimensionMark(o.dim))+'"></label>'+
    '<label class="magnet"><input type="checkbox" id="d-tourOnly"'+(o.dim.tour_only?' checked':'')+'>Only in the tour, not on the drawing</label>');
  $('d-mark').onchange=()=>{
    const q=current(), mark=String($('d-mark').value??'').trim();
    if(mark===dimensionMark(q.dim)) return;
    edit(()=>{const dim=plan.dimensions[q.i];if(mark)dim.suffix=mark;else delete dim.suffix;});
    $('hint').textContent=mark?q.name+' is written '+rulerLength(q.dim.mm)+mark+' · Say what '+mark+' means in the notes of the plan':q.name+' has no mark';
  };
  $('d-tourOnly').onchange=()=>{
    const q=current(), on=$('d-tourOnly').checked;
    edit(()=>{const dim=plan.dimensions[q.i];if(on)dim.tour_only=true;else delete dim.tour_only;});
    $('hint').textContent=on?q.name+' is drawn on the floor in the tour and left off the drawing':q.name+' is on the drawing and in the tour';
  };
}
// The tick of a chosen partition that has gaps.
function gapsDrawnField(o){
  if(o.key!=='partitions'||!gapsOf(o.obj).length) return '';
  return '<label class="magnet"><input type="checkbox" id="s-gapsDrawn"'+(gapsHidden(o.obj)?'':' checked')+'>Show the gaps on the drawing</label>';
}
function wireGapsDrawn(){
  const o=current();
  if(o?.key!=='partitions'||!gapsOf(o.obj).length) return;
  $('s-gapsDrawn').onchange=()=>{
    const q=current(), on=$('s-gapsDrawn').checked;
    edit(()=>{const partition=plan.partitions[q.i];if(on)delete partition.gaps_on_plan;else partition.gaps_on_plan=false;});
    $('hint').textContent=on?'The drawing shows the gaps of '+q.name:'The drawing has an unbroken line for '+q.name+' · The gaps stay open in 3D and in the tour';
  };
}
