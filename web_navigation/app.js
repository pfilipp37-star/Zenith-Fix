'use strict';
const $=id=>document.getElementById(id);
let active=null,activePhotoSha256=null,activeArchive=false,activeBounded=false,activeTiltInvalid=false,poll=null,position=null,captureOriginalUtc=null;
let leafletMap=null,positionMarker=null,uncertaintyCircle=null,worldOutline=null,loadedTiles=0;
let offlineWorld=null,offlineView={lon:0,lat:15,zoom:1},offlineDrag=null;
const fallbackCanvas=$('fallbackMap');

function show(message,error=false){$('notice').textContent=message;$('notice').classList.toggle('error',Boolean(error))}
function setStatus(message,busy=false){$('stateBadge').textContent=message;$('stateBadge').classList.toggle('busy',busy)}
function showCoordinates(visible){$('coordinateValues').hidden=!visible;$('locationActions').hidden=!visible}
function localString(date){const p=x=>String(x).padStart(2,'0');return date.getFullYear()+'-'+p(date.getMonth()+1)+'-'+p(date.getDate())+'T'+p(date.getHours())+':'+p(date.getMinutes())+':'+p(date.getSeconds())}
function captureUtc(){
  const local=new Date($('captureTime').value),original=captureOriginalUtc?new Date(captureOriginalUtc):null;
  if(!Number.isFinite(local.getTime()))throw Error('Provide a valid capture date and time.');
  return original&&Math.floor(original.getTime()/1000)===Math.floor(local.getTime()/1000)?original.toISOString():local.toISOString();
}
function ready(){
  const validTime=Number.isFinite(new Date($('captureTime').value).getTime());
  $('solve').disabled=!active||!validTime||(!$('gravityRecord').files.length&&(activeTiltInvalid||(!activeArchive&&!activeBounded&&!$('level').checked)));
}
function wrap(lon){return ((lon+180)%360+360)%360-180}
function offlineXY(lon,lat,w,h){
  const scale=w*offlineView.zoom/360;
  return [w/2+wrap(lon-offlineView.lon)*scale,h/2-(lat-offlineView.lat)*scale];
}
function drawOffline(){
  if(fallbackCanvas.hidden)return;
  const r=fallbackCanvas.getBoundingClientRect(),w=r.width,h=r.height;if(w<1||h<1)return;
  const ctx=fallbackCanvas.getContext('2d'),dpr=window.devicePixelRatio||1;
  fallbackCanvas.width=Math.round(w*dpr);fallbackCanvas.height=Math.round(h*dpr);
  ctx.setTransform(dpr,0,0,dpr,0,0);ctx.fillStyle='#0a2638';ctx.fillRect(0,0,w,h);
  ctx.strokeStyle='#314d60';ctx.lineWidth=.6;
  for(let lat=-80;lat<=80;lat+=20){const y=offlineXY(0,lat,w,h)[1];ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(w,y);ctx.stroke()}
  for(let lon=-180;lon<=180;lon+=30){const x=offlineXY(lon,0,w,h)[0];ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,h);ctx.stroke()}
  if(offlineWorld&&Array.isArray(offlineWorld.features)){
    ctx.fillStyle='#25485d';ctx.strokeStyle='#65899b';
    for(const f of offlineWorld.features){
      const polygons=f.geometry.type==='Polygon'?[f.geometry.coordinates]:f.geometry.type==='MultiPolygon'?f.geometry.coordinates:[];
      for(const polygon of polygons){
        ctx.beginPath();
        for(const ring of polygon){
          let last=null;
          for(const pt of ring){
            const xy=offlineXY(pt[0],pt[1],w,h);
            if(!last||Math.abs(xy[0]-last[0])>w*offlineView.zoom/2)ctx.moveTo(...xy);
            else ctx.lineTo(...xy);
            last=xy;
          }ctx.closePath();
        }ctx.fill('evenodd');ctx.stroke();
      }
    }
  }
  if(position){
    const xy=offlineXY(position.longitude,position.latitude,w,h);
    const radius=position.estimated_radius_m;
    if(Number.isFinite(radius)&&radius>0){
      const deg=radius/6371000*180/Math.PI,ry=deg*w*offlineView.zoom/360,rx=ry/Math.max(.05,Math.cos(position.latitude*Math.PI/180));
      ctx.beginPath();ctx.ellipse(xy[0],xy[1],Math.max(1,rx),Math.max(1,ry),0,0,Math.PI*2);ctx.strokeStyle='#8ff3df';ctx.setLineDash([6,5]);ctx.stroke();ctx.setLineDash([]);
    }
    ctx.beginPath();ctx.arc(xy[0],xy[1],7,0,2*Math.PI);ctx.fillStyle='#63efd8';ctx.fill();ctx.lineWidth=3;ctx.strokeStyle='#fff';ctx.stroke();
  }
}
function initOffline(){
  $('map').hidden=true;fallbackCanvas.hidden=false;$('mapOffline').hidden=false;
  fetch('/assets/world.json').then(r=>r.ok?r.json():null).then(data=>{offlineWorld=data;drawOffline()}).catch(()=>drawOffline());
  drawOffline();
}
function offlineFallback(){
  if(!leafletMap){initOffline();return}
  $('mapOffline').hidden=false;
  if(worldOutline)return;
  fetch('/assets/world.json').then(r=>r.ok?r.json():null).then(data=>{
    if(!data||!leafletMap||worldOutline)return;
    worldOutline=L.geoJSON(data,{style:{weight:.9,color:'#6892a7',fillColor:'#29495f',fillOpacity:.9}}).addTo(leafletMap);
    if(positionMarker)positionMarker.bringToFront();
  }).catch(()=>{});
}
function initMap(){
  if(typeof L==='undefined'){initOffline();return}
  try{
    leafletMap=L.map('map',{center:[15,0],zoom:2,minZoom:2,maxZoom:19,zoomControl:true,worldCopyJump:true,scrollWheelZoom:false,preferCanvas:true});
    const tiles=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{
      maxZoom:19,maxNativeZoom:19,updateWhenIdle:true,keepBuffer:2,
      attribution:'&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap contributors</a>'
    }).addTo(leafletMap);
    let errors=0;
    tiles.on('tileload',()=>{loadedTiles++;errors=0;if(worldOutline){leafletMap.removeLayer(worldOutline);worldOutline=null}$('mapOffline').hidden=true});
    tiles.on('tileerror',()=>{if(++errors>=3)offlineFallback()});
    L.control.scale({metric:true,imperial:false,position:'bottomleft'}).addTo(leafletMap);
    window.addEventListener('resize',()=>leafletMap.invalidateSize());
  }catch(error){leafletMap=null;initOffline();}
}
function updateMap(){
  if(leafletMap){
    if(positionMarker){leafletMap.removeLayer(positionMarker);positionMarker=null}
    if(uncertaintyCircle){leafletMap.removeLayer(uncertaintyCircle);uncertaintyCircle=null}
    if(position&&Number.isFinite(position.latitude)&&Number.isFinite(position.longitude)){
      const lat=Math.max(-85,Math.min(85,position.latitude)),lng=position.longitude,point=[lat,lng];
      const icon=L.divIcon({className:'zenith-marker',html:'<span class="marker-ring"></span><span class="marker-core"></span>',iconSize:[17,17],iconAnchor:[8,8]});
      positionMarker=L.marker(point,{icon,title:'Estimated position — not validated'}).addTo(leafletMap);
      positionMarker.bindPopup('<strong>PRELIMINARY STAR-BASED LOCATION</strong><br>'+position.latitude.toFixed(3)+'°, '+lng.toFixed(3)+'°<br>Not verified on real phone captures.');
      if(Number.isFinite(position.estimated_radius_m)&&position.estimated_radius_m>0){
        uncertaintyCircle=L.circle(point,{radius:position.estimated_radius_m,color:'#19ffd0',fillColor:'#19ffd0',fillOpacity:.22,opacity:1,weight:4,className:'estimate-boundary'}).addTo(leafletMap);
      }
      leafletMap.flyTo(point,6,{duration:.8});
    }else leafletMap.setView([15,0],2,{animate:false});
  }else{
    offlineView=position?{lon:position.longitude,lat:position.latitude,zoom:8}:{lon:0,lat:15,zoom:1};
    drawOffline();
  }
}
function setPoint(s){
  if(!Number.isFinite(s.latitude)||!Number.isFinite(s.longitude)||Math.abs(s.latitude)>90||Math.abs(s.longitude)>180)throw Error('The calculation returned invalid coordinates.');
  position=s;$('lat').textContent=s.latitude.toFixed(4)+'°';$('lon').textContent=s.longitude.toFixed(4)+'°';
  $('radius').textContent=Number.isFinite(s.estimated_radius_m)&&s.estimated_radius_m>0?'≈ '+Math.round(s.estimated_radius_m/1000)+' km':'Unknown';
  $('mapHint').hidden=true;showCoordinates(true);$('mapFocus').disabled=false;$('mapCity').disabled=false;
  $('openOsm').href='https://www.openstreetmap.org/?mlat='+encodeURIComponent(s.latitude)+'&mlon='+encodeURIComponent(s.longitude)+'#map=12/'+encodeURIComponent(s.latitude)+'/'+encodeURIComponent(s.longitude);
  updateMap();
}
function clearResult(){
  $('starOverlay').replaceChildren();$('starOverlay').setAttribute('hidden','');$('overlayControl').hidden=true;
  position=null;showCoordinates(false);$('lat').textContent='—';$('lon').textContent='—';$('radius').textContent='Unknown';
  $('download').hidden=true;$('mapHint').hidden=false;$('mapFocus').disabled=true;$('mapCity').disabled=true;
  $('stars').textContent='Waiting for the star catalogue';$('constellations').textContent='Matched stars and constellations will appear here.';
  $('accuracy').textContent='Experimental navigation. Real-world location accuracy has not been validated.';updateMap();
}

function captureEvidence(meta,utc){
  captureOriginalUtc=utc||meta.utc_from_exif||null;
  const bounded=meta.nominal_tilt_supported===true||(Number.isFinite(meta.zenith_tilt_deg)&&meta.zenith_tilt_deg<=5);
  const invalid=!bounded&&Number.isFinite(meta.zenith_tilt_deg)&&meta.zenith_tilt_deg>5;
  const label=$('level').parentElement.querySelector('span');
  if(label)label.textContent=bounded?'An accelerometer reading shows about '+meta.zenith_tilt_deg.toFixed(1)+'° tilt. The result will remain provisional.':invalid?'Measured tilt exceeds 5°. Retake the photo with the rear camera facing straight up.':'I checked the surface with a level. The phone was screen-down with its rear camera facing straight up.';
  if(utc)$('timeHelp').textContent='Capture time (UTC): '+utc+'. Displayed above in your device time zone.';
}
function setJobMetadata(job){
  captureEvidence(job.metadata,job.utc);
  if(active!==job.id)$('gravityRecord').value='';
  active=job.id;activePhotoSha256=job.photo_sha256;activeArchive=job.metadata.archival_allsky===true;
  activeBounded=job.metadata.nominal_tilt_supported===true||(Number.isFinite(job.metadata.zenith_tilt_deg)&&job.metadata.zenith_tilt_deg>=0&&job.metadata.zenith_tilt_deg<=5);
  activeTiltInvalid=!activeBounded&&Number.isFinite(job.metadata.zenith_tilt_deg)&&job.metadata.zenith_tilt_deg>5;
  $('level').checked=false;$('level').disabled=activeArchive||activeBounded||activeTiltInvalid;
  $('photo').src='/api/preview/'+active;$('photoBox').hidden=false;
  $('dimensions').textContent='Original: '+job.metadata.width+' × '+job.metadata.height+' pixels. Full resolution is preserved for analysis.';
  if(job.utc){$('captureTime').value=localString(new Date(job.utc))}
  else if(job.metadata.utc_from_exif){
    $('captureTime').value=localString(new Date(job.metadata.utc_from_exif));
    $('timeHelp').textContent='Capture time from EXIF, shown in your device time zone. Please verify it.';
  }else if(job.metadata.datetime_original){
    $('captureTime').value=job.metadata.datetime_original.replace(/^(\d{4}):(\d{2}):(\d{2}) /,'$1-$2-$3T');
    $('timeHelp').textContent='EXIF has no time zone. Confirm the local capture time.';
  }else{$('captureTime').value='';$('timeHelp').textContent='No capture time found. Enter the original local time.'}
  ready();
}
async function upload(file){
  if(!file)return;
  clearInterval(poll);active=null;clearResult();setStatus('Uploading',true);show('Saving the original photo…');$('solve').disabled=true;
  try{
    const form=new FormData();form.append('photo',file);
    const response=await fetch('/api/photo',{method:'POST',body:form}),job=await response.json();
    if(!response.ok)throw Error(job.error||'Photo upload failed.');
    setJobMetadata(job);$('filetitle').textContent=file.name;setStatus('Photo ready');
    show(activeArchive?'Archived all-sky image: star identification only. Please confirm the capture time.':activeTiltInvalid?'Measured tilt is too large. Retake the sky photo.':'Confirm the time and camera-up position before analysis.');
  }catch(error){show(error.message,true);setStatus('Upload failed');$('solve').disabled=true}
}
$('file').addEventListener('change',e=>upload(e.target.files[0]));
$('camera').addEventListener('change',e=>upload(e.target.files[0]));
$('level').addEventListener('change',ready);
$('gravityRecord').addEventListener('change',async()=>{
  try{
    const file=$('gravityRecord').files[0];if(!file){ready();return}
    const record=JSON.parse(await file.text());
    if(!active||record.photo_sha256!==activePhotoSha256)throw Error('The sensor record must match the uploaded original photo by SHA-256.');
    if(record.gravity_samples&&record.utc_reference==='exposure_midpoint'){
      const date=new Date(record.utc);
      if(!Number.isFinite(date.getTime())||!/(Z|\+00:00)$/.test(record.utc))throw Error('The paired exposure midpoint must use UTC.');
      captureOriginalUtc=record.utc;$('captureTime').value=localString(date);
      $('timeHelp').textContent='Exposure midpoint UTC from the selected sensor record, shown in your device time zone. Timing and motion are checked on analysis; clock accuracy is not established by this import.';
      show('Sensor record loaded. Exposure timing and motion will be checked before processing.');
    }
  }catch(error){$('gravityRecord').value='';show(error.message,true)}
  ready();
});
$('captureTime').addEventListener('input',ready);
$('drop').addEventListener('dragover',e=>{e.preventDefault();$('drop').classList.add('dragover')});
$('drop').addEventListener('dragleave',()=>{$('drop').classList.remove('dragover')});
$('drop').addEventListener('drop',e=>{e.preventDefault();$('drop').classList.remove('dragover');upload(e.dataTransfer.files[0])});
$('solve').addEventListener('click',async()=>{
  if(!active)return;
  try{
    $('solve').disabled=true;setStatus('Matching stars',true);show('Detecting stars and matching the catalogue…');
    const gravityFile=$('gravityRecord').files[0];
    const gravityRecord=gravityFile?JSON.parse(await gravityFile.text()):null;
    const response=await fetch('/api/solve',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:active,utc:captureUtc(),zenith_confirmed:$('level').checked,gravity_record:gravityRecord})});
    const r=await response.json();if(!response.ok)throw Error(r.error||'Failed to start analysis.');
    clearInterval(poll);poll=setInterval(checkJob,1200);await checkJob();
  }catch(error){show(error.message,true);setStatus('Try again');ready()}
});
function showAdvice(list){
  const block=$('adviceBlock'),items=$('adviceList');
  items.replaceChildren();
  if(Array.isArray(list)&&list.length){
    for(const item of list){const li=document.createElement('li');li.textContent=item;items.appendChild(li)}
    block.hidden=false;
  }else block.hidden=true;
}
function resultStage(r){
  // Four user-facing outcome states, derived from the saved job.
  if(r.status==='retry')return r.stage==='processing_error'?'processing_error':'stars_not_recognized';
  if(r.status==='sky_only')return 'sky_identified_direction_insufficient';
  if(r.status==='done')return r.result?.stage||r.stage||'preliminary_location';
  return 'working';
}
const STAGE_TEXT={
  stars_not_recognized:'Stars not recognized',
  processing_error:'Could not process the photo',
  sky_identified_direction_insufficient:'Sky identified · direction data insufficient',
  preliminary_location:'Preliminary location',
  located_measured_uncertainty:'Location · measured uncertainty budget',
  working:'Analyzing photo'
};
async function checkJob(){
  if(!active)return;
  try{
    const response=await fetch('/api/job/'+encodeURIComponent(active));
    if(!response.ok)throw Error('Could not access the saved photo.');
    let r=await response.json();
    if(r.status==='done'&&r.result?.orientation_source==='levelled_zenith_attestation'){
      const plate=r.result.plate;
      r={...r,status:'sky_only',message:'An older estimate without measured orientation has been hidden.',result:{plate,star_count:plate.star_count,location:null}};
    }
    const stage=resultStage(r);
    show(r.message,r.status==='retry');
    if(['working','queued'].includes(r.status)){setStatus('Analyzing photo',true);$('solve').disabled=true;return}
    if(['done','sky_only','retry'].includes(r.status))clearInterval(poll);
    if(['done','sky_only'].includes(r.status))drawMatchedStars(r.result.plate,r.metadata);
    if(stage==='sky_identified_direction_insufficient'||r.status==='sky_only'){
      position=null;showCoordinates(false);$('mapHint').hidden=false;$('mapFocus').disabled=true;$('mapCity').disabled=true;updateMap();
      $('lat').textContent='—';$('lon').textContent='—';$('radius').textContent='Unknown';
      setStatus(STAGE_TEXT[stage]);
      $('stars').textContent='Matched '+r.result.star_count+' catalogue stars';
      $('constellations').textContent=(r.result.plate?.constellations||[]).join(' · ')||'No constellation labels available';
      $('accuracy').textContent='The sky was identified, but there is not enough independent camera-up orientation evidence to estimate a location.';
      showAdvice(r.result.advice||['Place the phone on a checked level surface, screen-down, rear camera facing straight up.','Record capture-time gravity with a sensor-logging app and attach the JSON evidence file.']);
    }else if(stage==='located_measured_uncertainty'||stage==='preliminary_location'){
      const s=r.result;setPoint(s);
      const bound=s.assumed_angular_bound_deg;
      $('accuracy').textContent=s.orientation_source==='manual_level_checked'
        ?'The camera was manually levelled, without a measured angular accuracy. Coordinates are preliminary; the true location error is unknown.'
        :(Number.isFinite(bound)?'Assumed angular error: ±'+bound.toFixed(1)+'°. ':'')+
          (Number.isFinite(s.measured_body_tilt_deg)?'Body tilt: '+s.measured_body_tilt_deg.toFixed(1)+'°. ':'')+
          (s.uncorrected_tilt_deg!=null?'Tilt direction is NOT corrected: camera alignment calibration is missing. This tilt alone corresponds to about '+Math.round(s.tilt_displacement_scale_km)+' km. ':'')+
          (s.calibration_kind==='documented_nominal_axes_not_measured_device_calibration'?'Tilt direction corrected using documented Apple axes. Individual lens/sensor calibration remains unverified. ':'')+
          'The circle is illustrative, not a validated accuracy interval.';
      const refinement=s.plate?.full_field_refinement;
      if(refinement?.status==='accepted')$('accuracy').textContent+=' Full-image optical refinement passed its checks; sensor alignment remains approximate.';
      else if(refinement?.status==='not_accepted')$('accuracy').textContent+=' Optical refinement was not accepted; the original star solution was preserved.';
      if(s.atmospheric_refraction_corrected)$('accuracy').textContent+=' Refraction correction uses assumed weather (1010 hPa, 10 °C).';
      if(s.capture_sensor_quality?.status==='declared_capture_window_consistent')$('accuracy').textContent+=' Capture-time sensor samples passed timing and motion checks; sensor bias and calibration accuracy remain unverified.';
      if(s.capture_sensor_quality?.status==='single_sample_attestation_not_exposure_window')$('accuracy').textContent+=' The supplied orientation is a single-sample attestation, without a verified sensor window across the exposure.';
      if(Number.isFinite(s.optics_model_spread_km))$('accuracy').textContent+=` Alternative lens-centre assumptions move the optical axis by about ${s.optics_model_spread_km.toFixed(0)} km. This is model sensitivity, not a measured error or accuracy radius.`;
      if(stage==='located_measured_uncertainty'&&s.error_budget){
        const budget=s.error_budget,parts=(budget.components||[]).map(c=>c.component+' ≈ '+Math.round(c.contribution_m/1000)+' km').join(' · ');
        $('accuracy').textContent+=' Measured error budget: '+parts+'.';
        if(budget.missing_components&&budget.missing_components.length)$('accuracy').textContent+=' Not measured: '+budget.missing_components.join(', ')+'.';
      }
      $('stars').textContent='Matched '+s.star_count+' catalogue stars';
      $('constellations').textContent=(s.plate?.constellations||[]).join(' · ')||'No constellation labels available';
      setStatus(STAGE_TEXT[stage]);
      showAdvice(null);
      if(Number.isFinite(s.inlier_star_count))$('stars').textContent='Matched '+s.inlier_star_count+' verified stars'+(s.rejected_star_count?' · '+s.rejected_star_count+' outliers excluded':'');
    }else if(stage==='stars_not_recognized'||stage==='processing_error'){
      setStatus(STAGE_TEXT[stage]);
      showAdvice(r.advice||['Include a larger patch of open sky.','Keep the phone still during the capture.','Check the capture time in UTC.']);
    }else if(r.status==='retry'){setStatus('More data needed')}
    if(['done','sky_only'].includes(r.status)){$('download').href='/api/report/'+encodeURIComponent(active);$('download').hidden=false}
    ready();
  }catch(error){show('Connection to the local Zenith Fix server was lost. Your original photo is still saved.',true);setStatus('Connection problem')}
}
$('repeat').addEventListener('click',()=>{$('file').click()});
$('reference').addEventListener('click',async()=>{
  try{
    const response=await fetch('/api/reference-sky'),r=await response.json();
    $('referenceResult').textContent=r.error||r.message+' Matched '+r.star_count+' stars. Constellations: '+(r.constellations||[]).join(', ')+'.';
  }catch(error){$('referenceResult').textContent='The reference sky recognition report is currently unavailable.'}
});
$('mapWorld').addEventListener('click',()=>{if(leafletMap)leafletMap.flyTo([15,0],2,{duration:.7});else{offlineView={lon:0,lat:15,zoom:1};drawOffline()}});
$('mapFocus').addEventListener('click',()=>{if(!position)return;if(leafletMap)leafletMap.flyTo([position.latitude,position.longitude],8,{duration:.7});else{offlineView={lon:position.longitude,lat:position.latitude,zoom:8};drawOffline()}});
$('mapCity').addEventListener('click',()=>{if(!position)return;if(leafletMap)leafletMap.flyTo([position.latitude,position.longitude],13,{duration:.7});else{offlineView={lon:position.longitude,lat:position.latitude,zoom:45};drawOffline()}});
$('copyCoords').addEventListener('click',async()=>{
  if(!position)return;
  const value=position.latitude.toFixed(6)+', '+position.longitude.toFixed(6);
  try{await navigator.clipboard.writeText(value);$('copyCoords').textContent='Copied';setTimeout(()=>$('copyCoords').textContent='Copy coordinates',1800)}
  catch(error){window.prompt('Copy these coordinates',value)}
});
fallbackCanvas.addEventListener('pointerdown',e=>{if(fallbackCanvas.hidden)return;offlineDrag=[e.clientX,e.clientY,offlineView.lon,offlineView.lat];fallbackCanvas.setPointerCapture(e.pointerId)});
fallbackCanvas.addEventListener('pointermove',e=>{if(!offlineDrag)return;const w=fallbackCanvas.clientWidth;offlineView.lon=wrap(offlineDrag[2]-(e.clientX-offlineDrag[0])*360/(w*offlineView.zoom));offlineView.lat=Math.max(-80,Math.min(80,offlineDrag[3]+(e.clientY-offlineDrag[1])*360/(w*offlineView.zoom)));drawOffline()});
fallbackCanvas.addEventListener('pointerup',()=>{offlineDrag=null});
fallbackCanvas.addEventListener('wheel',e=>{if(fallbackCanvas.hidden)return;e.preventDefault();offlineView.zoom=Math.max(1,Math.min(60,offlineView.zoom*(e.deltaY>0?.78:1.28)));drawOffline()},{passive:false});
window.addEventListener('resize',drawOffline);
async function restorePhoto(){
  const ident=new URLSearchParams(location.search).get('photo');if(!ident||!/^[a-f0-9]{32}$/i.test(ident))return;
  try{
    const response=await fetch('/api/job/'+encodeURIComponent(ident));if(!response.ok)return;
    const job=await response.json();setJobMetadata(job);
    if(job.status==='done'||job.status==='sky_only'||job.status==='retry')await checkJob();
    if(['working','queued'].includes(job.status)){poll=setInterval(checkJob,1200);await checkJob()}
  }catch(error){show('Could not reopen the saved photo.',true)}
}
function drawMatchedStars(plate,metadata){
  const svg=$('starOverlay');svg.replaceChildren();
  if(!plate?.stars?.length||!metadata?.width||!metadata?.height)return;
  svg.setAttribute('viewBox','0 0 '+metadata.width+' '+metadata.height);
  for(const star of plate.stars){
    if(!Number.isFinite(star.x)||!Number.isFinite(star.y))continue;
    const circle=document.createElementNS('http://www.w3.org/2000/svg','circle');
    circle.setAttribute('cx',star.x);circle.setAttribute('cy',star.y);circle.setAttribute('r',Math.max(8,metadata.width/230));
    circle.setAttribute('class','catalogue-star');
    const title=document.createElementNS('http://www.w3.org/2000/svg','title');title.textContent='HIP '+star.hip+' · '+star.constellation;circle.appendChild(title);svg.appendChild(circle);
  }
  $('overlayControl').hidden=false;svg.toggleAttribute('hidden',!$('toggleStars').checked);
}
$('toggleStars').addEventListener('change',()=>{$('starOverlay').toggleAttribute('hidden',!$('toggleStars').checked)});
async function loadDemoCases(){
  try{
    const response=await fetch('/api/demos');if(!response.ok)return;
    const cases=await response.json();if(!cases.length)return;
    $('demoCases').hidden=false;
    for(const item of cases){
      const button=document.createElement('button');button.className='button secondary';button.type='button';button.textContent=item.title;
      button.addEventListener('click',async()=>{
        try{
          clearInterval(poll);clearResult();$('gravityRecord').value='';
          const response=await fetch('/api/job/'+encodeURIComponent(item.id));if(!response.ok)throw Error('Sample unavailable');
          const job=await response.json();setJobMetadata(job);$('filetitle').textContent=item.title;
          history.replaceState(null,'','?photo='+encodeURIComponent(item.id));await checkJob();
          if(['working','queued'].includes(job.status))poll=setInterval(checkJob,1200);
        }catch(e){show('Could not open this saved example.',true)}
      });
      $('demoButtons').appendChild(button);
    }
  }catch(e){}
}
initMap();restorePhoto();loadDemoCases();

/* Explorer tools: inspection never changes the astronomical solution. */
(function installMapExplorer(){
  const toolbar=document.querySelector('.map-tools');
  const shell=document.querySelector('.map-shell');
  if(!toolbar||!shell)return;
  const gridButton=document.createElement('button');
  gridButton.type='button';gridButton.className='map-tool';
  gridButton.textContent='Coordinate grid';gridButton.setAttribute('aria-pressed','false');
  gridButton.title='Toggle latitude and longitude grid lines';
  toolbar.appendChild(gridButton);
  const inspection=document.createElement('div');
  inspection.className='map-inspection';inspection.hidden=true;
  inspection.setAttribute('role','status');
  inspection.setAttribute('aria-live','polite');
  const inspectionLabel=document.createElement('span');
  const inspectionCopy=document.createElement('button');
  inspectionCopy.type='button';inspectionCopy.className='map-tool';inspectionCopy.textContent='Copy';
  const inspectionClose=document.createElement('button');
  inspectionClose.type='button';inspectionClose.className='map-tool';inspectionClose.textContent='Close';
  inspection.append(inspectionLabel,inspectionCopy,inspectionClose);
  shell.insertAdjacentElement('afterend',inspection);
  let inspected=null,gridLayer=null,gridEnabled=false;
  function showInspected(lat,lon){
    inspected=[Math.max(-90,Math.min(90,lat)),wrap(lon)];
    inspectionLabel.textContent='Map cursor (not the estimated position): '+inspected[0].toFixed(5)+'°, '+inspected[1].toFixed(5)+'°';
    inspection.hidden=false;
  }
  inspectionClose.addEventListener('click',()=>{inspection.hidden=true;inspected=null});
  inspectionCopy.addEventListener('click',async()=>{
    if(!inspected)return;
    const value=inspected.map(n=>n.toFixed(6)).join(', ');
    try{await navigator.clipboard.writeText(value);inspectionCopy.textContent='Copied';setTimeout(()=>inspectionCopy.textContent='Copy',1500)}
    catch(e){window.prompt('Copy map cursor coordinates',value)}
  });
  function renderGrid(){
    if(!leafletMap||typeof L==='undefined')return;
    if(gridLayer){leafletMap.removeLayer(gridLayer);gridLayer=null}
    if(!gridEnabled)return;
    const zoom=leafletMap.getZoom(),step=zoom>=9?1:zoom>=6?5:zoom>=4?15:30;
    const lines=[];
    for(let lat=-90+step;lat<90;lat+=step)lines.push(L.polyline([[lat,-180],[lat,180]],{color:'#8cc8d8',opacity:.28,weight:1,interactive:false}));
    for(let lon=-180;lon<=180;lon+=step)lines.push(L.polyline([[-85,lon],[85,lon]],{color:'#8cc8d8',opacity:.28,weight:1,interactive:false}));
    gridLayer=L.layerGroup(lines).addTo(leafletMap);
  }
  gridButton.addEventListener('click',()=>{
    gridEnabled=!gridEnabled;gridButton.setAttribute('aria-pressed',String(gridEnabled));
    gridButton.textContent=gridEnabled?'Hide grid':'Coordinate grid';
    renderGrid();
    if(!leafletMap)drawOffline();
  });
  if(leafletMap){
    leafletMap.on('click',e=>showInspected(e.latlng.lat,e.latlng.lng));
    leafletMap.on('zoomend',renderGrid);
  }else{
    fallbackCanvas.addEventListener('click',e=>{
      const r=fallbackCanvas.getBoundingClientRect();
      if(!r.width)return;
      const lon=offlineView.lon+(e.clientX-r.left-r.width/2)*360/(r.width*offlineView.zoom);
      const lat=offlineView.lat-(e.clientY-r.top-r.height/2)*360/(r.width*offlineView.zoom);
      showInspected(lat,lon);
    });
  }
})();
