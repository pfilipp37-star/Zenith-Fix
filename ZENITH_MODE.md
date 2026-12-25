# Zenith Fix: камера вверх, без GPS

Запуск: дважды нажать START_ZENITH_FIX.cmd. Адрес на ноутбуке: http://127.0.0.1:8765/.
На iPhone в той же Wi-Fi сети: http://192.168.0.24:8765/ (адрес ноутбука может измениться).

GPS полностью исключён из нового приложения: нет запроса местоположения,
чтения GPS-полей EXIF, передачи исходных координат решателю или кнопки GPS-проверки.
Интерфейс и карта локальные. Оригинал сохраняется без изменения; рабочее изображение
полноразмерное, без EXIF. Превью используется только для показа.

Нужны звёздный снимок, точное время съёмки и известное направление вверх.
Без времени нельзя определить долготу. Произвольный кадр без независимого
направления вертикали даёт направление камеры на небе, но не место на Земле.

## Снимок для первого реального определения

1. Выбрать место с открытым звёздным небом.
2. Проверить горизонтальную опору уровнем iPhone. Учесть выступ камеры:
   корпус не должен качаться или лежать с наклоном.
3. Положить телефон задней камерой 1× строго вверх; установить таймер,
   сохранить неподвижность во время экспозиции.
4. Загрузить оригинальный HEIC/JPEG, проверить время и подтвердить уровень.
5. Сохранить результат до сравнения с независимо известным местом съёмки.
   Для такого сравнения GPS в приложении не нужен.

## Что проверено

На независимом реальном RAW Forrest от 2020-06-19 локальный каталог сопоставил
15 звёзд, определил четыре созвездия. 13 совпадений дополнительно сверены
с ранее имевшимися HIP-метками: медиана расхождения 0,523 пикселя,
максимум 2,447 пикселя. Небесная привязка заняла 15,25 секунды при работающем
обучении. Отчёты: reports/navigation/real_frame_sky_solution.json и
reports/navigation/real_frame_validation.json.

Этот результат подтверждает распознавание неба, а не географическую точность.
У архивного кадра нет независимого замера вертикали; координаты места по нему
не заявляются. Подтверждённых определений на реальном iPhone пока 0:
необходим оригинальный снимок с проверенным горизонтальным положением.

Радиус на карте пока условный: допущения ±1° для уровня, ±2° для совмещения
камеры с корпусом, ±10 секунд для времени. Это сотни километров возможной ошибки,
не измеренная точность и не гарантированный доверительный радиус.
Оптика, стабилизация, рефракция и ошибочное время могут увеличить погрешность.

## Воспроизводимость

Используются замороженные собственные веса шага 46000:
weights/star_detector_best_step46000_test_2a9c693d.pt.
Основное обучение, его лучшие веса и независимый test не меняются.

Установка в существующее CUDA-окружение:
`.venv\Scripts\python.exe -m pip install -r requirements-navigation.txt`.
Проверки: `.venv\Scripts\python.exe -m pytest tests/test_navigation.py -q`.
Численный тест геометрии не является тестом на реальном фото.

Сопоставление звёзд: ESA tetra3, Apache-2.0, лицензия
dependencies/tetra3/LICENSE.txt. Происхождение и исправление совместимости
NumPy 2: dependencies/tetra3_provenance.json, dependencies/tetra3_numpy2_patch.json.
Карта: Natural Earth, public domain; источник в web_navigation/MAP_CREDIT.txt.


## Manual level check (experimental)

When an original image has no valid independent accelerometer tilt measurement,
the operator may check the surface with a real level and place the phone
**screen-down, rear camera facing the sky**. The UI checkbox records this
manual measurement/confirmation. It now permits a *provisional* latitude and
longitude if the star catalogue match succeeds.

This does **not** make an unknown tilt mathematically disappear. The point
assumes the optical axis is vertical. No numeric angle-uncertainty bound is
invented for a manual check: `estimated_radius_m`, `assumed_angular_bound_deg`,
and `geographic_accuracy_m` remain null. Verify a real capture against an
independent reference before claiming location accuracy.

A phone image with a measured tilt over 5 degrees cannot bypass the check by
clicking the checkbox. Archival all-sky images continue to return stars only.
No GPS or original location metadata are used for solving.
