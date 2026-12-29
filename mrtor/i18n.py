from functools import lru_cache
import re
from string import Formatter


from .translations import TRANSLATIONS as BASE_LANGUAGES
from .extra_languages import TRANSLATIONS as EXTRA_LANGUAGES

TRANSLATIONS = {**BASE_LANGUAGES, **EXTRA_LANGUAGES}

LANGUAGES = (("ru", "Русский"), ("en", "English"), ("de", "Deutsch"),
             ("es", "Español"), ("tr", "Türkçe"), ("fr", "Français"),
             ("pt-BR", "Português (Brasil)"), ("pl", "Polski"), ("it", "Italiano"))
_language = "ru"
_qt_translator = None


def system_language():
    from PySide6.QtCore import QLocale

    locale = QLocale.system()
    for tag in locale.uiLanguages() or [locale.name()]:
        code = tag.replace("_", "-").split("-")[0].lower()
        if code == "pt":
            return "pt-BR"
        if code in dict(LANGUAGES):
            return code
    return "en"


def language():
    return _language


def set_language(value):
    from PySide6.QtCore import QCoreApplication, QLibraryInfo, QTranslator

    global _language, _qt_translator
    app = QCoreApplication.instance()
    _language = value if value in dict(LANGUAGES) else "en"
    if app is None:
        _qt_translator = None
        return
    if _qt_translator is not None:
        app.removeTranslator(_qt_translator)
        _qt_translator = None
    if _language != "en":
        translator = QTranslator(app)
        if translator.load("qtbase_" + value.replace("-", "_"), QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
            app.installTranslator(translator)
            _qt_translator = translator


def localized(text, code):
    if code == "ru":
        return text
    english = ENGLISH.get(text, text)
    return TRANSLATIONS.get(code, {}).get(english, english)


def tr(text, *values):
    translated = localized(text, _language)
    return translated.format(*values) if values else translated


@lru_cache(maxsize=1)
def _message_patterns():
    patterns = []
    for text in sorted(ENGLISH, key=len, reverse=True):
        if "{0}" in text:
            pattern = "".join(re.escape(literal) + ("(.+?)" if field is not None else "")
                              for literal, field, _, _ in Formatter().parse(text))
            patterns.append((re.compile(pattern, re.DOTALL), text))
    return patterns


def translate_message(message):
    if _language == "ru" or not message:
        return message
    if message in ENGLISH:
        return tr(message)
    for pattern, text in _message_patterns():
        if match := pattern.fullmatch(message):
            return tr(text, *match.groups())
    return message


ENGLISH = {
    "Поисковый запрос перенаправлен на другой сервер": "Search request redirected to another server",
    "Неверный диапазон воспроизведения": "Invalid playback range",
    "Формат": "Format", "Автоматически": "Automatic",
    "Порт в настройках · {0}": "Configured port · {0}", "За сутки": "Today", "За месяц": "This month",
    "Квота учитывает скачивание и отдачу. При достижении лимита очередь ждёт начала новых суток или месяца. Ноль снимает лимит.": "Quotas include downloads and uploads. The queue pauses until the next day or month. Zero disables a limit.",
    "Проверять загрузки в Microsoft Defender": "Scan completed downloads with Microsoft Defender",
    "Трафик за сутки, МиБ (0 — без лимита)": "Daily traffic, MiB (0 = unlimited)",
    "Трафик за месяц, МиБ (0 — без лимита)": "Monthly traffic, MiB (0 = unlimited)",
    "Осталось": "ETA", "Да": "Yes", "Нет": "No",
    "Запущена антивирусная проверка": "Antivirus scan started",
    "Дождитесь антивирусной проверки": "Wait for the antivirus scan",
    "Антивирусная проверка недоступна": "Antivirus scan unavailable",
    "Проверка не пройдена. Откройте журнал Microsoft Defender": "Scan failed or threats detected. Check Microsoft Defender history",
    "Проверка Defender завершена без ошибок": "Defender scan completed without errors",
    "Ошибка антивирусной проверки": "Antivirus scan failed",
    "Источник изменился. Сравните заново": "Source changed. Compare again",
    "Дождитесь завершения операций с файлами": "Wait for file operations to finish",
    "Конфликт имён файлов": "Conflicting file names",
    "Новый файл уже существует или путь небезопасен": "A new file already exists or its path is unsafe",
    "Версия раздачи обновлена": "Torrent updated",
    "Лимит трафика исчерпан. Очередь приостановлена": "Traffic quota reached. Queue paused",
    "Использовано не менее 80% лимита трафика": "At least 80% of your traffic quota has been used",
    "Локальный порт {0} открыт · {1}": "Listening on local port {0} · {1}",
    "Запрошено прослушивание IPv6 · {0}": "IPv6 listening requested · {0}",
    "Входящие соединения за сеанс · {0}": "Incoming connections this session · {0}",
    "Пауза по лимиту трафика · {0}": "Paused by traffic quota · {0}",
    "Доступность из интернета требует проверки из другой сети.": "Internet reachability requires a test from another network.",
    "Последняя ошибка порта": "Last port error",
    "Диагностика подключения": "Connection diagnostics",
    "Изменения раздачи": "Review torrent changes",
    "Добавлено (+), исключено (−), размер изменён (~). Размеры в байтах.": "Added (+), removed (−), resized (~). Sizes in bytes.",
    "Заменить задачу и проверить файлы? Совпадающие части сохранятся. Изменённые данные могут быть перезаписаны. Исключённые файлы останутся на диске.": "Replace the torrent and verify files? Matching pieces will be reused. Changed data may be overwritten. Removed files stay on disk.",
    "Обновить раздачу": "Update torrent",
    "Открыть ссылку из метаданных в браузере?": "Open this metadata link in your browser?",
    "Открыть страницу раздачи": "Open torrent page",
    "По часам компьютера срок действия сертификата ещё не начался. Проверьте дату и часовой пояс, синхронизируйте время Windows и повторите попытку.":
        "According to your computer's clock, the certificate is not valid yet. Check the date and time zone, sync your Windows clock and try again.",
    "Неактуальна": "Outdated",
    "Сравнить с .torrent…": "Compare with .torrent…",
    "Состав раздачи изменился": "Torrent file list changed",
    "Состав раздачи совпадает": "Torrent file list matches",
    "Файлов {0} → {1} · байт {2} → {3}": "Files {0} → {1} · bytes {2} → {3}",
    "Интерпретатор Python": "Python interpreter",
    "Указанный интерпретатор Python недоступен": "The specified Python interpreter is unavailable",
    "Модуль Python плагина недоступен. {0}": "The plugin's Python module is unavailable. {0}",
    "Обычное расписание": "Normal schedule",
    "Дом": "Home",
    "Ночь": "Night",
    "Модем": "Mobile hotspot",
    "Определение сети": "Detecting network",
    "Тип сети неизвестен": "Network type unknown",
    "Раздачи приостановлены сетевым профилем": "Transfers paused by the network profile",
    "Сетевой режим": "Network mode",
    "Сетевые профили": "Network profiles",
    "Пауза на лимитированной сети": "Pause on metered networks",
    "Модем · скачивание": "Mobile hotspot · download",
    "Модем · отдача": "Mobile hotspot · upload",
    "Пауза при VPN": "Pause on VPN",
    "VPN · скачивание": "VPN · download",
    "VPN · отдача": "VPN · upload",
    "Дом использует обычные лимиты, Ночь — альтернативные. Автоматический режим учитывает тип подключения и расписание.": "Home uses normal limits and Night uses alternative limits. Automatic mode follows the connection type and schedule.",
    "Поисковые плагины": "Search plugins",
    "Плагины…": "Plugins…",
    "Python-файл плагина": "Python plugin file",
    "Используйте доверенные Python-плагины. Включённый плагин выполняется с правами вашего пользователя.": "Use Python plugins you trust. An enabled plugin runs with your user permissions.",
    "Укажите существующий Python-файл плагина": "Choose an existing Python plugin file",
    "Добавьте источник Torznab или поисковый плагин.": "Add a Torznab source or search plugin.",
    "Категория поиска": "Search category",
    "Аниме": "Anime",
    "Книги": "Books",
    "Игры": "Games",
    "Фильмы": "Movies",
    "Музыка": "Music",
    "Изображения": "Pictures",
    "Программы": "Software",
    "Сериалы": "TV",
    "Файл поискового плагина недоступен": "Search plugin file is unavailable",
    "Время ожидания поискового плагина истекло": "Search plugin timed out",
    "Не удалось выполнить поисковый плагин": "Could not run the search plugin",
    "Ошибка поискового плагина. {0}": "Search plugin error. {0}",
    "Плагин не вернул корректный .torrent или magnet": "The plugin did not return a valid .torrent or magnet",
    "Импорт из {0}…": "Import from {0}…",
    "Импорт из {0}": "Import from {0}",
    "Закройте исходный клиент. Выберите папку профиля или резервной копии. Новую папку данных укажите только при переносе всех выбранных раздач в один каталог.": "Close the source client. Select its profile or backup folder. Specify a new data folder only if all selected torrents are moving into the same directory.",
    "Папка исходного профиля": "Source profile folder",
    "Новая папка данных": "New data folder",
    "Выберите существующие папки": "Choose existing folders",
    "Контрольные данные для быстрого восстановления: {0} из {1}.": "Fast-resume checkpoints: {0} of {1}.",
    "Импорт профиля уже выполняется": "A profile import is already in progress",
    "Читаю профиль другого клиента…": "Reading the other client's profile…",
    "Не удалось импортировать профиль. {0}": "Could not import the profile. {0}",
    "Файл resume больше 32 МиБ": "Resume file exceeds 32 MiB",
    "Папка из resume недоступна на этой системе. Укажите новую папку данных.": "The saved data folder is unavailable on this system. Select a new data folder.",
    "Хэш .fastresume не совпадает с .torrent": "The .fastresume hash does not match the .torrent",
    "Неподдерживаемая карта частей Transmission": "Unsupported Transmission bitfield",
    "Некорректный файл resume": "Invalid resume file",
    "В выбранной папке нет файлов resume": "The selected folder has no resume files",
    "Позиция видео": "Video position",
    "Громкость": "Volume",
    "Открыть в браузере": "Open in browser",
    "Ошибка воспроизведения. {0}": "Playback error. {0}",
    "Просмотр · {0}": "Preview · {0}",
    "Загрузка видео…": "Loading video…",
    "Воспроизвести": "Play",
    "Пауза": "Pause",
    "Суперсидирование": "Super seeding",
    "Суперсид": "Super seed",
    "Цели раздачи": "Seeding goals",
    "Целевой ратио": "Target ratio",
    "Время раздачи, мин": "Seeding time, min",
    "При достижении цели": "When the goal is reached",
    "Ноль отключает цель. Достаточно ратио или времени. Дополнительные цели задаются в категории и тегах.": "Zero disables a goal. Reaching either the ratio or time is enough. Categories and tags can add their own goals.",
    "Цель раздачи достигнута. Включено суперсидирование": "Seeding goal reached. Super seeding enabled",
    "Цель раздачи достигнута. Раздача на паузе": "Seeding goal reached. Torrent paused",
    "Создать .torrent": "Create .torrent",
    "Выбрать файл…": "Choose file…",
    "Выбрать папку…": "Choose folder…",
    "Один URL на строку": "One URL per line",
    "Размер части": "Piece size",
    "Выравнивать файлы по границе части": "Align files to piece boundaries",
    "Приватная раздача": "Private torrent",
    "Добавить в MrTor и раздавать": "Add to MrTor and seed",
    "Выберите существующий файл или папку": "Choose an existing file or folder",
    "Сохранить .torrent": "Save .torrent",
    "Файлы BitTorrent (*.torrent)": "BitTorrent files (*.torrent)",
    "Создаётся файл .torrent…": "Creating .torrent…",
    "Создан файл .torrent. {0}": ".torrent created. {0}",
    "Не удалось создать .torrent. {0}": "Could not create .torrent. {0}",
    "Файл создан, раздача не добавлена. {0}": "The .torrent was created. Adding it failed. {0}",
    "Создание предыдущего торрента ещё выполняется": "The previous torrent is still being created",
    "Создание торрента отменено": "Torrent creation canceled",
    "Сохраните .torrent за пределами исходной папки или файла": "Save the .torrent outside the source file or folder",
    "Выберите обычный файл для сохранения .torrent": "Choose a regular file for the .torrent",
    "В выбранном источнике нет данных для раздачи": "The selected source contains no torrent data",
    "Недопустимый формат торрента": "Invalid torrent format",
    "Недопустимый URL. {0}": "Invalid URL. {0}",
    "Файл .torrent больше 16 МиБ. Выберите больший размер части.": "The .torrent exceeds 16 MiB. Choose a larger piece size.",
    "IP-фильтр": "IP filter",
    "Список IP eMule / PeerGuardian": "eMule / PeerGuardian IP list",
    "Ручной список IP": "Manually blocked IPs",
    "Укажите отдельные IPv4 или IPv6 через запятую. Удалите адрес из поля, чтобы снять ручной бан.": "Enter individual IPv4 or IPv6 addresses separated by commas. Remove an address to lift its manual ban.",
    "Заблокировать пира…": "Block peer…",
    "Заблокировать IP {0} для всех раздач?": "Block IP {0} for all torrents?",
    "Пир заблокирован. {0}": "Peer blocked. {0}",
    "Некорректный IP-адрес. {0}": "Invalid IP address. {0}",
    "Список IP не содержит диапазонов eMule или PeerGuardian": "The IP list contains no eMule or PeerGuardian ranges",
    "Список IP больше 16 МиБ": "The IP list exceeds 16 MiB",
    "Не удалось загрузить список IP. {0}": "Could not load the IP list. {0}",
    "Шаблон подпапки": "Subfolder template",
    "Шаблон имени файла": "Filename template",
    "Недопустимые данные постобработки": "Invalid post-processing data",
    "Недопустимый путь постобработки. {0}": "Invalid post-processing path. {0}",
    "Некорректный шаблон постобработки. {0}": "Invalid post-processing template. {0}",
    "Нет метаданных для восстановления переименованных файлов": "Metadata is required to restore the renamed files",
    "Файлы конфликтуют после переименования. {0}": "Files conflict after renaming. {0}",
    "Недопустимый индекс переименованного файла": "Invalid renamed file index",
    "Путь для переименования занят. {0}": "Rename destination is occupied. {0}",
    "Ошибка переименования. {0}": "Rename failed. {0}",
    "Файлы переименованы по шаблону": "Files renamed using the template",
    "Докачать из других раздач": "Fill from other torrents",
    "Докачка из других раздач уже выполняется": "A swarm merge is already in progress",
    "Возобновите раздачу и дождитесь её метаданных": "Resume the torrent and wait for its metadata",
    "Докачка из других раздач доступна во время скачивания": "Swarm merging is available while downloading",
    "В других раздачах нет подходящих файлов": "No matching files were found in other torrents",
    "Проверяю совпадающие части других раздач…": "Checking matching pieces in other torrents…",
    "Из других раздач получено частей: {0}": "Pieces recovered from other torrents: {0}",
    "Не удалось докачать из других раздач. {0}": "Could not merge pieces from other torrents. {0}",
    "Поиск торрентов": "Torrent search",
    "Поиск торрентов · MrTor": "Torrent search · MrTor",
    "Источники поиска": "Search sources",
    "Источники поиска…": "Search sources…",
    "Поисковый запрос": "Search query",
    "Название раздачи": "Torrent name",
    "Все источники": "All sources",
    "Искать": "Search",
    "Сиды": "Seeders",
    "Добавить раздачу…": "Add torrent…",
    "Добавьте источник Torznab, чтобы начать поиск.": "Add a Torznab source to start searching.",
    "Поиск раздач…": "Searching for torrents…",
    "Открываю раздачу…": "Opening torrent…",
    "Найдено раздач: {0}": "Torrents found: {0}",
    "Ожидаем источники: {0}": "Sources remaining: {0}",
    "Файл .torrent": ".torrent file",
    "URL Torznab": "Torznab URL",
    "Ключ API": "API key",
    "Источник включён": "Source enabled",
    "Укажите адрес API вашего индексатора Torznab. Ключ требуется, если его запрашивает индексатор.": "Enter the API URL of your Torznab indexer. Supply a key if the indexer requires one.",
    "Укажите URL Torznab без ключа API. Введите ключ в отдельное поле.": "Enter the Torznab URL without the API key. Enter the key in its own field.",
    "Индексатор отклонил запрос. Код {0}.": "The indexer rejected the request. Code {0}.",
    "Индексатор вернул ответ в неподдерживаемом формате.": "The indexer returned an unsupported response format.",
    "Индексатор вернул HTTP {0}.": "The indexer returned HTTP {0}.",
    "Не удалось получить результаты Torznab.": "Could not fetch Torznab results.",
    "Не удалось открыть раздачу из результатов поиска.": "Could not open the torrent from search results.",
    "Источник поиска недоступен.": "The search source is unavailable.",
    "Предварительно выделить место": "Pre-allocate disk space",
    "Предварительно выделять место для новых раздач": "Pre-allocate disk space for new torrents",
    "Проверка свободного места…": "Checking available disk space…",
    "Размер файлов: {0}. Дополнительно: {1}. Свободно: {2}.": "File size: {0}. Additional space required: {1}. Free: {2}.",
    "Из этого места {0} нужно текущим загрузкам.": "Current downloads need {0} of the free space.",
    "Место для magnet-раздач будет проверено после получения метаданных.": "Disk space for magnet torrents will be checked when metadata arrives.",
    "Недостаточно свободного места. Раздачи будут добавлены на паузе.": "Not enough free disk space. Torrents will be added paused.",
    "Недостаточно места в {0}. Нужно {1} байт, доступно {2} байт.": "Not enough space in {0}. Required: {1} bytes. Available: {2} bytes.",
    "Не удалось оценить свободное место. {0}": "Could not check free disk space. {0}",
    "MrTor — BitTorrent-клиент": "MrTor — BitTorrent client", "BitTorrent-клиент": "BitTorrent client",
    "БИБЛИОТЕКА": "LIBRARY", "АВТОМАТИЗАЦИЯ": "AUTOMATION", "Автоматизация": "Automation",
    "Все передачи": "All transfers", "Скачиваются": "Downloading", "Раздаются": "Seeding",
    "Завершённые": "Completed", "Остановленные": "Stopped", "Передачи": "Transfers",
    "Папки наблюдения": "Watched folders", "RSS-ленты": "RSS feeds", "Настройки": "Settings",
    "Настройки · MrTor": "Settings · MrTor", "Общее": "General", "Общие": "General",
    "Добавление раздачи · MrTor": "Add torrent · MrTor", "Категория и теги · MrTor": "Category and tags · MrTor",
    "Magnet-ссылка": "Magnet link", "Добавить .torrent": "Add .torrent", "Добавить .torrent…": "Add .torrent…",
    "Скачивание": "Download", "Отдача": "Upload", "Очередь": "Queue", "Список раздач": "Torrent list",
    "Все категории": "All categories", "Все теги": "All tags", "Без категории": "Uncategorized",
    "Поиск раздач": "Search torrents", "Возобновить": "Resume", "Приостановить": "Pause", "Действия": "Actions",
    "Пока нет раздач": "No torrents yet", "Перетащите .torrent сюда или вставьте magnet-ссылку.": "Drop a .torrent here or paste a magnet link.",
    "Открыть .torrent": "Open .torrent", "Детали раздачи": "Torrent details",
    "Выберите раздачу, чтобы посмотреть её детали.": "Select a torrent to see its details.",
    "Файлы": "Files", "Пиры": "Peers", "Трекеры": "Trackers", "История": "History",
    "Папка": "Folder", "Категория и теги": "Category and tags", "Передано": "Transferred", "Сообщение": "Message",
    "Запуск ядра…": "Starting the engine…", "Обычная скорость": "Normal speed", "Альтернативная скорость": "Alternative speed",
    "Локальная сессия  ·  порт {0}": "Local session  ·  port {0}",
    "Активных загрузок · {0}": "Active downloads · {0}", "Активных раздач · {0}": "Active seeds · {0}",
    "в ожидании": "waiting", "Завершено · {0}": "Completed · {0}",
    "Скачивание · {0}\nОтдача · {1}": "Download · {0}\nUpload · {1}",
    "{0} КиБ/с": "{0} KiB/s", "без лимита": "unlimited", "/с": "/s", "{0}/с": "{0}/s",
    "Ничего не найдено": "No matches", "Измените фильтр или поисковый запрос.": "Change the filter or search query.",
    "↓ {0}   ↑ {1}   ·   Ратио {2}": "↓ {0}   ↑ {1}   ·   Ratio {2}",
    "Загружать": "Download", "Файл": "File", "Размер": "Size", "Скачано": "Downloaded", "Приоритет": "Priority",
    "Адрес": "Address", "Клиент": "Client", "Прогресс": "Progress", "Уровень": "Tier",
    "Ответ получен": "Responded", "Местное время": "Local time", "Событие": "Event",
    "Высокий": "High", "Обычный": "Normal", "Пропуск": "Skip", "Да": "Yes", "Нет": "No", "Ожидание": "Pending",
    "Обычный приоритет": "Normal priority", "Высокий приоритет": "High priority", "Пропустить файл": "Skip file",
    "Перепроверить файлы": "Recheck files", "Поднять в очереди": "Move up in queue", "Опустить в очереди": "Move down in queue",
    "Категория и теги…": "Category and tags…", "Открыть папку": "Open folder", "Копировать magnet": "Copy magnet link",
    "Удалить торрент…": "Remove torrent…", "Удалить торрент": "Remove torrent",
    "Удалить файлы с диска…": "Delete files from disk…", "Удалить файлы с диска": "Delete files from disk",
    "Удалить торрент и файлы…": "Remove torrent and files…", "Удалить торрент и файлы": "Remove torrent and files",
    "Удалить выбранные раздачи из списка? Файлы останутся на диске.": "Remove the selected torrents from the list? Their files will stay on disk.",
    "Удалить файлы выбранных раздач без корзины? Раздачи останутся в списке на паузе.": "Permanently delete the files of the selected torrents? The torrents will stay in the list, paused.",
    "Удалить выбранные раздачи из списка и их файлы с диска без корзины?": "Remove the selected torrents and permanently delete their files?",
    "Выбрано раздач: {0}": "Selected torrents: {0}",
    "Дождитесь удаления файлов": "Wait for file deletion to finish",
    "Уточните расположение файлов после перемещения": "Check the file locations after the move",
    "Для удаления файлов нужны метаданные раздачи": "Torrent metadata is required to delete files",
    "Небезопасный путь для удаления. {0}": "Unsafe path for deletion. {0}",
    "Файлы раздачи удалены": "Torrent files deleted",
    "Файлы раздачи удалены. {0}": "Torrent files deleted. {0}",
    "Раздача и файлы удалены. {0}": "Torrent and files removed. {0}",
    "Не удалось удалить все файлы. {0}": "Could not delete all files. {0}",
    "Не удалось выполнить удаление для «{0}». {1}": "Could not complete the removal for “{0}”. {1}",
    "Управлять лентами…": "Manage feeds…", "Правила загрузки…": "Download rules…", "Опросить сейчас": "Check now",
    "Запрошен опрос RSS-лент": "RSS refresh requested", "По расписанию": "Follow schedule", "Обычные лимиты": "Normal limits",
    "Альтернативные лимиты": "Alternative limits", "Настроить лимиты…": "Configure limits…", "Открыть MrTor": "Open MrTor",
    "Лимит скорости": "Speed limits", "Выход": "Exit", "Magnet-ссылка скопирована": "Magnet link copied",
    "Автозапуск": "Startup", "Сохранение состояния…": "Saving session…",
    "Сохранить": "Save", "Отмена": "Cancel", " КиБ/с": " KiB/s",
    "Предпочитать шифрование": "Prefer encryption", "Только зашифрованные соединения": "Encrypted connections only",
    "Без протокольного шифрования": "Disable protocol encryption", "Все ленты": "All feeds", "Обзор…": "Browse…",
    "Выберите папку": "Choose a folder", "Категория": "Category", "Теги через запятую": "Comma-separated tags",
    "Добавить раздачу": "Add torrent", "Добавить раздачи": "Add torrents", "Выбрано файлов · {0}": "Files selected · {0}",
    "Источник": "Source", "Папка сохранения": "Save folder", "Добавить на паузе": "Add paused", "Добавить": "Add",
    "Источник раздачи": "Torrent source", "Вставьте ссылку, начинающуюся с magnet:?": "Paste a link starting with magnet:?",
    "Папка сохранения по умолчанию": "Default save folder", "Папка завершённых": "Completed downloads folder",
    "Тема оформления": "Appearance", "Язык интерфейса": "Interface language", "Системная": "System", "Светлая": "Light", "Тёмная": "Dark",
    "Сворачивать в трей при закрытии": "Close to system tray", "Запускать при входе в систему": "Start at sign-in",
    "Запускать MrTor при входе в Windows": "Start MrTor at Windows sign-in",
    "Обработчик ссылок Windows": "Windows link handler",
    "Зарегистрировать magnet: и mrtor://": "Register magnet: and mrtor://",
    "Не удалось зарегистрировать MrTor. {0}": "Could not register MrTor. {0}",
    "Выберите MrTor для MAGNET в приложениях по умолчанию Windows.": "Choose MrTor for MAGNET in Windows Default Apps.",
    "Некорректная ссылка magnet: или mrtor://.": "Invalid magnet: or mrtor:// link.",
    "Приоритет раздачи": "Torrent priority", "Низкий": "Low", "Низкий приоритет": "Low priority",
    "Скачивать по порядку": "Download sequentially",
    "Воспроизвести во время скачивания": "Play while downloading",
    "Включить загрузку и воспроизвести": "Enable download and play",
    "Копировать адрес воспроизведения": "Copy playback URL", "Остановить воспроизведение": "Stop playback",
    "Если браузер не воспроизводит файл, скопируйте адрес в меню файла и откройте его в медиаплеере.":
        "If the browser cannot play the file, copy its playback URL from the file menu and open it in a media player.",
    "Для воспроизведения нужны метаданные": "Playback requires torrent metadata",
    "Нет такого файла в раздаче": "File not found in this torrent",
    "Выберите поддерживаемый видео- или аудиофайл": "Choose a supported video or audio file",
    "Раздача приостановлена": "The torrent is paused", "Недопустимый параметр раздачи": "Invalid torrent option",
    "Слушать на IPv6": "Listen on IPv6", "Разрешить IPv6-пиров": "Allow IPv6 peers",
    "Разрешить исходящий uTP": "Allow outgoing uTP",
    "WebUI и API": "WebUI and API", "Включить WebUI и API": "Enable WebUI and API",
    "IP-адрес прослушивания": "Listen IP address", "HTTP-порт": "HTTP port",
    "Разрешённые IP и подсети": "Allowed IPs and subnets", "Имя пользователя": "Username", "Новый пароль": "New password",
    "Для доступа с телефона укажите IP компьютера в локальной сети и разрешите IP телефона или его подсеть. Используйте доверенную сеть, поскольку HTTP передаёт пароль без шифрования.":
        "For phone access, enter the computer's LAN IP and allow the phone's IP or subnet. Use a trusted network because HTTP sends the password without encryption.",
    "Оставьте пустым, чтобы сохранить пароль": "Leave empty to keep the password", "Открыть WebUI": "Open WebUI",
    "Укажите локальный IP-адрес, порт и разрешённые адреса или подсети через запятую.":
        "Enter a local IP address, a port, and comma-separated allowed IPs or subnets.",
    "Укажите имя пользователя без двоеточия.": "Enter a username without a colon.",
    "Задайте пароль для WebUI.": "Set a WebUI password.", "Не удалось открыть WebUI. {0}": "Could not start WebUI. {0}",
    "Статистика": "Statistics", "Статистика · MrTor": "Statistics · MrTor", "За сессию": "This session",
    "За всё время": "All time", "Средняя скорость по дням": "Average speed by day", "Последние 30 дней": "Last 30 days",
    "Дневная статистика появится после записи трафика": "Daily statistics will appear after the first traffic sample",
    "0 Б/с": "0 B/s", "Ратио": "Ratio", "Отдано": "Uploaded",
    "Не удалось проверить автозапуск в Windows.": "Could not check the Windows startup entry.",
    "Windows отключила автозапуск этой записи. Разрешите запуск MrTor в разделе «Параметры → Приложения → Автозагрузка».":
        "Windows disabled this startup entry. Enable MrTor in Settings → Apps → Startup.",
    "Автозапуск для этого пути не зарегистрирован. Включите его и сохраните настройки.":
        "Startup is not registered for this location. Enable it and save the settings.",
    "Входящий порт TCP/UDP": "Incoming TCP/UDP port", "Поиск пиров через DHT": "Discover peers with DHT",
    "Обмен пирами (PEX)": "Peer exchange (PEX)", "Проброс порта через UPnP": "UPnP port mapping",
    "Проброс порта через NAT-PMP": "NAT-PMP port mapping", "Шифрование BitTorrent": "BitTorrent encryption",
    "Активные загрузки": "Active downloads", "Активные раздачи": "Active seeds",
    "Альтернативные лимиты по расписанию": "Schedule alternative limits", "Начало ежедневно": "Daily start",
    "Окончание ежедневно": "Daily end", "Альт. скачивание": "Alt. download", "Альт. отдача": "Alt. upload",
    "Лимит скачивания": "Download limit", "Лимит отдачи": "Upload limit", "Категории": "Categories", "Название": "Name",
    "Папка загрузок": "Downloads folder", "Папки категории имеют приоритет над общими. Нулевой лимит снимает ограничение категории.":
        "Category folders take precedence over defaults. Set a limit to zero to remove the category restriction.",
    "Лимиты тегов": "Tag limits", "Тег": "Tag",
    "Лимит делится между активными раздачами с тегом. Назначить тег можно в карточке раздачи.":
        "The limit is shared among active torrents with this tag. Assign a tag from the torrent details.",
    "Папка с .torrent": "Folder with .torrent files", "Удалять .torrent после добавления": "Delete .torrent after adding",
    "MrTor добавляет .torrent из выбранных папок после окончания копирования файла.":
        "MrTor adds .torrent files from watched folders after they finish copying.",
    "Адрес HTTP(S)": "HTTP(S) URL", "Интервал в минутах": "Interval in minutes", "Опрос включён": "Polling enabled",
    "Добавьте ленту и правило, чтобы включить автоматическую загрузку.": "Add a feed and a rule to enable automatic downloads.",
    "Правила RSS": "RSS rules", "Включить по regex": "Include regex", "Исключить по regex": "Exclude regex", "Лента": "Feed",
    "Правило включено": "Rule enabled", "Применяется первое подходящее правило. Пустой фильтр включения принимает любое название.":
        "The first matching rule applies. An empty include filter matches any title.",
    "Заполните основное поле записи": "Fill in the primary field", "Укажите полный адрес HTTP(S)": "Enter a full HTTP(S) URL",
    "Имя тега не может содержать запятую": "Tag names cannot contain commas", "Такая запись уже существует": "This entry already exists",
    "Проверьте поля": "Check the fields", "Изменить": "Edit", "Удалить": "Remove", "Выше": "Move up", "Ниже": "Move down",
    "Новые раздачи сохраняются в папку по умолчанию, если другой путь не указан при добавлении или в категории.":
        "New torrents use the default save folder unless a different folder is specified when adding them or in their category.",
    "Соединение": "Connection", "Изменение порта может занять несколько секунд.": "Changing the port can take a few seconds.",
    "Очередь и скорость": "Queue and speed", "Ноль снимает лимит. Расписание использует местное время системы.":
        "Zero removes a limit. The schedule uses the system's local time.",
    "Использовать Downloads рядом с MrTor.exe": "Use Downloads next to MrTor.exe",
    "Выберите папку сохранения по умолчанию": "Choose the default save folder",
    "Статус": "Status", "Метаданные": "Metadata", "Проверка": "Checking", "В очереди": "Queued", "Перенос": "Moving",
    "Раздача": "Seeding", "На паузе": "Paused", "Ошибка": "Error", "Б": "B", "КиБ": "KiB", "МиБ": "MiB", "ГиБ": "GiB", "ТиБ": "TiB",
    "Подключено пиров · {0}\nИз них сидов · {1}": "Connected peers · {0}\nSeeds among them · {1}",
    "О проекте": "About", "О проекте · MrTor": "About · MrTor", "Версия {0}": "Version {0}", "Контакт": "Contact",
    "Проверить обновления": "Check for updates",
    "Обновить до {0}": "Update to {0}",
    "Обновление MrTor": "MrTor update",
    "Доступна версия {0}. После загрузки MrTor сохранит состояние раздач и перезапустится.":
        "Version {0} is available. After the download, MrTor will save torrent state and restart.",
    "Скачать и обновить": "Download and update",
    "Релиз на GitHub": "Release on GitHub",
    "Загрузка обновления MrTor…": "Downloading the MrTor update…",
    "Доступна версия MrTor {0}.": "MrTor {0} is available.",
    "Установлена последняя версия.": "The latest version is installed.",
    "Не удалось обновить MrTor. {0}": "Could not update MrTor. {0}",
    "Дождитесь завершения текущей операции с раздачами и нажмите «Обновить» ещё раз.":
        "Wait for the current torrent operation to finish, then click Update again.",
    "Состояние раздач не сохранено полностью. Обновление отложено.":
        "Torrent state could not be fully saved. The update was deferred.",
    "Обновление прервано. {0}": "The update was interrupted. {0}",
    "MrTor обновлён. Состояние раздач восстановлено.": "MrTor was updated. Torrent state was restored.",
    "Адрес обновления не принадлежит GitHub.": "The update address is outside GitHub.",
    "Репозиторий обновлений GitHub не настроен.": "The GitHub update repository is not configured.",
    "В последнем релизе GitHub отсутствует файл сведений об обновлении MrTor.":
        "The latest GitHub release is missing the MrTor update manifest.",
    "GitHub временно ограничил доступ к файлам релиза. Повторите проверку позже.":
        "GitHub temporarily restricted access to release files. Check again later.",
    "Некорректные данные об обновлении MrTor.": "Invalid MrTor update metadata.",
    "Файл сведений об обновлении MrTor слишком велик.": "The MrTor update manifest is too large.",
    "Архив обновления слишком велик.": "The update archive is too large.",
    "Недопустимый путь в архиве обновления.": "Invalid path in the update archive.",
    "В архиве отсутствуют обязательные файлы MrTor Portable.": "The archive is missing required MrTor Portable files.",
    "Размер архива не совпадает с данными релиза.": "The archive size does not match the release metadata.",
    "Контрольная сумма или размер архива обновления не совпали.": "The archive checksum or size did not match.",
    "Проверка запуска новой версии завершилась ошибкой.": "The new version failed its startup check.",
    "Предыдущий процесс MrTor не завершился.": "The previous MrTor process did not exit.",
    "MrTor распространяется под лицензией MIT. Программу можно использовать, изменять и распространять с сохранением уведомления об авторских правах и текста лицензии.":
        "MrTor is distributed under the MIT License. You may use, modify, and redistribute it with the copyright notice and license text intact.",
    "Лицензии сторонних компонентов находятся в папке Licenses сборки.": "Third-party licenses are in the bundle's Licenses folder.",
    "Закрыть": "Close", "Импорт и экспорт": "Import and export", "Экспортировать весь список…": "Export full list…",
    "Импортировать список…": "Import list…", "Экспорт списка раздач": "Export torrent list", "Импорт списка раздач": "Import torrent list",
    "Список MrTor (*.mrtor.json)": "MrTor list (*.mrtor.json)",
    "Экспортировано раздач: {0}": "Torrents exported: {0}", "Импортировано: {0} · Дубликатов: {1} · Ошибок: {2}":
        "Imported: {0} · Duplicates: {1} · Errors: {2}",
    "Новые раздачи добавлены на паузе.": "New torrents were added paused.",
    "Раздача импортирована из списка": "Torrent imported from list", "Файл списка раздач больше 256 МиБ": "The torrent list exceeds 256 MiB",
    "Файл не является поддерживаемым списком раздач MrTor": "This is not a supported MrTor torrent-list file",
    "Хэш раздачи не совпадает с источником": "The torrent hash does not match its source",
    "Данные восстановления несовместимы с раздачей": "The resume data does not match this torrent",
    "Команда автозапуска длиннее 260 символов. Перенесите приложение в папку с более коротким путём.":
        "The startup command exceeds 260 characters. Move the application to a folder with a shorter path.",
    "Автозапуск поддерживается в Windows и Linux": "Startup is supported on Windows and Linux",
    "Папка профиля": "Profile folder", "Запустить в трее": "Start in the system tray", "Файлы .torrent или magnet-ссылки": ".torrent files or magnet links",
    "Профиль занят другим экземпляром приложения": "The profile is in use by another instance", "Запуск MrTor": "Start MrTor",
    "Не удалось открыть профиль. {0}": "Could not open the profile. {0}",
    "Некоторые операции не завершились до выхода. При запуске состояние будет перепроверено.":
        "Some operations did not finish before exit. The session will be checked on startup.",
    "Ошибка обновления состояния. {0}": "Could not update session state. {0}", "Раздача добавлена": "Torrent added",
    "Эта раздача уже в списке": "This torrent is already in the list", "Не удалось добавить {0}. {1}": "Could not add {0}. {1}",
    "Ошибка сохранения при выходе. {0}": "Could not save before exit. {0}",
    "Ошибка восстановления. {0}": "Could not restore the torrent. {0}", "Ошибка восстановления": "Restore error",
    "Не удалось восстановить состояние DHT. {0}": "Could not restore DHT state. {0}",
    "Путь {0} уже используется раздачей «{1}». Выберите другую папку.": "The path {0} is already used by torrent ‘{1}’. Choose another folder.",
    "Данные быстрого восстановления отклонены. {0}": "Fast resume data was rejected. {0}",
    "Нет метаданных для проверки расположения файлов": "No metadata to verify file locations",
    "Файлы находятся в обеих папках или частично отсутствуют": "Files exist in both folders or some files are missing",
    "Проверьте папки после прерванного перемещения. {0}": "Check the folders after the interrupted move. {0}",
    "Вручную": "Manually", "В раздаче отсутствует info hash": "The torrent has no info hash",
    "Раздача добавлена. {0}": "Torrent added. {0}", "Дождитесь перемещения файлов": "Wait for the files to finish moving",
    "Приостановлена": "Paused", "Возвращена в очередь": "Returned to the queue",
    "Раздачу нужно восстановить перед этой операцией": "Restore the torrent before this operation",
    "Запущена перепроверка файлов": "File recheck started", "Загрузка выбранных файлов завершена": "Selected files finished downloading",
    "Ошибка перемещения. {0}": "Could not move the files. {0}", "Не удалось открыть входящий порт. {0}": "Could not open the incoming port. {0}",
    "Сохранение состояния не удалось. {0}": "Could not save torrent state. {0}",
    "Получены метаданные magnet": "Magnet metadata received", "Файлы перемещены в {0}": "Files moved to {0}",
    "Папка {0}": "Folder {0}", "Из папки добавлена раздача {0}": "Added torrent {0} from a watched folder",
    "Папка наблюдения · {0}. {1}": "Watched folder · {0}. {1}", "Из RSS добавлена раздача {0}": "Added torrent {0} from RSS",
    "Не удалось сохранить состояние DHT. {0}": "Could not save DHT state. {0}",
    "Файл .torrent больше 16 МиБ": "The .torrent file exceeds 16 MiB", "Разрешены перенаправления только по HTTP(S)":
        "Only HTTP(S) redirects are allowed", "Укажите адрес HTTP(S)": "Enter an HTTP(S) URL",
    "Ответ превышает допустимый размер": "The response exceeds the size limit", "Превышено время чтения ответа": "Response read timed out",
}
