// Lengths typed and shown in feet and inches or metres, while the code keeps to mm.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const c=vm.createContext({});
vm.runInContext(fs.readFileSync(process.argv[2],'utf8')+';const into=u=>{units=u;};globalThis.into=into;',c);
const near=(text,mm)=>assert.ok(Math.abs(c.readLength(text)-mm)<.01,text+' was read as '+c.readLength(text));
c.into('ft');
for(const [text,mm] of [["5' 8 1/2\"",1739.9],["5'8.5\"",1739.9],["5'",1524],["5.5'",1676.4],["5'-8\"",1727.2],['5 ft 8 in',1727.2],['5′ 8½″',1739.9],
  ['68.5',1739.9],['3/4"',19.05],['1-1/2',38.1],['900 mm',900],['2.4m',2400],['90cm',900],["-2' 6\"",-762],['0',0],['8 feet',2438.4],["12''",304.8]]) near(text,mm);
for(const text of ['','abc','5 8',"5' 8x",'1/0','"',"'","5' 900mm",'1e3']) assert.ok(Number.isNaN(c.readLength(text)),text+' is no length');
for(const [mm,text] of [[2700,"8' 10 5/16\""],[0,'0"'],[19.05,'3/4"'],[304.7,"1' 0\""],[-762,"-2' 6\""],[100,'3 15/16"'],[-.1,'0"']]) assert.equal(c.showLength(mm),text);
for(let mm=0;mm<9000;mm+=7) assert.ok(Math.abs(c.readLength(c.showLength(mm))-mm)<=.8,'What is shown for '+mm+' can be typed');
assert.equal(c.showUnits('Use 20 to 2000 mm.'),"Use 13/16\" to 6' 6 3/4\".");
assert.equal(c.showUnits('Cabinets start at 1,500 mm. Width (mm)'),"Cabinets start at 4' 11 1/16\". Width (ft in)");
assert.equal(c.showUnits('A 35 mm lens'),'A 35 mm lens');
assert.equal(c.showUnits('Use 20 to 2,000 mm.','Entre 20 y 2,000 mm.'),"Entre 13/16\" y 6' 6 3/4\".");
assert.equal(c.showUnits('Off by about 1500 mm.','約1500 mmの誤差です。'),"約4' 11 1/16\"の誤差です。");
assert.equal(c.showUnits('A 35 mm lens','Un objetivo de 35 mm'),'Un objetivo de 35 mm');
c.into('m');near('2.4',2400);near('2400 mm',2400);near("5' 0\"",1524);
assert.equal(c.showUnits('Check 50–500 mm'),'Check 0.05–0.5 m');
c.into('mm');assert.equal(c.showUnits('Use 20 to 2000 mm.'),'Use 20 to 2000 mm.');
