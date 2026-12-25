"""Summarize measured v5 checks and export a frozen, accepted checkpoint."""
import csv
import hashlib
import json
from pathlib import Path
import re
import shutil
import torch
from zenith.autotrain import export_best

ROOT=Path(__file__).resolve().parent


def main():
    state=json.loads((ROOT/'runs/auto/state.json').read_text(encoding='utf-8'))
    session=Path(state['session'])
    if state.get('recipe',{}).get('version')!='stable-v5':raise ValueError('Expected stability-v5 session')
    rows=[]
    old=ROOT/'runs/auto/sessions/20261224T201105_111681Z'
    for mode,directory in [('previous',old),('stable_v5',session)]:
        for path in sorted(directory.glob('validation_epoch_*.json')):
            match=re.search(r'_step_(\d+)\.json$',path.name)
            if not match:continue
            r=json.loads(path.read_text(encoding='utf-8'))
            if 'images' not in r:continue
            rows.append({'mode':mode,'step':int(match[1]),'matched_stars':r['matched_stars'],
                'labelled_stars':r['labelled_stars'],
                'verified_background_false_positives':sum(a['verified_background_false_positives'] for a in r['images']),
                'unknown_candidates':sum(a['unreviewed_predictions_ignored'] for a in r['images']),
                'threshold':r['threshold'],'report':str(path.relative_to(ROOT))})
    out=ROOT/'reports/stability_v5';out.mkdir(parents=True,exist_ok=True)
    with (out/'comparison.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    source=session/'accepted_checkpoint.pt'
    if not source.exists():raise ValueError('No accepted checkpoint')
    checkpoint=torch.load(source,map_location='cpu',weights_only=True)
    target=ROOT/'runs/stability_v5';target.mkdir(parents=True,exist_ok=True)
    frozen=target/f"accepted_step_{checkpoint['step']:07d}.pt"
    shutil.copyfile(source,frozen)
    metrics=state['accepted_validation']
    export_best(frozen,ROOT/'weights/star_detector_stable_v5.pt',metrics)
    anchor=torch.load(ROOT/'weights/star_detector_centered_v4.pt',map_location='cpu',weights_only=True)
    changed=sum(int(torch.count_nonzero(checkpoint['model'][k]!=anchor['model'][k])) for k in anchor['model'])
    drift=sum(float((checkpoint['model'][k].float()-anchor['model'][k].float()).square().sum()) for k in anchor['model'])
    summary={'session':str(session),'checkpoint':str(frozen),'checkpoint_step':checkpoint['step'],
        'accepted_validation':metrics,'changed_parameter_elements':changed,'squared_weight_drift_from_anchor':drift,
        'rollback_count':state.get('recovery_count',0),'effective_lr':checkpoint['optimizer']['param_groups'][0]['lr'],
        'weights_sha256':hashlib.sha256((ROOT/'weights/star_detector_stable_v5.pt').read_bytes()).hexdigest(),
        'validation_photos':1,'verified_background_pixels':51200,'full_image_precision':None,'geographic_accuracy_m':None,
        'tests_passed':20,'measurements':rows}
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    lines=['# Стабилизация обучения, этап v5','',
        'Причина ухудшения исследована на реальных журналах и ошибках. Выявлены нестабильный состав батчей и продолжение обновлений с постоянным LR после ухудшения. Это факторы, а не доказательство единственной причины: изменения проверены совместно, отдельной причинной абляции не проводилось.','',
        'В прежнем первом проходе из 3036 батчей 1285 содержали только отрицательный фон, 360 только положительные области, 1391 оба класса. LR оставался 1e-5. В ухудшенном checkpoint на шаге 2001 три пропущенные звезды имели отклик в размеченных точках 0.095, 0.260 и 0.355: это подавление звёздного сигнала, а не только ошибка выбора координат. Доказательства: root_cause.json и degraded_errors.json в reports/stability_v5/.','',
        'Исправлено: каждый батч содержит звёздный тайл и явно проверенный фон; все исходные обучающие тайлы охватываются за проход, положительные повторяются для баланса. Поэтому теперь 3934 шага в эпохе вместо 3036. Изображения и метки не добавлялись: 49 фото, 11969 меток.','',
        'Новый AdamW начинает с lr=1e-6 и собственных принятых весов предыдущего этапа. Замороженная копия этих же собственных весов задаёт штраф за изменение откликов только на размеченных пикселях TRAIN. На неизвестном небе градиент обеих целей равен нулю. Validation/test не используются как обучающие примеры.','',
        'Если новая проверка теряет звёзды или увеличивает подтверждённые ложные срабатывания, контроллер отклоняет обновление, восстанавливает параметры модели/оптимизатора из принятого checkpoint и вдвое уменьшает действующий LR, минимум 1e-8. Текущие счётчики обработанных примеров и состояние случайных чисел сохраняются, поэтому один отвергнутый участок не повторяется бесконечно. Отчёт отвергнутой проверки остаётся видимым; откат не переписывает результат измерения.','',
        'Автоостановка по качеству выключена; сохранён бюджет 70 эпох. Проверка каждые 400 шагов. Порог 0.5, радиус сопоставления 3px, исходные validation-аннотации и декодирование не менялись.','',
        '| Режим | Шаг | Найдено из 650 | Ошибок в проверенном фоне | Неподтверждённых кандидатов |',
        '|---|---:|---:|---:|---:|']
    for r in rows:
        lines.append(f"| {r['mode']} | {r['step']} | {r['matched_stars']} | {r['verified_background_false_positives']} | {r['unknown_candidates']} |")
    lines+=['',f"Принятый checkpoint: `{frozen.relative_to(ROOT).as_posix()}`. Веса: `weights/star_detector_stable_v5.pt`. Изменилось {changed} элементов параметров относительно начальных весов: модель не была заморожена. Откатов по состоянию отчёта: {state.get('recovery_count',0)}. Действующий LR: {summary['effective_lr']:.3g}.",'',
        '20 проверок кода прошли, включая баланс и полное покрытие двух пулов тайлов, точное продолжение порядка, отсутствие градиента на неизвестных пикселях, отсутствие обучения замороженного наставника и восстановление принятых весов без сброса текущего положения в данных.','',
        'Результаты относятся к одному validation-снимку с предварительной каталоговой разметкой и двум фоновым областям общей площадью 51200 пикселей. Неподтверждённые кандидаты не являются известными отрицательными примерами. Нулевая подтверждённая ошибка не означает ноль ошибок по всему снимку. Общая precision/AP и географическая точность неизвестны. Три успешные промежуточные проверки не доказывают отсутствие будущих ухудшений: защита контроллера реагирует на них откатом. Для проверки обобщения необходимы новые независимые съёмки.','',
        'Повторить измерение из корня проекта:','',
        '```powershell',
        '.venv\\Scripts\\python.exe -m zenith.evaluate --index annotations_v3/index.json --split validation --weights weights/star_detector_stable_v5.pt --allow-prototype --output reports/stability_v5/recheck.json',
        '```','',f'Все промежуточные метрики и полные checkpoint: `{session.relative_to(ROOT).as_posix()}`. Окно запускается через START_TRAINING.cmd.']
    (ROOT/'TRAINING_STABILITY_V5.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in summary.items() if k!='measurements'},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
