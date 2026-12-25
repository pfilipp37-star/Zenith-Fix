"""Freeze strict regression results without modifying active training or best weights."""
import csv,hashlib,json,zipfile
from pathlib import Path
from datetime import datetime,timezone
import torch
from zenith.autotrain import update_selection

ROOT=Path(__file__).resolve().parent
REPORT=ROOT/'reports/loss_diagnosis_v9'


def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))


def main():
    result=load(REPORT/'mined_final_evaluation.json')
    assert result['acceptance_gate'] and not result['lost']
    candidate=Path(result['weights']);bundle=torch.load(candidate,map_location='cpu',weights_only=True)
    val=result['validation'];labels=sum(r['labelled_stars'] for r in val);tp=sum(r['matched_stars'] for r in val)
    metrics={'images':val,'labelled_stars':labels,'matched_stars':tp,'recall_on_partial_labels':tp/labels}
    selection={'best_score':None};update_selection(selection,metrics,bundle['epoch'],0)
    bundle['validation']=selection['validation']
    bundle['verification']={'relative_reference':'weights/star_detector_hardnegative_v8_candidate.pt','train_fp_before':14,'train_fp_after':result['train_fp'],
        'lost_reference_train_identities':0,'lost_reference_validation_identities':0,'threshold':.5,'matching_radius_px':3,'test_used':False,
        'limitations':'Two training images and two partially labelled validation images; not full-image precision or a guarantee for other images.'}
    verified=ROOT/'weights/star_detector_replay_v9_verified.pt';torch.save(bundle,verified)
    source=torch.load(ROOT/'weights/star_detector_hardnegative_v8_candidate.pt',map_location='cpu',weights_only=True)['model']
    frozen_equal=all(torch.equal(v,bundle['model'][k]) for k,v in source.items() if not k.startswith(('e.','head.')))
    assert frozen_equal
    state=load(ROOT/'runs/auto/state.json')
    manifest=[];idx=ROOT/'annotations_v9_mined/index.json'
    for r in load(idx):
        a=load(idx.parent/r['annotation']);manifest.append({'image':r['image'],'sha256':r['sha256'],'split':r['split'],
            'annotation':'annotations_v9_mined/'+r['annotation'],'width':a['width'],'height':a['height'],
            'star_labels':len(a['stars']),'training_authorized':a.get('training_authorized',False),
            'reference_star_peaks':len(a.get('reference_star_peaks',[])),'hard_negative_regions':len(a.get('hard_negative_replay_regions',[])),
            'fragile_star_regions':len(a.get('fragile_star_replay_regions',[])),'source':a.get('source','')})
    with (ROOT/'manifest_v9.csv').open('w',encoding='utf-8-sig',newline='') as f:w=csv.DictWriter(f,fieldnames=list(manifest[0]));w.writeheader();w.writerows(manifest)
    summary={'created_utc':datetime.now(timezone.utc).isoformat(),'diagnosis':load(REPORT/'diagnosis.json'),
        'verified_candidate':result,'weights':str(verified),'sha256':hashlib.sha256(verified.read_bytes()).hexdigest(),
        'frozen_encoder_exactly_unchanged':frozen_equal,'main_training':{k:state.get(k) for k in ['stage','epoch','step','trainer_pid','best_step','best_validation']},
        'production_weights_replaced':False,'tests':'39 passed','test_used':False}
    (REPORT/'final_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    (ROOT/'REPLAY_FIX_V9.md').write_text('''# Исправление потери звёзд при дообучении — v9

## Причина, установленная по идентификаторам

В неудачной сфокусированной пробе потеряны не ровно 15 прежних звёзд: потеряны 19 и одновременно найдены 4 новые, итоговое число уменьшилось на 15. Все 19 находились вне повторявшихся тайлов, минимум в 37.52 пикселя от ближайшего из них. Их положительные пиксели не участвовали в этой пробе, хотя общие фильтры сети продолжали меняться. Это забывание исключённой части данных.

У 14 звёзд лучший отклик в радиусе сопоставления упал ниже 0.5. У 5 отклик оставался достаточно высоким, но сдвиг пика/подавление соседних максимумов вывели координату за допуск 3px. Например, HIP90185 сместился на один пиксель: расстояние до метки стало 3.161px. По всем 19 сохранены исходные координаты, HIP, уверенность, новая ближайшая точка и причина: reports/loss_diagnosis_v9/diagnosis.json. Диаграмма: lost_star_diagnosis.png.

## Что исправлено

Тайлы с проверенными помехами теперь добавляются к полному потоку train-тайлов, а не заменяют его. На два обычных батча вставляется один дополнительный: трудная помеха + известная слабая звезда. Сначала повторялись 188 звёзд с исходной уверенностью <0.7 или расстоянием до метки >2.5px; затем выполнен дополнительный повтор оставшейся ошибочной train-метки. Test и validation не используются для формирования этих списков.

Заморожены ранние блоки извлечения признаков. Дообучаются последний блок декодера и выходной слой; побайтовое равенство остальных тензоров исходным весам проверено. Возле ранее найденных известных train-звёзд удерживается исходная форма отклика. Для слабых положительных откликов добавлен нижний запас и отбор самых нарушенных ограничений: редкая звезда больше не растворяется в среднем loss по ярким источникам. Из этой маски исключены известные отрицательные области; обычный loss по неизвестным пикселям остаётся нулевым. Сохранение формы — мягкая регуляризация собственного учителя около известной звезды, не новые отрицательные метки неразмеченного неба.

После первого исправления число train-звёзд снова стало прежним, но строгая проверка выявила обмен: одна исходная звезда исчезла и одна новая появилась. Общий счётчик это скрывал. Оставшаяся HIP40173 имела SNR зелёного канала 10.67 и каталоговую невязку 0.467px, но уверенность сети снизилась с 0.5098 до 0.4571. Приоритетный повтор ошибочных положительных train-примеров устранил этот остаточный случай.

## Измеренный результат исправленной ветки

Сравнение с принятой исходной дополнительной моделью v8 перед неудачным опытом. Порог **0.5** и радиус сопоставления **3px** не менялись. Все исходные фотографии и звёздные метки те же. Проверяются совпавшие идентификаторы в каждом кадре, а не только их количество.

| Набор | До | После |
|---|---:|---:|
| Два train-кадра: найдено из 2792 меток | 2773 | **2773** |
| Потеряно прежних train-идентификаторов | — | **0** |
| Train: FP в отмеченном фоне | 14 | **12** |
| Liverpool validation | 650/650 | **650/650** |
| O'Malley validation | 992/1004 | **992/1004** |
| Потеряно прежних validation-идентификаторов | — | **0** |
| Validation: FP в отмеченном фоне | 0 | **0** |

Все 19 идентификаторов, исчезавших в неудачной пробе, сохранены исправленной веткой относительно исходной принятой модели. Не утверждается, что найдены все 2792 метки или что на любых других снимках никогда не потеряется звезда. Неразмеченные срабатывания по-прежнему не считаются автоматически ошибками.

Это небольшой, но проверенный результат: две подтверждённые ошибки на отмеченных train-участках исчезли без потери исходных train/validation-совпадений. В false_positive_motion_check.json проверено, что это не просто перенесённые за границу маски новые точки: ближайшие оставшиеся соседние срабатывания уже существовали раньше. Полная precision/AP по небу не установлены; эти train-ошибки не являются независимым test-результатом.

## Основное обучение защищено

Основное обучение не останавливали и не перенастраивали, trainer_pid остался 20448. Его текущие лучшие веса сильнее по validation, чем исходная v8 и исправленная экспериментальная ветка. Поэтому weights/star_detector_auto.pt не подменяли. Рабочий процесс продолжает свой прежний сеанс; новые рецепты проверялись отдельно. Test не использовался и в train не добавлялся.

Исправленные веса сохранены отдельно: weights/star_detector_replay_v9_verified.pt. Это проверенный кандидат относительно указанной v8, **не замена текущих лучших автоматических весов**. SHA-256 и состояние основного процесса на момент отчёта — в reports/loss_diagnosis_v9/final_summary.json. Последний полный checkpoint пробы: runs/replay_v9_mined/last.pt. Состояние оптимизатора/RNG/scaler/позиция, промежуточные веса и журналы сохранены.

Данные воспроизводимого дополнительного опыта: annotations_v9_mined/index.json и manifest_v9.csv. Промежуточные версии replay/shape/fragile сохранены отдельно. test/validation-аннотации побайтово совпадают с исходными. Рецепт и точные параметры — runs/replay_v9_mined/config.json. Все **39 тестов прошли**, включая полное покрытие глобальных тайлов, точное продолжение порядка, повтор слабых положительных примеров и маску удержания откликов.

Проверка замороженного кандидата в PowerShell из C:\\Codex\\zenith-fix:

```powershell
.\\.venv\\Scripts\\python.exe -X utf8 -m zenith.evaluate --index annotations_v9_mined/index.json --split validation --weights weights/star_detector_replay_v9_verified.pt --allow-prototype --output reports/loss_diagnosis_v9/validation_repeat.json
```

Для строгой проверки всех старых идентификаторов служит evaluate_replay_v9.py; результаты выбранной версии — mined_final_evaluation.json. Гарантия здесь ограничена проверенными частичными silver-метками двух train- и двух validation-фотографий. Работа на всех камерах/телефонах, полная точность по всем срабатываниям и геолокация этими опытами не установлены.
''',encoding='utf-8')
    files=[]
    for pattern in ['REPLAY_FIX_V9.md','manifest_v9.csv','diagnose_lost_stars.py','evaluate_replay_v9.py','report_replay_v9.py','requirements*.txt','zenith/*.py','tests/*.py','annotations_v9*/*.json','reports/loss_diagnosis_v9/*','weights/star_detector_replay_v9_verified.pt','weights/star_detector_hardnegative_v8_candidate.pt','runs/replay_v9*/last.pt','runs/replay_v9*/*.json','runs/replay_v9*/*.jsonl','audit/replay_v9*.log']:
        files.extend(ROOT.glob(pattern))
    archive=ROOT/'ZenithFix_replay_fix_v9.zip';hashes=[]
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for p in sorted(set(p for p in files if p.is_file())):
            blob=p.read_bytes();name=p.relative_to(ROOT).as_posix();z.writestr(name,blob);hashes.append({'path':name,'sha256':hashlib.sha256(blob).hexdigest(),'bytes':len(blob)})
        z.writestr('CHECKSUMS.json',json.dumps(hashes,indent=2))
    with zipfile.ZipFile(archive) as z:assert z.testzip() is None
    print(json.dumps({'weights':str(verified),'sha256':summary['sha256'],'frozen_encoder_unchanged':frozen_equal,'archive':str(archive),'bytes':archive.stat().st_size,'main_stage':state.get('stage'),'main_step':state.get('step'),'main_pid':state.get('trainer_pid')},ensure_ascii=False))


if __name__=='__main__':main()
