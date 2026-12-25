const $=id=>document.getElementById(id);let active=null,activeArchive=false,activeBounded=false,poll=null,world=null,position=null,view={lon:0,lat:0,zoom:1};
const canvas=$('map'),ctx=canvas.getContext('2d');
function show(message,error=false){$('notice').textContent=message;$('notice').classList.toggle('error',error)}
function showCoordinates(visible){$('coordinateValues').hidden=!visible}
function localString(date){const p=x=>String(x).padStart(2,'0');return `${date.getFullYear()}-${p(date.getMonth()+1)}-${p(date.getDate())}T${p(date.getHours())}:${p(date.getMinutes())}:${p(date.getSeconds())}`}
let captureOriginalUtc=null;
function captureUtc(){const value=$('captureTime').value,edited=new Date(value),original=captureOriginalUtc?new Date(captureOriginalUtc):null;return original&&Math.floor(original.getTime()/1000)===Math.floor(edited.getTime()/1000)?original.toISOString():edited.toISOString()}
function ready(){const date=new Date($('captureTime').value);$('solve').disabled=!active||(!activeArchive&&!activeBounded&&!$('level').checked)||!Number.isFinite(date.getTime())}
async function upload(file){if(!file)return;clearInterval(poll);active=null;position=null;drawMap();$('download').hidden=true;$('lat').textContent='—';$('lon').textContent='—';$('radius').textContent='Не оценена';$('mapHint').hidden=false;$('stateBadge').textContent='Загрузка';show('Сохраняем оригинальный снимок…');$('solve').disabled=true;
showCoordinates(false);
try{const form=new FormData();form.append('photo',file);const response=await fetch('/api/photo',{method:'POST',body:form});const job=await response.json();if(!response.ok)throw Error(job.error);captureEvidence(job.metadata,job.utc);active=job.id;activeArchive=job.metadata.archival_allsky===true;$('level').disabled=activeArchive;if(activeArchive)$('level').checked=false;$('filetitle').textContent=file.name;$('photo').src='/api/preview/'+active;$('photoBox').hidden=false;$('dimensions').textContent=`Оригинал: ${job.metadata.width} × ${job.metadata.height}. Для расчёта не уменьшается.`;
const meta=job.metadata;activeBounded=Number.isFinite(meta.zenith_tilt_deg)&&meta.zenith_tilt_deg<=5;if(activeBounded){$('level').checked=false;$('level').disabled=true}if(meta.utc_from_exif){const d=new Date(meta.utc_from_exif);$('captureTime').value=localString(d);$('timeHelp').textContent='Время из файла, показано в часовом поясе этого устройства. Подтверди его.'}else if(meta.datetime_original){$('captureTime').value=meta.datetime_original.replace(/^(\d{4}):(\d{2}):(\d{2}) /,'$1-$2-$3T');$('timeHelp').textContent='В файле нет часового пояса. Подтверди время по часам телефона.'}else{$('captureTime').value='';$('timeHelp').textContent='В файле нет точного времени. Укажи время снимка по часам телефона.'}
$('stateBadge').textContent='Снимок готов';show(activeArchive?'Архивная всенебесная камера: доступно распознавание звёзд без расчёта места. Проверь время.':'Проверь время и подтверди положение камеры.');ready()}catch(e){show(e.message,true);$('stateBadge').textContent='Нужен другой снимок'}}
$('file').onchange=e=>upload(e.target.files[0]);$('camera').onchange=e=>upload(e.target.files[0]);$('level').onchange=ready;$('captureTime').oninput=ready;
$('drop').ondragover=e=>{e.preventDefault()};$('drop').ondrop=e=>{e.preventDefault();upload(e.dataTransfer.files[0])};
$('solve').onclick=async()=>{if(!active)return;try{$('solve').disabled=true;$('stateBadge').classList.add('busy');$('stateBadge').textContent='Сверяем звёзды';show('Находим звёзды и сопоставляем рисунок с каталогом…');const response=await fetch('/api/solve',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:active,utc:captureUtc(),zenith_confirmed:$('level').checked})});const r=await response.json();if(!response.ok)throw Error(r.error);poll=setInterval(checkJob,1200);checkJob()}catch(e){show(e.message,true);$('stateBadge').classList.remove('busy');ready()}};
async function checkJob(){
if(!active)return;
try{
 const response=await fetch('/api/job/'+active);if(!response.ok)throw Error('missing');
 let r=await response.json();
 if(r.status==='done'&&r.result?.orientation_source==='levelled_zenith_attestation'){
   const plate=r.result.plate;r={...r,status:'sky_only',message:'Старый расчёт места скрыт: наклон не измерен.',result:{plate,star_count:plate.star_count,location:null}};
 }
 show(r.message,r.status==='retry');
 if(['working','queued'].includes(r.status)){$('stateBadge').textContent='Обрабатываем снимок';$('stateBadge').classList.add('busy');$('solve').disabled=true;return}
 if(['done','sky_only','retry'].includes(r.status)){clearInterval(poll);$('stateBadge').classList.remove('busy')}
 if(r.status==='sky_only'){
   showCoordinates(false);
   position=null;view={lon:0,lat:0,zoom:1};drawMap();$('lat').textContent='—';$('lon').textContent='—';$('radius').textContent='Не оценена';$('mapHint').hidden=false;
   activeArchive=true;$('level').checked=false;$('level').disabled=true;
   $('stateBadge').textContent='Небо опознано';$('stars').textContent=`С каталогом совпало ${r.result.star_count} звёзд`;
   $('constellations').textContent=r.result.plate.constellations.join(' · ');
   $('accuracy').textContent='Место не вычислено. Для этого нужны независимые данные о направлении камеры вверх во время съёмки.';
 }else if(r.status==='done'){
   showCoordinates(true);const s=r.result;position=s;view={lon:s.longitude,lat:s.latitude,zoom:8};
   $('lat').textContent=s.latitude.toFixed(2)+'°';$('lon').textContent=s.longitude.toFixed(2)+'°';
   $('radius').textContent=s.estimated_radius_m?`≈ ${Math.round(s.estimated_radius_m/1000)} км`:'Не оценена';
   const bound=s.assumed_angular_bound_deg;
   $('accuracy').textContent=(s.orientation_source==='manual_level_checked'?'Положение камеры проверено вручную без измерения угловой ошибки. Место предварительное; радиус точности неизвестен. ':(Number.isFinite(bound)?`Допущение для угловой ошибки ±${bound.toFixed(1)}°. `:'')+(s.measured_body_tilt_deg!=null?`Наклон корпуса около ${s.measured_body_tilt_deg.toFixed(1)}°. `:'')+'Область на карте условная. Реальная точность требует проверки.');
   $('stars').textContent=`С каталогом совпало ${s.star_count} звёзд`;$('constellations').textContent=s.plate.constellations.join(' · ');
   $('stateBadge').textContent='Приблизительное место';$('mapHint').hidden=true;drawMap();
 }else if(r.status==='retry'){$('stateBadge').textContent='Недостаточно данных'}
 if(['done','sky_only'].includes(r.status)){$('download').href='/api/report/'+active;$('download').hidden=false}
 ready();
}catch(e){show('Нет связи с локальным приложением. Исходный снимок сохранён.',true)}
}
$('repeat').onclick=()=>{$('camera').click()};$('reference').onclick=async()=>{try{const r=await(await fetch('/api/reference-sky')).json();$('referenceResult').textContent=r.error||`${r.message} Совпало ${r.star_count} звёзд; созвездия: ${r.constellations.join(', ')}.`}catch(e){$('referenceResult').textContent='Контрольный результат пока недоступен.'}};
function wrap(v){return ((v+180)%360+360)%360-180}function xy(lon,lat,w,h){return [w/2+wrap(lon-view.lon)*w*view.zoom/360,h/2-(lat-view.lat)*w*view.zoom/360]}
function drawMap(){const rect=canvas.getBoundingClientRect(),dpr=devicePixelRatio||1;canvas.width=Math.max(1,rect.width*dpr);canvas.height=Math.max(1,rect.height*dpr);ctx.setTransform(dpr,0,0,dpr,0,0);const w=rect.width,h=rect.height;ctx.clearRect(0,0,w,h);ctx.fillStyle='#0a1a29';ctx.fillRect(0,0,w,h);ctx.strokeStyle='#1a3347';ctx.lineWidth=.6;
const grid=view.zoom<4?30:view.zoom<12?10:2;for(let lat=-90;lat<=90;lat+=grid){const y=xy(view.lon,lat,w,h)[1];ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(w,y);ctx.stroke()}for(let lon=-180;lon<180;lon+=grid){const x=xy(lon,view.lat,w,h)[0];ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,h);ctx.stroke()}
if(world){ctx.fillStyle='#1c3748';ctx.strokeStyle='#3c5a6c';ctx.lineWidth=.65;for(const feature of world.features){const polys=feature.geometry.type==='Polygon'?[feature.geometry.coordinates]:feature.geometry.coordinates;for(const poly of polys){ctx.beginPath();for(const ring of poly){let last=null;for(let i=0;i<ring.length;i++){const p=xy(ring[i][0],ring[i][1],w,h);if(!last||Math.abs(p[0]-last[0])>w*view.zoom/2)ctx.moveTo(...p);else ctx.lineTo(...p);last=p}ctx.closePath()}ctx.fill('evenodd');ctx.stroke()}}}
if(position){const [x,y]=xy(position.longitude,position.latitude,w,h),r=(position.estimated_radius_m||0)/6371000*180/Math.PI;const ry=r*w*view.zoom/360,rx=ry/Math.max(.05,Math.cos(position.latitude*Math.PI/180));ctx.beginPath();ctx.ellipse(x,y,Math.max(1,rx),Math.max(1,ry),0,0,Math.PI*2);ctx.fillStyle='#75e3c220';ctx.fill();ctx.strokeStyle='#75e3c2';ctx.setLineDash([5,4]);ctx.lineWidth=1.5;ctx.stroke();ctx.setLineDash([]);ctx.beginPath();ctx.arc(x,y,5,0,7);ctx.fillStyle='#8cffe0';ctx.fill();ctx.strokeStyle='#081321';ctx.lineWidth=2;ctx.stroke()}}
$('zoomIn').onclick=()=>{view.zoom=Math.min(64,view.zoom*1.6);drawMap()};$('zoomOut').onclick=()=>{view.zoom=Math.max(1,view.zoom/1.6);drawMap()};let drag=null;canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY,view.lon,view.lat];canvas.setPointerCapture(e.pointerId)};canvas.onpointermove=e=>{if(!drag)return;const w=canvas.clientWidth;view.lon=wrap(drag[2]-(e.clientX-drag[0])*360/(w*view.zoom));view.lat=Math.max(-85,Math.min(85,drag[3]+(e.clientY-drag[1])*360/(w*view.zoom)));drawMap()};canvas.onpointerup=()=>drag=null;window.addEventListener('resize',drawMap);fetch('/assets/world.json').then(r=>r.json()).then(r=>{world=r;drawMap()}).catch(drawMap);drawMap();
// Reopen a saved local upload without transmitting or re-uploading its original.
async function restorePhoto(){const ident=new URLSearchParams(location.search).get('photo');if(!ident)return;try{const response=await fetch('/api/job/'+encodeURIComponent(ident));if(!response.ok)return;const job=await response.json();captureEvidence(job.metadata,job.utc);active=job.id;activeBounded=Number.isFinite(job.metadata.zenith_tilt_deg)&&job.metadata.zenith_tilt_deg<=5;activeArchive=job.metadata.archival_allsky===true||job.status==='sky_only';$('level').disabled=activeArchive||activeBounded;$('photo').src='/api/preview/'+active;$('photoBox').hidden=false;$('dimensions').textContent=`Оригинал: ${job.metadata.width} × ${job.metadata.height}. Для расчёта не уменьшается.`;if(job.utc)$('captureTime').value=localString(new Date(job.utc));ready();await checkJob();if(['queued','working'].includes(job.status))poll=setInterval(checkJob,1200)}catch(e){show('Не удалось открыть сохранённый снимок.',true)}}
restorePhoto();

function captureEvidence(meta,utc){
captureOriginalUtc=utc||meta.utc_from_exif||null;
const bounded=Number.isFinite(meta.zenith_tilt_deg)&&meta.zenith_tilt_deg<=5;
const label=$('level').parentElement.querySelector('span');
if(label)label.textContent=bounded?`В файле есть показание наклона: около ${meta.zenith_tilt_deg.toFixed(1)}°. Используем приблизительное направление вверх с запасом ошибки.`:'Я проверил уровень поверхности: телефон лежал экраном вниз, задняя камера смотрела вверх.';
if(utc)$('timeHelp').textContent=`UTC для расчёта: ${utc}. В поле выше время показано в часовом поясе устройства.`;
}
