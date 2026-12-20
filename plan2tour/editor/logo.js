// A chosen logo as a small PNG, so that a large photo or an unusual colour format cannot cause trouble later.
async function logoPicture(file){
  if(!/^image\/(png|jpeg|webp)$/.test(file.type)) throw Error('Choose a PNG, JPEG or WebP logo.');
  const url=URL.createObjectURL(file),image=new Image();
  try{
    image.src=url;
    await image.decode().catch(()=>{throw Error('This logo could not be read. Save it again as PNG and retry.');});
    const scale=Math.min(1,1000/Math.max(image.naturalWidth,image.naturalHeight)),canvas=document.createElement('canvas');
    canvas.width=Math.max(1,Math.round(image.naturalWidth*scale));
    canvas.height=Math.max(1,Math.round(image.naturalHeight*scale));
    canvas.getContext('2d').drawImage(image,0,0,canvas.width,canvas.height);
    return canvas.toDataURL('image/png');
  }finally{URL.revokeObjectURL(url);}
}
