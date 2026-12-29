# pen-freeze

**RU** · [EN](#english)

Фильтр для видео, который «замораживает» пишущую руку, чтобы по движению ручки нельзя было восстановить, что человек пишет.

> ⚠️ **Ранняя версия.** Код работает от начала до конца, но пороги распознавания письма ещё не настроены на реальных записях. Пока считай это экспериментом, а не готовой защитой.

## Зачем

В конце 2026 года разошлись вирусные ролики: якобы новые ИИ-модели могут прочитать рукописный текст по видео, где видна только рука с ручкой, а сам лист нет. Независимо это пока не подтверждено, но сама идея правдоподобна: похожие атаки по звуку клавиатуры и «письму в воздухе» давно известны. pen-freeze прячет именно движение руки и при этом старается выглядеть естественно, без размытия.

## Как работает

1. [MediaPipe Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) находит руки и их 21 точку.
2. Фильтр считает, что рука **пишет**, если пальцы держат ручку (большой и указательный близко) и кончики пальцев быстро и мелко двигаются относительно запястья. Гистерезис не даёт «мигать».
3. Пока рука пишет, всё, где она побывала, показывается из кадра, снятого **до начала письма**. Края мягко размыты, а этот кусок еле заметно «дышит», чтобы не выглядеть фотографией. Так скрыто и движение руки, и то, как на бумаге постепенно появляется текст.
4. Когда письмо закончилось, живая картинка плавно возвращается.

## Установка

Нужны `uv` и `ffmpeg` (Fedora: `sudo dnf install uv ffmpeg`).

```bash
git clone https://github.com/NekoMancer10/pen-freeze
cd pen-freeze
./setup.sh
```

## Использование

```bash
.venv/bin/python pen_freeze.py input/video.mp4            # -> output/video.frozen.mp4
.venv/bin/python pen_freeze.py input/video.mp4 --debug    # плюс точки руки, grip/speed, контур маски
```

Основные параметры (`--help` покажет все):

| флаг | по умолчанию | что значит |
|---|---|---|
| `--grip` | 0.45 | макс. расстояние большой–указательный (в размерах руки) для хвата ручки |
| `--motion` | 0.15 | мин. скорость кончиков пальцев (размеров руки/сек), считающаяся письмом |
| `--on` / `--off` | 0.15 / 0.8 | сколько секунд письма до заморозки / без письма до разморозки |
| `--margin` | 0.5 | запас маски вокруг руки |
| `--no-breath` | — | отключить «дыхание» замороженной области |

## Ограничения

- Пороги пока подобраны наугад. Используй `--debug` и подстраивай `--grip` и `--motion`.
- **Готовый текст на бумаге становится виден после окончания письма.** Фильтр прячет процесс, а не результат, поэтому лист лучше держать вне кадра.
- Звук ручки по бумаге пока не обрабатывается.
- Только готовые видеофайлы, живой виртуальной камеры пока нет.
- Если камера двигается, возможны «призраки» на краях маски.

## Планы

- [ ] настройка на реальных записях
- [ ] приглушение звука письма
- [ ] живой режим через виртуальную камеру (v4l2loopback)

---

## English

A video filter that **freezes the writing hand** so handwriting can't be reconstructed from pen motion. It aims to look natural instead of blurring.

> ⚠️ **Early version.** It works end to end, but the writing-detection thresholds have not been tuned on real footage yet.

While a hand holds a pen and makes small fast fingertip motions, every area it covers is replaced with a reference frame taken just before writing began. The edges are feathered and the area has a subtle "breathing" drift. This hides both the hand motion and the ink appearing stroke by stroke. When writing stops, the live picture fades back in.

```bash
./setup.sh
.venv/bin/python pen_freeze.py input/video.mp4 [--debug]
```

The finished text on the page is visible after writing ends, so keep the paper out of frame. Pen sound and the live camera mode are not done yet.

License: MIT. The hand model is downloaded from Google's MediaPipe storage (Apache 2.0) and is not included in this repo.
