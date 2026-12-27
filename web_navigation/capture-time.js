/* Capture civil time is never silently interpreted in the viewer's time zone. */
(function(root){
  'use strict';
  const pad=x=>String(x).padStart(2,'0');
  function parts(value){
    const m=/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2})(?:\.(\d{1,3}))?)?$/.exec(value||'');
    if(!m)throw Error('Enter a complete capture date and time.');
    const p=m.slice(1,7).map(x=>Number(x||0)),ms=Number((m[7]||'').padEnd(3,'0'));
    const d=new Date(0);d.setUTCFullYear(p[0],p[1]-1,p[2]);d.setUTCHours(p[3],p[4],p[5],ms);
    if(d.getUTCFullYear()!==p[0]||d.getUTCMonth()!==p[1]-1||d.getUTCDate()!==p[2]||
       d.getUTCHours()!==p[3]||d.getUTCMinutes()!==p[4]||d.getUTCSeconds()!==p[5])
      throw Error('The capture date or time is invalid.');
    return {p,ms,wall:d.getTime()};
  }
  function offsetMinutes(zone){
    if(zone==='UTC')return 0;
    const m=/^([+-])(\d{2}):(\d{2})$/.exec(zone||'');
    if(!m||Number(m[3])>=60)throw Error('Choose the time zone used when the photo was taken.');
    const n=Number(m[2])*60+Number(m[3]);
    if(n>840||(m[1]==='-'&&n>720))throw Error('Invalid capture-time UTC offset.');
    return (m[1]==='-'?-1:1)*n;
  }
  function localString(d){
    return d.getFullYear()+'-'+pad(d.getMonth()+1)+'-'+pad(d.getDate())+'T'+pad(d.getHours())+':'+pad(d.getMinutes())+':'+pad(d.getSeconds());
  }
  function utcString(value){
    const d=new Date(value);if(!Number.isFinite(d.getTime()))throw Error('Invalid original UTC.');
    return d.toISOString().slice(0,19);
  }
  function resolve(value,zone,originalUtc){
    const {p,ms,wall}=parts(value);let instant;
    if(zone==='DEVICE'){
      const d=new Date(0);d.setFullYear(p[0],p[1]-1,p[2]);d.setHours(p[3],p[4],p[5],ms);
      if(d.getFullYear()!==p[0]||d.getMonth()!==p[1]-1||d.getDate()!==p[2]||d.getHours()!==p[3]||d.getMinutes()!==p[4]||d.getSeconds()!==p[5])
        throw Error('This local time does not exist because the clock changed. Choose an explicit UTC offset.');
      instant=d.getTime();
      for(let minutes=-180;minutes<=180;minutes+=15){
        if(minutes&&localString(new Date(instant+minutes*60000))===localString(d))
          throw Error('This local time occurs twice when the clock changes. Choose an explicit UTC offset.');
      }
    }else instant=wall-offsetMinutes(zone)*60000;
    if(originalUtc&&/(Z|[+-]\d{2}:\d{2})$/.test(originalUtc)){
      const original=new Date(originalUtc).getTime();
      if(Number.isFinite(original)&&Math.floor(original/1000)===Math.floor(instant/1000))instant=original;
    }
    return new Date(instant).toISOString();
  }
  const api={resolve,utcString,localString,offsetMinutes};
  root.ZenithCaptureTime=api;
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(globalThis);
