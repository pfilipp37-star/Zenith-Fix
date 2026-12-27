/* English segmented capture clock; the hidden value keeps the solver contract. */
(function(){
  'use strict';
  const value=document.getElementById('captureTime');
  const names=['Year','Month','Day','Hour','Minute','Second'];
  const fields=names.map(name=>document.getElementById('capture'+name));
  window.setCaptureTime=function(text){
    value.value=text||'';
    const match=/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?/.exec(text||'');
    fields.forEach((field,index)=>{field.value=match?(match[index+1]||'00'):''});
  };
  function update(){
    const values=fields.map(field=>field.value.trim());
    const complete=values.every((part,index)=>new RegExp(index===0?'^\\d{4}$':'^\\d{1,2}$').test(part));
    const [year,month,day,hour,minute,second]=values.map((part,index)=>index?part.padStart(2,'0'):part);
    value.value=complete?`${year}-${month}-${day}T${hour}:${minute}:${second}`:'';
    value.dispatchEvent(new Event('input',{bubbles:true}));
  }
  fields.forEach(field=>{
    field.addEventListener('input',update);
    field.addEventListener('change',update);
    if(field.tagName==='INPUT')field.addEventListener('blur',()=>{
      if(/^\d{1,2}$/.test(field.value)&&field.id!=='captureYear')field.value=field.value.padStart(2,'0');
    });
  });
})();
