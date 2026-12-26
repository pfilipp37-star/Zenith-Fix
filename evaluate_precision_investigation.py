"""External evaluation only: read reference EXIF after predictions are saved."""
import json, math, html
from pathlib import Path
from PIL import Image

root = Path(__file__).resolve().parent
ids = ['f85278b9eee34b6792903bb54e306ec7', '51e0d3e3c9914036a910dfab3fed4914']
prediction_files = ['bias_corrected_predictions.json', 'principal_point_predictions.json',
                    'fixed_centre_predictions.json', 'refraction_predictions.json']
# Load frozen outputs BEFORE opening any reference-coordinate metadata.
experiments = {name: json.loads((root/'capture_series'/name).read_text()) for name in prediction_files}
states = {ident: json.loads((root/'navigation_runs'/ident/'status.json').read_text()) for ident in ids}

def distance(a, b):
    lat, lon, rlat, rlon = map(math.radians, [*a, *b])
    h = math.sin((lat-rlat)/2)**2 + math.cos(lat)*math.cos(rlat)*math.sin((lon-rlon)/2)**2
    return 12742*math.asin(math.sqrt(min(1., h)))

report = {'gps_used_for_fit': False, 'reference_used_only_for_external_evaluation': True,
          'reference_quality': 'Original EXIF GPS; not independently surveyed',
          'production_solver_changed': False, 'device_diversity': 'Two images from the same iPhone model and article; not cross-device validation',
          'photos': [], 'deployed_experiments': [],
          'conclusion': 'No stable additional accuracy improvement established. Device-specific optical/IMU alignment, capture-time synchronization and composite-image projection remain unverified.'}
for ident in ids:
    with Image.open(root/'navigation_runs'/ident/'original.jpg') as im:
        gps = im.getexif().get_ifd(34853)
    degrees = lambda v: float(v[0])+float(v[1])/60+float(v[2])/3600
    reference = [degrees(gps[2])*(-1 if gps[1]=='S' else 1), degrees(gps[4])*(-1 if gps[3]=='W' else 1)]
    result = states[ident]['result']
    baseline = [result['latitude'], result['longitude']]
    photo = {'id': ident, 'stars': result['star_count'], 'predicted': baseline, 'reference': reference,
             'baseline_error_km': distance(baseline, reference),
             'leave_one_star_out_max_shift_km': 6371*math.radians(result['star_fit_jackknife_max_deg']),
             'experiments': []}
    for name, rows in experiments.items():
        row = next(r for r in rows if r['id']==ident)
        candidates = row['scenarios'] if name=='refraction_predictions.json' else [row['prediction']]
        evaluated = []
        for candidate in candidates:
            pos = [candidate['latitude'], candidate['longitude']]
            evaluated.append({'predicted': pos, 'error_km': distance(pos, reference)})
        photo['experiments'].append({'file': name, 'candidates': evaluated, 'deployed': False})
    report['photos'].append(photo)
(root/'release/PRECISION_INVESTIGATION.json').write_text(json.dumps(report, indent=2), encoding='utf-8')

table = []
labels = ['Поправка смещения акселерометра', 'Свободный центр объектива', 'Фиксированный центр, FOV и дисторсия', 'Атмосфера: три сценария погоды']
reasons = ['Оценка нестабильна при исключении отдельных кадров.',
           'Неустойчивое направление камеры при проверке на отложенных звёздах.',
           'Нет убедительного улучшения на отложенных звёздах.',
           'Погода при съёмке не измерена; поправка не устраняет основную ошибку.']
for i, label in enumerate(labels):
    values = [' / '.join(f"{v['error_km']:.2f}" for v in p['experiments'][i]['candidates']) for p in report['photos']]
    table.append(f'<tr><td>{label}</td><td>{values[0]} км</td><td>{values[1]} км</td><td>{reasons[i]}</td></tr>')
cards = []
for number, p in enumerate(report['photos'], 1):
    cards.append(f'''<article><h2>Фото {number}: {p['stars']} звезды по каталогу</h2>
<img src="/api/preview/{p['id']}" alt="Реальное исходное фото {number}">
<p>Расчёт: <b>{p['predicted'][0]:.6f}, {p['predicted'][1]:.6f}</b><br>
Эталон из EXIF: {p['reference'][0]:.6f}, {p['reference'][1]:.6f}</p>
<p class="error">Ошибка: {p['baseline_error_km']:.2f} км</p>
<p>Изменение при исключении одной звезды: до {p['leave_one_star_out_max_shift_km']:.2f} км. Это устойчивость подгонки, а не точность места.</p>
<a href="/?photo={p['id']}">Открыть на сайте и карте →</a></article>''')
page = '''<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Zenith Fix — проверка оставшейся ошибки</title><style>
body{background:#091522;color:#eaf3ff;font:17px/1.6 system-ui;margin:0;padding:30px;max-width:1180px;margin:auto}
h1{font-size:30px}a{color:#77e6ce}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:22px}
article{background:#142538;padding:22px;border:1px solid #375167;border-radius:20px}img{width:100%;height:230px;object-fit:contain;background:#091522;border-radius:12px}.error{font-size:27px;color:#ffd095;font-weight:bold}
table{border-collapse:collapse;width:100%;font-size:15px}th,td{text-align:left;padding:12px;border-bottom:1px solid #375167}section{overflow:auto}.note{border-left:4px solid #ffd095;padding:12px 20px;background:#142538}
</style><h1>Zenith Fix: проверка оставшихся 27 км</h1>
<p class="note"><b>Подтверждённого дополнительного улучшения пока нет.</b> Рабочие веса и расчёт сохранены. Поправки, не прошедшие проверку устойчивости, не включены.</p>
<div class="cards">''' + ''.join(cards) + '''</div>
<h2>Что проверено</h2><section><table><thead><tr><th>Вариант</th><th>Фото 1</th><th>Фото 2</th><th>Почему не включён</th></tr></thead><tbody>''' + ''.join(table) + '''</tbody></table></section>
<h2>Что остаётся неизвестным</h2><p>Звёзды определяют положение камеры относительно неба. Для места на Земле нужен ещё точный вектор местной вертикали в координатах именно готового снимка. Здесь используется номинальное соответствие осей Apple, а не измеренная калибровка конкретной камеры и датчика. Ночной режим может дополнительно менять проекцию и ориентацию составного кадра.</p>
<p>Ошибке 27 км соответствует примерно 0,24° по направлению вертикали. Установить единственную причину по двум кадрам нельзя. Проверены датчик, центр объектива и атмосфера; устойчивой поправки пока нет. Известное место не использовалось при подборе параметров.</p>
<p>Для следующего шага нужны оригиналы одной камеры с сохранённым точным UTC и синхронным вектором гравитации: не менее шести разных направлений съёмки с одной неподвижной точки, затем отдельная съёмка для независимой проверки. Калибровка возможна без GPS; эталонное место используется только при оценке ошибки.</p>
<p>Оба кадра — реальные iPhone 16 Pro Max из одной опубликованной серии. Это не проверка разных телефонов. Эталон — GPS в оригинальном EXIF, без независимой геодезической проверки. Клиент и рабочий определитель GPS не используют.</p>
<p><a href="https://github.com/liberfa/erfa/blob/master/src/refco.c">Модель атмосферной рефракции ERFA</a> · <a href="/">Вернуться на сайт</a></p></html>'''
(root/'web_navigation/precision_audit.html').write_text(page, encoding='utf-8')
print(json.dumps(report, indent=2))

# Keep the published report in English.
from render_quality_reports import render_old_audit
render_old_audit()
