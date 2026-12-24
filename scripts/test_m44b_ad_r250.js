const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('backend/accounts/static/accounts/placement_m27b.js','utf8');
function setup({status=200,verify=true,delay=false}={}){
  const events={},docEvents={},buttonEvents={};let observer,fetches=0,release;const form={action:'/app/placement/',addEventListener(){},requestSubmit(){}};
  const img={dataset:{m27bImage:'/commercial/served/token/image/'},hidden:true,removeAttribute(){delete this.src;}};
  const video={pause(){this.paused=true;},load(){},removeAttribute(){delete this.src;},hidden:true};
  const button={dataset:{m27bVideo:'/commercial/served/token/video/'},addEventListener(k,f){buttonEvents[k]=f;}};
  const card={dataset:{},isConnected:true,querySelector(q){return q==='form'?form:q==='video'?video:q==='[data-m27b-video]'?button:null;},querySelectorAll(q){return q==='form'?[form]:[img];},closest(){return this;},remove(){this.isConnected=false;}};
  const document={visibilityState:'visible',querySelector(){return card;},addEventListener(k,f){docEvents[k]=f;}};
  const window={IntersectionObserver:true,addEventListener(k,f){events[k]=f;},cwVerifyEntitlementR200:async()=>{if(!verify)throw Error('denied');}};
  const c={window,document,navigator:{onLine:true},location:{href:'https://cw.example/app/',origin:'https://cw.example'},URL,FormData:class{set(){}},IntersectionObserver:class{constructor(cb){observer=cb;}observe(){}disconnect(){}},fetch:async()=>{fetches++;if(delay)await new Promise(r=>release=r);return{ok:status===200,json:async()=>({recorded:true})};}};
  vm.runInNewContext(source,c);return {events,docEvents,buttonEvents,card,img,video,document,get fetches(){return fetches;},intersect:()=>observer([{isIntersecting:true,intersectionRatio:.7}]),release:()=>release()};
}
(async()=>{let s=setup();assert.equal(s.img.src,undefined);await s.intersect();assert.equal(s.fetches,1);assert.match(s.img.src,/commercial\/served/);await s.intersect();assert.equal(s.fetches,1);await s.buttonEvents.click();assert.match(s.video.src,/video/);s.events['cw-private-invalidated']();assert.equal(s.card.isConnected,false);assert.equal(s.video.src,undefined);assert.equal(s.img.src,undefined);
s=setup({status:403});await s.intersect();assert.equal(s.card.isConnected,false);assert.equal(s.img.src,undefined);
s=setup({verify:false});await s.buttonEvents.click();assert.equal(s.card.isConnected,false);assert.equal(s.video.src,undefined);
s=setup({delay:true});const pending=s.intersect();s.events.offline();s.release();await pending;assert.equal(s.img.src,undefined);assert.equal(s.card.isConnected,false);
s=setup();s.document.visibilityState='hidden';s.docEvents.visibilitychange();await s.intersect();assert.equal(s.fetches,0);
console.log('5 lifecycle scenarios passed');})().catch(e=>{console.error(e);process.exitCode=1;});
