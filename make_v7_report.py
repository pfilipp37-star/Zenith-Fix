"""Record frozen v7 measurements; never use test results for selection."""
import hashlib
import json
from pathlib import Path
from zenith.autotrain import update_selection, export_best

ROOT=Path(__file__).resolve().parent
REPORT=ROOT/'reports/fix_v7'


def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))


def main():
    validation=load(REPORT/'validation_routed_step1200.json')
    test=load(REPORT/'independent_test_step1200.json')
    before=load(ROOT/'reports/multicam_v6/validation_before.json')
    before_test=load(ROOT/'reports/stability_v5/independent_test.json')
    selection={'best_score':None}
    update_selection(selection,validation,0,0)
    weights=ROOT/'weights/star_detector_raw_expert_v7.pt'
    export_best(ROOT/'runs/fix_v7/pilot_step1200.pt',weights,selection['validation'],
                fallback_checkpoint=ROOT/'weights/star_detector_stable_v5.pt')
    summary={'validation_before':before,'validation_after':validation,'test_before':before_test,'test_after':test,
             'weights':str(weights),'sha256':hashlib.sha256(weights.read_bytes()).hexdigest(),
             'selection_uses_test':False,'routing':'RAW suffix only; frozen own reference branch for FITS/standard images',
             'trained_expert_steps':1200,'runtime':load(ROOT/'runs/fix_v7/runtime.json'),
             'full_image_precision':None,'geographic_accuracy_m':None,
             'confounding':'Controller policy, LR, preservation strength and augmentation changed together; isolated causal attribution of quality gain unavailable.'}
    (REPORT/'comparison.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    (ROOT/'FIX_TRAINING_V7.md').write_text('''# Исправление застоя обучения — v7

## Подтверждённая причина

В v6 контроллер откатывал веса и состояние оптимизатора к принятой модели при любом промежуточном падении validation, в том числе на одну звезду. Каждые 400 шагов снова уменьшался LR. Последнее состояние v6: 185 откатов, LR=1e-8, эпоха 9/70, шаг 76500. Движение по данным продолжалось, но большая часть адаптации к новым камерам уничтожалась. Старое состояние сохранено в runs/auto/sessions/20261224T210849_575852Z/final_state_before_v7.json. Причина прекращения самого процесса по имеющимся журналам не установлена.

## Изменения

Непрерывная пробная модель и лучшие рабочие веса теперь ведутся отдельно. Промежуточное ухудшение больше не сбрасывает модель, AdamW и scaler. Оно не допускается в рабочие веса. LR начинается с 1e-5; расписание снижает его только после двух полных эпох без улучшения, с нижней границей 1e-7. Старый режим откатов доступен только явно через --rollback-on-validation. Перезапуск создаёт новый сеанс, сохраняя прежний.

Пилот использовал вращения/отражения реальных кадров, но без случайного осветления до четырёх раз и преобразования в серый. Удержание исходной обучающей камеры ослаблено с 1 до 0.1; дополнительное одностороннее удержание старых откликов на новых камерах отключено. Это несколько одновременных изменений: отдельно доказать вклад каждого в прирост качества нельзя.

Одна универсальная новая ветка после 1200 шагов нашла на O'Malley 967/1004 звезды, но на Liverpool потеряла одну звезду и дала 2 FP в отмеченном фоне. Целиком её не приняли.

Поэтому текущий прототип содержит две собственные компактные StarNet: новую для RAW и замороженную принятую v5 для FITS/JPEG/PNG/TIFF. Это явная маршрутизация по расширению формата, без названия станции, местоположения, даты или эталонных координат. Оба набора весов включены в один файл. Выбор формата тестируется отдельно. Новые камеры FITS/обычные фотографии этой заменой не улучшены: для них сохранён предыдущий детектор. Прирост проверен на двух независимых RAW-станциях Nikon D810, не на всех моделях камер.

## Замороженное сравнение на настоящих кадрах

Одинаковые порог 0.5, радиус сопоставления 3px, исходные полноразмерные файлы и эталонные метки. Train/validation/test по локациям не пересекаются; 57 train-фото, 16698 меток. Test не использовался при обучении и выборе снимка весов: проверен один замороженный вариант после validation.

| Кадр | v5 | v7, шаг 1200 | FP в отмеченном фоне, v5 → v7 |
|---|---:|---:|---:|
| Liverpool, validation, FITS | 650/650 | 650/650 | 0 → 0 |
| O'Malley, validation, RAW | 856/1004 | 967/1004 | 0 → 0 |
| Forrest, независимый test, RAW | 670/871 | 815/871 | 0 → 0 |

На O'Malley полнота по известным звёздам выросла с 85.26% до 96.31%, на Forrest — с 76.92% до 93.57%. Это измерение частичной silver-разметки, не точность всей фотографии. Для полноты исторического сравнения: самый ранний прототип на Forrest находил 826/871 с 193 FP в проверенном фоне; v7 находит на 11 звёзд меньше него, но с меньшим числом подтверждённых FP. Этот старый результат записан в историческом отчёте v5.

Важное ограничение: неизвестных кандидатов на O'Malley стало 310108 вместо 222553, на Forrest 313380 вместо 195187. Их нельзя автоматически считать ни настоящими звёздами, ни ошибками. Ноль FP относится только к небольшим отмеченным участкам (на O'Malley в основном за краями оптического неба). Уменьшение ложных срабатываний по всему небу **не доказано**. Для этого нужна исчерпывающая независимая разметка внутри неба с шумом, облаками, треками, бликами и фонарями. Нельзя называть прирост полноты доказанным ростом precision/AP.

Пилот: 1200 шагов за 130.18 секунды, peak PyTorch allocation 2836.28 MiB, CUDA mixed precision, batch 2, тайл 512. Инференс покрывает полные изображения тайлами с перекрытием 128. Исходники и разметка не менялись.

## Файлы и запуск

- Замороженные проверенные веса с обеими ветками: weights/star_detector_raw_expert_v7.pt. Контрольная сумма — reports/fix_v7/comparison.json.
- Лучшие автоматически выбранные веса: weights/star_detector_auto.pt. Их обновляет только validation с запретом потери звёзд/роста подтверждённых FP на любой validation-камере.
- Пилот и состояние оптимизатора: runs/fix_v7/pilot_step1200.pt; журнал: audit/fix_v7_pilot.log.
- Текущий запуск: runs/auto/state.json, status.json и соответствующая папка sessions. Оптимизатор/RNG/scaler/позиция сохраняются каждые 25 шагов. Полные контрольные точки — после эпох; пауза сохраняет текущую позицию.
- Точный активный manifest: manifest.csv или manifest_v6_reviewed.csv. Аннотации: annotations_v6_reviewed/index.json.
- Источники и лицензии новых кадров: MULTICAMERA_TRAINING.md, data/multicam/sources.json. Веса и код не предоставляют новых прав на исходные фотографии.

Двойной щелчок START_TRAINING.cmd открывает прогресс. Для проверки замороженной версии в PowerShell из C:\\Codex\\zenith-fix:

```powershell
.\\.venv\\Scripts\\python.exe -X utf8 -m zenith.evaluate --index annotations_v6_reviewed/index.json --split validation --weights weights/star_detector_raw_expert_v7.pt --allow-prototype --output reports/fix_v7/validation_repeat.json
.\\.venv\\Scripts\\python.exe -X utf8 -m zenith.infer "ПУТЬ_К_ФОТО" --weights weights/star_detector_raw_expert_v7.pt --allow-prototype --output detections.json
```

Окно теперь проверяет существование процесса: старый JSON после остановки больше не выдаётся за продолжающееся обучение. Сворачивание позволяет продолжать, закрытие ставит на паузу с сохранением. По-прежнему не подтверждены работа на телефонах/городских кадрах, полная precision, AP и точность геолокации. Будущее улучшение следующих эпох не гарантировано.
''',encoding='utf-8')
    print(json.dumps({'weights_sha256':summary['sha256'],'validation_matched':validation['matched_stars'],'test_matched':test['matched_stars']}))


if __name__=='__main__':main()
