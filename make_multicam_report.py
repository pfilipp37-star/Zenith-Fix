"""Freeze measured pilot results and update inventory without modifying labels."""
import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / 'reports/multicam_v6'


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def main():
    index = load(ROOT / 'annotations_v6_reviewed/index.json')
    with (ROOT / 'manifest_v6_reviewed.csv').open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        fields, records = reader.fieldnames, list(reader)
    by_hash = {r['sha256']: r for r in records}
    train_photos = train_labels = 0
    cameras = {}
    for row in index:
        a = load(ROOT / 'annotations_v6_reviewed' / row['annotation'])
        record = by_hash[row['sha256']]
        record.update(split=row['split'], annotation='annotations_v6_reviewed/' + row['annotation'],
                      active_annotation_index='annotations_v6_reviewed/index.json',
                      active_star_labels=len(a.get('stars', [])), label_quality=a['label_quality'],
                      stars_status='catalogue_silver_labels' if a.get('stars') else 'no_confirmed_positive_labels')
        if row['split'] == 'train' and a.get('training_authorized') and a.get('stars'):
            record.update(eligible_for_training='yes_sparse_catalogue_labels_only', exclusion_reason='')
            train_photos += 1
            train_labels += len(a['stars'])
            camera = cameras.setdefault(row['location_id'], {'photos': 0, 'stars': 0, 'camera': a.get('camera', 'source metadata')})
            camera['photos'] += 1
            camera['stars'] += len(a['stars'])
        elif row['split'] in {'validation', 'test'}:
            record.update(eligible_for_training='no_heldout', exclusion_reason='held_out_' + row['split'])
        else:
            record.update(eligible_for_training='no_verified_supervision', exclusion_reason='no_usable_star_labels')
    with (ROOT / 'manifest_v6_reviewed.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)
    # Historical inventories remain available under manifest_v3.csv / manifest_v6.csv.
    shutil.copyfile(ROOT / 'manifest_v6_reviewed.csv', ROOT / 'manifest.csv')
    experiments = []
    for name in ['validation_before', 'validation_step600', 'validation_reviewed_step800', 'validation_reviewed_step2400']:
        r = load(REPORT / (name + '.json'))
        experiments.append({'name': name, 'matched': r['matched_stars'], 'labels': r['labelled_stars'],
                            'background_fp': sum(x['verified_background_false_positives'] for x in r['images']),
                            'unknown': sum(x['unreviewed_predictions_ignored'] for x in r['images']),
                            'images': r['images']})
    state = load(ROOT / 'runs/auto/state.json')
    guarded = Path(state['session']) / 'validation_epoch_000_step_0002800.json'
    if guarded.exists():
        r = load(guarded)
        experiments.append({'name': 'guarded_step2800', 'matched': r['matched_stars'], 'labels': r['labelled_stars'],
                            'background_fp': sum(x['verified_background_false_positives'] for x in r['images']),
                            'unknown': sum(x['unreviewed_predictions_ignored'] for x in r['images']), 'images': r['images']})
        shutil.copyfile(guarded, REPORT / 'validation_guarded_step2800.json')
        candidate = ROOT / 'weights/star_detector_multicam_v6_step2800.pt'
        if not candidate.exists():
            import torch
            from zenith.autotrain import export_best, update_selection
            accepted = Path(state['session']) / 'accepted_checkpoint.pt'
            c = torch.load(accepted, map_location='cpu', weights_only=True)
            if c['step'] == 2800:
                frozen = REPORT / 'accepted_step2800.pt'
                torch.save(c, frozen)
                comparison_state = {'best_score': None}
                update_selection(comparison_state, r, 0, 0)
                export_best(frozen, candidate, comparison_state['validation'])
    guarded3200 = Path(state['session']) / 'validation_epoch_000_step_0003200.json'
    if guarded3200.exists():
        r = load(guarded3200)
        experiments.append({'name': 'guarded_step3200_rejected', 'matched': r['matched_stars'], 'labels': r['labelled_stars'],
                            'background_fp': sum(x['verified_background_false_positives'] for x in r['images']),
                            'unknown': sum(x['unreviewed_predictions_ignored'] for x in r['images']), 'images': r['images']})
        shutil.copyfile(guarded3200, REPORT / 'validation_guarded_step3200.json')
    out = {'created_utc': datetime.now(timezone.utc).isoformat(), 'training_photos': train_photos,
           'training_star_labels': train_labels, 'training_locations': cameras,
           'background_review': load(ROOT / 'audit/multicam/sky_background_reviewed.json'),
           'experiments': experiments,
           'baseline_sha256': hashlib.sha256((ROOT / 'weights/star_detector_stable_v5.pt').read_bytes()).hexdigest(),
           'pilot_improvement_confirmed': False, 'full_image_precision': None, 'geolocation_accuracy_m': None,
           'active_manifest': 'manifest_v6_reviewed.csv', 'test_used_for_selection': False}
    (REPORT / 'comparison.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    table = []
    for r in experiments:
        old, new = r['images']
        table.append(f"| {r['name']} | {old['matched_stars']}/650 | {new['matched_stars']}/1004 | {r['background_fp']} | {r['unknown']:,} |")
    text = '''# Реальные фотографии разных камер — v6

В обучение добавлены восемь оригинальных кадров: два Nikon D810 со станции DFN Hughes, четыре цветных FITS ZWO ASI294MC Pro обсерватории MMT, два монохромных FITS MASCOT обсерватории Paranal. Вместе с исходными 49 кадрами ZRO это **57 фотографий, четыре камеры, 16 698 звёздных меток**. Метки получены астрометрическим сопоставлением с каталогом, это предварительная silver-разметка, а не исчерпывающая ручная истина.

Новый отдельный кадр Nikon D810 со станции O'Malley содержит 1004 звёздные метки и используется только для validation. Старый Liverpool (650 меток) сохранён. Forrest остаётся test и не участвует в подборе параметров. Два новых кадра исключены из-за недостаточной точности калибровки. Независимость обеспечена разделением по камерам-станциям/локациям; повторные кадры одной станции не пересекают split. Две validation-фотографии недостаточны для оценки всех камер.

## Оригиналы, источники и права

- DFN: https://zenodo.org/records/5763497 — локальные полноразмерные NEF 7380×4928 из исходного архива, CC-BY-4.0, Desert Fireball Network; атрибуция сохранена в метаданных.
- MMT: https://skycam.mmto.arizona.edu/skycam/archive/2026-09-12/ — нативные FITS 1422×1411, три одновременных цветовых канала одной экспозиции 20 секунд. Сохранены также исходные .bz2. Явная лицензия в архиве не найдена: права на коммерческое применение/распространение не подтверждены.
- ESO: https://dataportal.eso.org/dataPortal/file/MASCOT.2026-09-12T07:00:39.004 и соответствующий файл 04:02:30.002 — нативные FITS 580×512, 90 секунд. Сохранены .Z. Это публичные научные архивные данные ESO; не приписывается лицензия CC из политики иллюстраций ESO, требуется указание источника, условия дальнейшего использования необходимо уточнить.

Подробные URL, локальный SHA-256, HTTP-заголовки, модель камеры, дата, место, калибровка и причины исключения: `data/multicam/sources.json`, `data/multicam/labels/*/result.json`, `reports/multicam_v6/import_audit.json`. SHA-256 измерен локально; издательские контрольные суммы для новых FITS не были опубликованы/проверены. MMT DATE-OBS содержит местное время MST: при разметке добавлены 7 часов до UTC. Исходники не уменьшались и не перезаписывались; картинки в audit предназначены для проверки, не заменяют оригиналы.

## Проверенный фон и помехи

Участки за консервативной границей оптики проверены на нативных изображениях. Дополнительно визуально проверен 31 участок неба на обучающих кадрах: 20 224 пикселя фона. Неуверенный участок MMT исключён. На MASCOT замаскированы текст телеметрии и яркие неопознанные треки; самолётами/спутниками они без доказательств не названы. Остальные облака, шум, самолёты, спутники и фонари без независимой проверки остаются unreviewed. Неразмеченные пиксели имеют mask=0 и не становятся отрицательными примерами. Исчерпывающей разметки помех пока нет.

## Измеренные пробы

Одинаковые порог 0.5 и радиус сопоставления 3 пикселя, одинаковая validation-разметка. Всего проверено 1654 известных звезды и 1 099 776 пикселей отмеченного фона. Последняя колонка не является числом ошибок.

| Проба | Liverpool | O'Malley | FP в проверенном фоне | Без эталона |
|---|---:|---:|---:|---:|
''' + '\n'.join(table) + '''

**Первые пробы на новых данных ухудшили полноту O'Malley. Улучшение ещё не подтверждено.** После отклонения ухудшившихся весов и уменьшения LR до 5e-7 проба на шаге 2800 сохранила исходную полноту: 650/650 + 856/1004, 0 ошибок в проверенном фоне. Она принята для продолжения, но не объявлена лучше исходной. Сохранённая исходная модель на расширенной validation: 1506/1654 звезды, 0 ошибок в проверенном фоне. Худшие пробы не заменяют лучшие рабочие веса. Для всех строк полная precision, AP и точность геолокации неизвестны. Ноль FP относится только к отмеченным участкам, большинство которых находятся за пределами оптического неба; он не доказывает отсутствие ложных звёзд в самом небе. Сотни тысяч кандидатов без меток требуют дополнительной проверки.

Пилот с дополнительной разметкой фона: 800 шагов за 93.44 секунды, пиковая память PyTorch 2837.28 MiB. Продолжение 800→2400: 1600 шагов за 163.60 секунды, пик 2838.21 MiB. Это измерения коротких запусков, время полной эпохи может отличаться. CUDA, mixed precision, batch 2, тайл 512; полноразмерный инференс с перекрытием 128 покрывает каждый пиксель. VRAM процесса по nvidia-smi и пиковое выделение PyTorch различаются по определению.

## Продолжение и проверка

Запуск — `START_TRAINING.cmd` в папке проекта или zenih. Окно показывает эпоху, шаги, loss, загрузку/память GPU, время, сохранённый результат и последнюю пробу. Максимум сейчас 70 эпох, автоостановка выключена. Закрытие окна ставит обучение на паузу с сохранением, сворачивание позволяет продолжать.

Контроллер `zenith.autotrain` по умолчанию использует `annotations_v6_reviewed/index.json`. Балансируются камеры и классы, собственные исходные веса используются для удержания известных звёздных откликов. При потере звёзд или росте подтверждённых FP на любой validation-камере обновление отклоняется, восстанавливаются принятые параметры и уменьшается LR. Это защита принятой модели, а не гарантия дальнейшего улучшения. История всех проб сохраняется.

Текущие лучшие веса: `weights/star_detector_auto.pt`. Неизменная исходная модель: `weights/star_detector_stable_v5.pt`. Замороженный кандидат после дообучения на новых камерах: `weights/star_detector_multicam_v6_step2800.pt`; он сохранил исходную полноту, но не улучшил её. Полный соответствующий checkpoint: `reports/multicam_v6/accepted_step2800.pt`. Все новые пробные веса: `runs/multicam_v6/`, `runs/multicam_v6b/`. Полное состояние текущего автоматического обучения, RNG, оптимизатор, scaler и позиция данных: `runs/auto/sessions/<сеанс>/training/last.pt`. Состояние/логи/проверки — в том же сеансе; текущий прогресс — `runs/auto/status.json`. Сохранение не реже каждых 25 шагов. При свободном месте меньше 2 GiB обучение приостанавливается. Версии пакетов зафиксированы в `requirements-lock.txt`.

Из PowerShell в `C:\\Codex\\zenith-fix`:

```powershell
.\\.venv\\Scripts\\python.exe -X utf8 -m zenith.evaluate --index annotations_v6_reviewed/index.json --split validation --weights weights/star_detector_auto.pt --allow-prototype --output reports/multicam_v6/validation_current.json
.\\.venv\\Scripts\\python.exe -X utf8 -m zenith.infer "ПУТЬ_К_РЕАЛЬНОМУ_ФОТО" --weights weights/star_detector_auto.pt --allow-prototype --output detections.json
```

Для воспроизведения исходного сравнения замените веса на `weights/star_detector_stable_v5.pt`. Новый test-запуск выполняется после фиксации модели; его результат не используется для обучения/подбора. Для надёжной оценки нужны дополнительные независимые камеры и исчерпывающе проверенные звёзды/помехи внутри неба. Телефоны и городские снимки в этой новой партии не представлены; обобщение на них не доказано. Достоверная геолокация требует проверенных UTC, ориентации/привязки вертикали, калибровки оптики и независимых эталонных координат; эти результаты относятся к детектору.
'''
    (ROOT / 'MULTICAMERA_TRAINING.md').write_text(text, encoding='utf-8')
    print(json.dumps({k: out[k] for k in ['training_photos', 'training_star_labels', 'pilot_improvement_confirmed']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
