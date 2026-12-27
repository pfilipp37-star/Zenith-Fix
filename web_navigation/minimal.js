'use strict';
// Presentation-only enhancement. No solver, catalogue or calibration changes.
const hero=document.querySelector('.hero-copy');
if(hero){
  const demo=document.createElement('a');demo.href='/assets/demo.html';demo.className='demo-watch';
  demo.textContent='Watch the 88-second demo ↗';hero.append(demo);
}
const guide=document.querySelector('.capture-guide');
if(guide){
  const folded=document.createElement('details');folded.className='capture-guide compact-guide';
  const summary=document.createElement('summary');summary.textContent='How to take a sky photo';
  folded.append(summary,...guide.childNodes);guide.replaceWith(folded);
}
const photoPanel=document.getElementById('photoBox'),badge=document.getElementById('stateBadge');
if(photoPanel&&badge){
  const caption=document.createElement('p');caption.className='scan-caption';caption.hidden=true;
  caption.textContent='Analyzing the photograph. Star markers appear after catalogue verification.';photoPanel.append(caption);
  const update=()=>{const busy=badge.classList.contains('busy');photoPanel.classList.toggle('analyzing',busy);caption.hidden=!busy};
  new MutationObserver(update).observe(badge,{attributes:true,attributeFilter:['class']});update();
}
