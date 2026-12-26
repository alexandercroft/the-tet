<div align="center">

# The TET

[English](README.md) · **Русский**

**Программа для Mac, которая скачивает видео и фото по ссылке.**

Вставь ссылку на YouTube, Instagram, TikTok, Threads, публичный пост в Telegram или прямую ссылку на файл. The TET сама поймёт, откуда она, и сохранит медиа в папку. Без рекламы и отдельного аккаунта, всё работает на твоём компьютере.

<img src="assets/preview.jpg" alt="Интерфейс The TET" width="840">

</div>

## Что умеет скачивать

| Источник | Что сохраняет | Чем |
|---|---|---|
| **Видео** | YouTube, TikTok, X, Vimeo, Reddit, Facebook, Twitch, Reels и [больше 1000 сайтов](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md) | yt-dlp |
| **Instagram** | Reels, посты, карусели, фото | yt-dlp, запасной путь — gallery-dl |
| **Threads** | Видео и картинки из поста | данные поста, куки Chrome |
| **Telegram** | Видео и фото из **публичных** каналов | веб-версия `t.me` |
| **Файл** | Прямая ссылка: `.mp4`, `.pdf`, `.zip`, `.jpg` и другие | обычная загрузка |

## Быстрый старт

```bash
brew install python ffmpeg
git clone https://github.com/alexandercroft/the-tet.git
cd the-tet
./run.sh
```

Открой **http://127.0.0.1:8900**, вставь ссылку и нажми **EXTRACT**. Первый запуск ставит зависимости и Chromium (около 150 МБ), дальше сервер стартует сразу.

Можно поставить в очередь несколько ссылок. Когда появится **TAPE COMPLETE**, файл уже в папке; **REVEAL IN FINDER** покажет его.

## Командная строка

```bash
source venv/bin/activate
python cli.py "https://www.youtube.com/watch?v=…"   # источник определится сам
python cli.py "https://t.me/channel/123"            # Telegram
python cli.py "<ссылка>" --audio                     # только звук, MP3
python cli.py "<ссылка>" -o ~/Movies                 # другая папка
```

## Настройки

| Переменная | По умолчанию | Что меняет |
|---|---|---|
| `TET_OUTPUT` | `~/Downloads` | папка для файлов |
| `TET_CHROME_PROFILE` | профиль Chrome по умолчанию | откуда читать куки, например `"Profile 1"` |
| `PORT` | `8900` | порт |

## Автообновление yt-dlp

Сайты часто меняются, и устаревший yt-dlp перестаёт с них скачивать. На Mac можно включить ежедневную проверку:

```bash
venv/bin/python update_engine.py --schedule     # каждый день в 06:45
venv/bin/python update_engine.py --unschedule   # выключить
venv/bin/python update_engine.py                # проверить и обновить сейчас
```

- Каждая проверка скачивает с YouTube до 80 МБ, а при выходе новой версии больше: устаревший yt-dlp часто обрывается только после первых 10–30 МБ.
- Новая версия сначала проверяется во временной папке. Если она не работает, остаётся текущая.
- Новая версия ставится через два дня после выхода, а если текущая сломалась, то сразу.
- Если идёт загрузка, обновление переносится на следующий день.
- После обновления придёт уведомление. Если The TET открыта, перезапусти её.

Журнал лежит в `~/Library/Logs/the-tet-update.log`. Держи папку `the-tet` вне «Документов», «Рабочего стола» и «Загрузок»: macOS может закрыть к ним доступ в фоне. Если перенесёшь папку, запусти `--schedule` ещё раз.

## Вход и куки

Программа читает куки из твоего Chrome, если материалу нужен вход. В Instagram куки не отправляются никогда: за автоматические запросы из-под входа площадка может выбросить из аккаунта или ограничить его. Публичные Reels, фото и карусели скачиваются без входа, закрытые посты — нет. Из Telegram скачиваются только публичные каналы.

Видео из Threads берётся в самом крупном размере, который там есть, до 1080p. Если в ответе нет медиа, скачается медиа поста, на который отвечали. Предел размера видео из Threads в байтах задаёт переменная `TET_MAX_BYTES`.

## Если не работает

| Что случилось | Что сделать |
|---|---|
| Не скачивается закрытый пост Instagram | Так и задумано: программа не использует твой аккаунт Instagram. Закрытые посты недоступны |
| Threads пишет «No media found» | Пост закрыт, или в Chrome нет входа в Threads |
| `ffmpeg not found` | `brew install ffmpeg` |
| Не скачивается видео, YouTube отвечает `403 Forbidden` | Устарел yt-dlp: `venv/bin/pip install -U "yt-dlp[default]"`, затем перезапусти программу. Чтобы он обновлялся сам, включи [автообновление](#автообновление-yt-dlp) |

## Частые вопросы

**Как скачать рилс из Instagram без входа?**
Вставь ссылку и нажми EXTRACT. Для публичных Reels вход не нужен.

**Можно ли скачать видео из Telegram?**
Да, из постов публичных каналов. Закрытые каналы не поддерживаются.

**Можно ли сохранить только звук с YouTube?**
Да: `python cli.py "<ссылка>" --audio` сохранит MP3.

**Уходят ли мои ссылки на чужой сервер?**
Своего сервера у программы нет. Она работает на твоём Mac и обращается к сайтам, с которых скачивает.

## Важно

Для личного использования. Соблюдай авторское право и правила площадок. The TET продолжает идею [ReClip](https://github.com/averygan/reclip).

## Другие инструменты автора

- [WASH](https://github.com/alexandercroft/wash/blob/main/README.ru.md) — убирает координаты, метаданные и C2PA из фото и видео на твоём Mac
- [Свой Telegram-бот](https://github.com/alexandercroft/telegram-media-bot/blob/main/README.ru.md) — присылаешь ссылку, получаешь файл или текст
- [SCRIBE](https://github.com/alexandercroft/scribe/blob/main/README.ru.md) — переводит аудио и видео в текст прямо на Mac
- [FFMPEG Converter](https://github.com/alexandercroft/ffmpeg-converter/blob/main/README.ru.md) — конвертирует медиа в MOV, MP3 или WAV
- [SCOUT](https://github.com/alexandercroft/scout/blob/main/README.ru.md) — собирает публичный контент конкурента и делает досье
- [Монтаж видео с нейросетью](https://github.com/alexandercroft/ai-video-editing/blob/main/README.ru.md) — как монтировать видео с Claude Code или Codex

## Автор

**Александр Крофт (Alexander Croft)** — блогер и преподаватель: Reels, личный бренд и нейросети для контента.

[alexandercroft.com](https://alexandercroft.com) · [YouTube](https://www.youtube.com/channel/UCBrvDDFaPYonf-a8apTNDpA) · [Telegram](https://t.me/alexandercroft1) · [Instagram](https://instagram.com/alexandercroft)

## Лицензия

[MIT](LICENSE)
