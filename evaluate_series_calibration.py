"""External evaluation of frozen GPS-free series fits, with a reviewable report."""
import json,math,shutil,html,csv
from pathlib import Path
from PIL import Image

root=Path(__file__).resolve().parent
folder=root/'capture_series/search_20261226'
manifest=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
optics=json.loads((root/'capture_series/real_series_optics_predictions.json').read_text())
alignment=json.loads((root/'capture_series/real_series_alignment_predictions.json').read_text())
ids=['f85278b9eee34b6792903bb54e306ec7','51e0d3e3c9914036a910dfab3fed4914']
states={i:json.loads((root/'navigation_runs'/i/'status.json').read_text()) for i in ids}
assert not set(alignment['calibration_photo_sha256']) & set(alignment['heldout_photo_sha256'])
def distance(a,b):
    x,y,z,t=map(math.radians,[*a,*b]);h=math.sin((x-z)/2)**2+math.cos(x)*math.cos(z)*math.sin((y-t)/2)**2
    return 12742*math.asin(math.sqrt(min(1,h)))
rows=[]
# Only now read reference GPS; none is returned to the calibration programs.
for ident in ids:
    with Image.open(root/'navigation_runs'/ident/'original.jpg') as im:g=im.getexif().get_ifd(34853)
    d=lambda v:float(v[0])+float(v[1])/60+float(v[2])/3600
    reference=[d(g[2])*(-1 if g[1]=='S' else 1),d(g[4])*(-1 if g[3]=='W' else 1)]
    baseline=states[ident]['result']
    a=next(r['prediction'] for r in alignment['predictions'] if r['id']==ident)
    o=next(r['prediction'] for r in optics['predictions'] if r['id']==ident)
    rows.append({'id':ident,'stars':baseline['star_count'],'reference':reference,
                 'baseline_prediction':[baseline['latitude'],baseline['longitude']],
                 'baseline_error_km':distance([baseline['latitude'],baseline['longitude']],reference),
                 'experimental_optics_error_km':distance([o['latitude'],o['longitude']],reference),
                 'rejected_alignment_error_km':distance([a['latitude'],a['longitude']],reference)})
unique={r['sha256']:r for r in manifest if r.get('sha256')}
phone=[r for r in unique.values() if r.get('model')=='iPhone 16 Pro Max']
eligible=[r for r in phone if not r['heldout'] and r.get('focal_35mm')==24 and r.get('apple_acceleration_vector')]
report={'source_links':len(manifest),'unique_originals':len(unique),'unique_matching_phone_originals':len(phone),
        'non_control_1x_frames_with_gravity':len(eligible),'experimental_solved_exposures':len(alignment['input_rows']),
        'experimental_digital_zoom_exposures':sum(r['digital_zoom'] for r in alignment['input_rows']),
        'calibration_stars':sum(r['stars'] for r in alignment['input_rows']),
        'gps_used_for_calibration':False,'controls_used_for_fit':False,'deployed':False,
        'quality_rejection':alignment['rejection_reason'],
        'series_residual_rms_deg':alignment['series_residual_rms_deg'],
        'optics_checks':optics['checks'],'photos':rows,
        'conclusion':'Found and fitted an experimental real-photo series, but no usable calibration or improvement established. Both failed candidates remain disabled.',
        'remaining_data_needed':['Same physical phone, same rear 1x lens and unchanged processing',
                                 'At least six distinct roll/tilt directions with synchronized capture-time gravity and exact UTC',
                                 'Independent held-out exposures; no control-image GPS in the fit'],
        'reference_quality':'Original EXIF GPS only, not independently surveyed',
        'sources':list(dict.fromkeys(r['source_page'] for r in manifest))}
(root/'release/REAL_SERIES_CALIBRATION_CHECK.json').write_text(json.dumps(report,indent=2),encoding='utf-8')

assets=root/'web_navigation/calibration_series_images';assets.mkdir(exist_ok=True)
cards=[]
curated=[]
for row in alignment['input_rows']:
    meta=next(r for r in manifest if r.get('sha256')==row['photo_sha256'])
    target=assets/(row['name']+'.jpg')
    shutil.copy2(meta['file'],target)
    import hashlib
    assert hashlib.sha256(target.read_bytes()).hexdigest()==row['photo_sha256']
    gravity=meta['apple_acceleration_vector']
    curated.append({'frame':row['name'],'original_file':meta['file'],'sha256':row['photo_sha256'],
                    'source_original':meta['source_original'],'source_page':meta['source_page'],
                    'model':meta['model'],'focal_mm':meta['focal_mm'],'focal_35mm':meta['focal_35mm'],
                    'utc':meta['utc_from_exif'],'gravity_x':gravity[0],'gravity_y':gravity[1],'gravity_z':gravity[2],
                    'width':meta['width'],'height':meta['height'],'catalogue_matches':row['stars'],
                    'control_frame':False,'calibration_status':'rejected_inconsistent_series',
                    'gps_used_for_fit':False,'license':meta['license']})
    cards.append(f'''<article><img src="/assets/calibration_series_images/{row['name']}.jpg" alt="Оригинал {row['name']}">
<h3>{row['name']}: {row['stars']} звёзд</h3><p>{'Цифровой зум — отдельная конфигурация' if row['digital_zoom'] else 'Основная камера, 1×'}<br>
UTC: {html.escape(meta['utc_from_exif'])}<br>4032 × 3024 · iPhone 16 Pro Max</p>
<details><summary>Источник и SHA-256</summary><p><a href="{html.escape(meta['source_original'])}">Полноразмерный оригинал</a><br><code>{row['photo_sha256']}</code><br>John Velasco / Future. Открытая лицензия не заявлена; локальная проверка.</p></details></article>''')
comparisons=[]
for n,row in enumerate(rows,1):
    comparisons.append(f'''<tr><td><a href="/?photo={row['id']}">Контрольное фото {n}</a></td><td>{row['stars']}</td>
<td>{row['baseline_error_km']:.2f} км</td><td>{row['experimental_optics_error_km']:.2f} км</td><td>{row['rejected_alignment_error_km']:.2f} км</td></tr>''')
page='''<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Zenith Fix — реальная серия для калибровки</title><style>
body{background:#091522;color:#eaf3ff;font:17px/1.6 system-ui;max-width:1180px;padding:28px;margin:auto}h1{font-size:30px}
a{color:#77e6ce}.note{border-left:4px solid #ffc57d;background:#142538;padding:16px 22px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:18px}
article{background:#142538;border:1px solid #375167;border-radius:16px;padding:16px}article p{font-size:14px}img{width:100%;height:220px;object-fit:contain;background:#07101c}code{overflow-wrap:anywhere;font-size:12px}
table{width:100%;border-collapse:collapse;font-size:15px}th,td{text-align:left;padding:13px;border-bottom:1px solid #375167}.scroll{overflow:auto}h2{margin-top:32px}
</style><h1>Реальная серия найдена и проверена</h1>
<p class="note"><b>Пригодная калибровка пока не получена. Ошибка на обоих контрольных фото не уменьшилась.</b> Найденная серия рассчитана без GPS, но не проходит проверку согласованности. Неудачные поправки в рабочий сайт не включены.</p>
<p>Проверено 33 ссылки на исходники из трёх галерей: 27 уникальных файлов, из них 12 оригиналов iPhone 16 Pro Max. После исключения двух контрольных фото остаётся только <b>два кадра 1×</b> с наклоном. Ещё четыре сопоставленных кадра сняты той же физической основной камерой с цифровым зумом; их нельзя без проверки считать эквивалентными 1×.</p>
<h2>Проверка двух отложенных фото</h2><p>Все предсказания сохранены до чтения эталонных координат. Оба контрольных кадра исключены из подбора параметров по SHA-256. Эталон — GPS в оригинальном EXIF, без независимой геодезической проверки.</p>
<div class="scroll"><table><thead><tr><th>Фото</th><th>Звёзды</th><th>Рабочий расчёт</th><th>Пробная оптика</th><th>Пробная общая поправка наклона</th></tr></thead><tbody>''' + ''.join(comparisons) + '''</tbody></table></div>
<h2>Почему серия отклонена</h2><p>После общей поправки среднеквадратичное расхождение направлений вертикали — <b>0,896°</b> при допустимом пределе 0,1° для этой проверки. Геометрия позволяет вычислить матрицу, но сама серия не согласуется с одной постоянной поправкой. Причины могут включать цифровой кроп, стабилизацию, ошибку датчика и несинхронность его показаний. Единственная причина не установлена.</p>
<p>Отдельная калибровка оптики по двум кадрам 1× улучшила ошибку на отложенных звёздах с 131,76 до 104,06 угловой секунды, но направление оптической оси оказалось недостаточно устойчивым при исключении звёзд. На первом контрольном фото результат стал хуже, поэтому профиль тоже не включён.</p>
<p>В код добавлена проверка, которая отклоняет несогласованную серию и не экспортирует её как пригодную калибровку. Рабочие веса и обработка фото сохранены.</p>
<h2>Шесть реальных кадров экспериментальной серии</h2><p>Всего 116 сопоставлений со звёздным каталогом. Это независимые экспозиции, но часть направлений близка, а настройки зума различаются. Файлы ниже сохранены без уменьшения; браузер только ограничивает размер отображения.</p><div class="grid">''' + ''.join(cards) + '''</div>
<h2>Каких данных не хватает</h2><p>Нужна серия одной физической камеры в режиме 1× с неизменной обработкой, минимум шесть разных направлений и поворотов, точное время и синхронный вектор гравитации. Сейчас в найденной подходящей группе таких кадров только два. Чужая камера или другой экземпляр телефона не дают проверенную калибровку этого устройства.</p>
<p><a href="/assets/precision_audit.html">Предыдущая проверка ошибки</a> · <a href="/">Рабочий сайт</a></p></html>'''
assert report['calibration_stars']==116
with (folder/'calibration_manifest.csv').open('w',newline='',encoding='utf-8-sig') as f:
    writer=csv.DictWriter(f,fieldnames=list(curated[0]));writer.writeheader();writer.writerows(curated)
(root/'web_navigation/real_series_calibration.html').write_text(page,encoding='utf-8')
print(json.dumps(report,indent=2))

# Keep the published report in English.
from render_quality_reports import render_series
render_series()
