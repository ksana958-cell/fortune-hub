# Fortune Hub 4.5.7.2 — Medal Guide

[Описание обновления и установка](README-4.5.7.2.md).

# Fortune Hub 4.5.7.1 — Navigation Fix

Актуальное исправление навигации и установка: [README-4.5.7.1.md](README-4.5.7.1.md).

# Fortune Hub 4.5.7 — Harmony & Comfort Update

Актуальная установка, визуальная система и ограничения: [README-4.5.7.md](README-4.5.7.md).

# Fortune Hub 4.5.6 — Character Studio Expanded

Актуальная инструкция, миграция и ограничения: [README-4.5.6.md](README-4.5.6.md).

# Fortune Hub 4.5.5 — Tailor Update

See [release notes and installation](README-4.5.5.md).

# Fortune Hub 4.5.3 — The Adventurer Update

See [release notes and installation](README-4.5.3.md).

# Fortune Hub 4.5.2 — Atelier Update

See [README-4.5.2.md](README-4.5.2.md) for the visual changes, testing and deployment instructions.

# Fortune Hub 4.5.1 — Forge Update

Визуальный патч гардероба и персонажа. См. [README-4.5.1.md](README-4.5.1.md). Все данные, цены и протокол 450 сохранены.

# Fortune Hub 4.5 — Advancement Update

**Current release:** [README-4.5.md](README-4.5.md) · [Test report](RELEASE-4.5-TESTS.md).

# Fortune Hub 4.4.2 — Stability & Harmony

**Current release:** see [README-4.4.2.md](README-4.4.2.md) for installation, migration, restoration, test results and limitations. The sections below document previous releases.

# Fortune Hub 4.4.1 — Compact Navigation

- Четыре основные вкладки: Фортуна, Рейтинг, Достижения, Библиотека.
- Внутри Фортуны — Игры, Аниме, Сериалы. Последняя категория запоминается на устройстве.
- Очереди, настройки и профили Destiny по категориям не меняются. Протокол 440 и схема БД прежние; новых переменных нет.
- Для обновления с 4.4 сделайте резервную копию, замените файлы в GitHub, пересоберите BotHost и переоткройте Mini App. Не удаляйте /app/data.

# Fortune Hub 4.4 — Destiny Update

## Установка на BotHost (с версии 4.3.4)

1. Экспортируйте JSON коллекции из 4.3.4 и скачайте полную резервную копию базы BotHost. Закройте приложение на всех устройствах.
2. Распакуйте этот ZIP. Замените файлы в корне существующего GitHub-репозитория, включая `Dockerfile`, `main.py`, `storage.py`, `index.html`, `app.js`, новые `destiny.py`, `destiny_meta.py`, `destiny.js`, `destiny.css`. Не удаляйте `/app/data`. Сохраните действующие переменные среды, домен, порт 3000 и режим собственного Dockerfile.
3. Пересоберите приложение. Проверьте `/health` (должно быть `ok`), логи HTTP и Telegram, откройте приложение заново. Протокол 440 блокирует запись устаревших клиентов.
4. Старые ручные веса, Компас желаний, история, темы, Steam Watch и Anime Watch остаются. По умолчанию для каждой категории сохранён старый режим. Выберите Destiny AI, чтобы начать обучение.
5. В **Пресеты и фильтры → Метаданные для AI** можно включить дополнительную загрузку недостающих жанров и длительности по уже связанным ID или подтверждённым совпадениям постеров Shikimori. По умолчанию она выключена. Использует существующие настройки каталогов, не требует новых ключей. Это отдельный кеш, не заменяет личные метаданные. Запросы фонового обогащения идут не чаще одного за 15 секунд, при HTTP 429 пауза не менее 5 минут. Реальная работа зависит от доступности и условий каталогов. Если метаданные отсутствуют, заполните их в карточке библиотеки или используйте дуэли.

## Destiny — работа с новым колесом

- **Чистая судьба / Ручные веса / Компас желаний:** сохранённые классические режимы. **Destiny AI:** контекстное взвешенное вращение. **Дуэль судьбы:** от 5 до 30 адаптивных сравнений, с ничьёй и пропуском. **Турнир:** ручная сетка для первых восьми по рейтингу модели. **Тройная фортуна:** до трёх различных вариантов, выбор без возвращения. Вероятности в последнем режиме относятся к первому выбору, после каждого следующего выбора они пересчитываются. Турнир и дуэли не являются случайным определением победителя.
- **Настроить желания:** настроение, текущая сессия, общая длительность, цель, сила предпочтений и доля равномерной случайности. Любой вопрос можно оставить без ограничений. Применение анкеты начинает новый контекст; долгосрочный вкус сохраняется.
- **Пресеты и фильтры:** до 12 пресетов, очередь или личная библиотека, мягкий жанровый приоритет либо строгий фильтр, явный предварительный отбор до 12/24/50/100 записей. Исключения действуют 24 часа, их можно снять. В режиме всей личной библиотеки исключение из очереди дополнительно исключает выбранную карточку на сутки. Вне этого режима физическое удаление из списка заменено снятием флага участия. Вне личной коллекции игры Steam сначала нужно добавить в неё. Завершённые, архивные, удалённые, текущие работы, неплановые Anixart и подтверждённые 100% Steam в кандидаты не входят (как и в 4.3.4).
- **Оценки времени и исключения:** общий прогноз в часах и типичная игровая сессия в минутах. Значение 0 — неизвестно. Для аниме и сериалов используются доступные длительности эпизодов и число серий. Время Steam не выдаётся за прогноз длительности игры. Метаданные неизвестного жанра/времени нейтральны, строгий фильтр исключает неизвестный жанр явно.
- **Вероятности:** список по 40 карточек с поиском, объяснениями вкладов факторов и исходными шансами; итоговые отображаемые проценты округляются методом наибольших остатков. Значения меньше 0,01% обозначаются отдельно. В момент вращения набор и вероятности фиксируются; используется crypto.getRandomValues (53-битное равномерное число, с fallback Math.random только если Web Crypto недоступен). Колесо отрисовывает статичный слой один раз на время анимации.
- **Дневник судьбы:** профиль отдельно для games/anime/series, графики коэффициентов, история последних 30 ответов, изменение ответа дуэли, удаление отдельной записи, отмена последнего, сброс, экспорт JSON. Обучение можно отключить. Журнал ограничен 3000 событиями на категорию (без тихого удаления). Экспорт коллекции не включает профиль Destiny; полный SQLite backup включает его. Импорт JSON профиля в UI пока не предусмотрен.
- **Обратная связь:** принятие, отложить, причина отказа; случайное выпадение само по себе не является сигналом. Отложить/не хочется сейчас не обновляют глобальные веса; сессионный вклад исчезает после нового опроса. Для уточнения постоянного вкуса используй долгосрочные дуэли. В классических режимах обратная связь не обучает Destiny.

## Архитектура модели

`destiny.js` — прозрачная модель попарного выбора с логистической функцией Bradley–Terry, регуляризованным последовательным обновлением весов факторов, обучаемым вкладом произведения и жанра, отдельным сессионным остатком. Выбор пар приближённо максимизирует информативность (близкие оценки, малоизученные элементы, штраф повторения); ограничивает число кандидатов для сравнений. Оценки тир-листов и Anixart образуют сглаженный жанровый prior. Коэффициенты обучаются по разнице известных признаков и ответам. Нормализация softmax с температурой и равномерной смесью. Модель воспроизводится из истории; значения вероятностей означают шансы колеса, не вероятность того, что пользователю точно понравится произведение. Метрики дневника — последовательная оценка ответов при воспроизведении истории (текущая доступность жанров может измениться), не внешняя валидация и не гарантия точности. Первое время неопределённость высока. Семь режимов и индивидуальные настройки не требуют LLM/API или сторонних платных сервисов.

`destiny.py` — отдельная таблица `f44_destiny` с ключом Telegram UID + категория, версия модели 1, независимая ревизия. Подписанные запросы `/api/destiny`; конфликт записи отклоняется, обновить профиль можно через Пресеты или «Повторить загрузку». В браузере вне Telegram — отдельный localStorage, в Telegram профиль сохраняется на сервере; если сервер недоступен, обучение не записывается локально с риском перезаписи. `destiny_meta.py` — отдельные таблицы кеша и фонового обогащения, без изменения ревизии коллекции. API использует существующую проверку подписи Telegram. Новых пакетов Python не требуется.

## Резервные копии и откат

Перед стартом 4.4 сервер создаёт `fortune-before-4.4.sqlite3` (согласованная SQLite online backup + quick_check). Полный снимок включает старую коллекцию, постеры, Steam, Anixart, историю; ежедневные полные снимки после обновления включают Destiny. Не удаляйте data. Для отката остановите бота, скачайте текущую БД вместе с её актуальным снимком (новый прогресс может быть потерян при откате), восстановите согласованный снимок до 4.4 вместо `fortune-v4.sqlite3`, убедитесь в отсутствии WAL/SHM от заменённого файла при остановленном процессе, верните GitHub-релиз 4.3.4 и пересоберите. Не подменяйте открытую SQLite базу. В случае сомнений используйте поддержку BotHost и их функцию резервного копирования.

## Проверки и ограничения

- `python -m unittest discover -v`: 131 тест, включая прежние 123, отдельную ревизию, изоляцию пользователей/категорий, подписанный HTTP, резервную копию, проверку метаданных и защиту от ложных совпадений.
- `node test_destiny.js`: распределения от 2 до 5000 вариантов, округление 100.00%, обучение и разделение контекста, выбор пар и 200000 синтетических вращений. Тест использует воспроизводимый PRNG, тот же метод выбора, что и приложение; в production — Web Crypto.
- `node test_client.js`, `node test_library43.js`, `node test_hall_client.js`, `node test_anime431.js`: прежние клиентские тесты, адаптирован тест фильтрации к реальному новому пулу.
- `python browser_smoke44.py` и `python browser_smoke434.py`: автономный Chromium/Playwright, без внешнего трафика. Все режимы, ответы, рейтинги, мобильный и настольный размеры. Требуются только для тестирования, не входят в Docker runtime.
- Настоящий Steam API, Anixart API, загрузка метаданных на BotHost, Telegram WebView, Docker-сборка самого BotHost, реальное качество рекомендаций на личной истории и FPS слабых устройств не проверены. Известная проблема полноты Зала славы на настоящем аккаунте не исправлялась в этом релизе. Нет гарантии безошибочной модели или абсолютной точности.
- В ZIP нет CSV Anixart, реальной базы, профиля владельца, ключей и приватных настроек.

---

# Fortune Hub 4.3.4 — Library & Rating Polish

## Upgrade from 4.3.3

Export your collection and download a full BotHost database backup. Close the Mini App on every device. Replace the repository files with the contents of the ZIP and rebuild. Keep `/app/data`, Dockerfile, domain, port and all existing environment variables. No new dependencies, keys or SQL schema migration. Protocol 434 rejects older client writes; reopen all sessions. The existing backup/rollback procedures remain applicable; restore a matching pre-upgrade backup before downgrading, because older clients do not retain external poster links on rating cards.

- Open any game, anime or TV series in the library → **★ В рейтинг** → choose one of the six existing tiers → save. The title and available poster are used automatically; existing ratings are updated by stable item ID, preserving custom covers and labels. Cancelling does not add a work or a rating. A Steam-only work is linked to the personal collection on save (not to the wheel). A missing cover remains a placeholder. Rating does not mark a work completed or modify progress. Manual creation/editing remains available; the rating toolbar also opens the correct library category.
- Shared responsive work detail: hero artwork, compact title and status, progress section, collection actions, collapsed descriptions, management and sources; Minecraft font for headings, readable standard font for descriptions and buttons. Missing backdrop does not consume empty banner space. Delete/rename/archive, provider verification and manual anime poster replacement remain available. On narrow screens the two columns stack. Themes are unchanged.
- External rating poster references are validated HTTPS URLs; the server does not fetch arbitrary URLs. Local uploads retain the existing media store and portable backup behavior. External links remain links in backups; their future availability depends on the source. PNG export uses anonymous CORS for remote images; if a CDN rejects it, the PNG still contains the card title and export reports the missing images. A manual uploaded cover remains available as a fallback.
- Tests: `python -m unittest discover -v`, `node test_library43.js`, `node test_client.js`, `node test_hall_client.js`, `node test_anime431.js`. Offline Chromium smoke test with simulated local storage and image responses: `python browser_smoke434.py` (optional Playwright, Chromium and Pillow). No actual Steam, Anixart, TMDB or Telegram account access used. Real BotHost rollout/Telegram WebView not verified.

---

# Fortune Hub 4.3.1 — Anime Chronicles

## Upgrade from 4.3 (BotHost)

1. Export a JSON backup from the old Mini App and create/download a complete database backup on BotHost. Close the app on all devices.
2. Replace the repository's files with this archive's root files. Keep the existing BotHost variables, Dockerfile mode, port and domain; never delete `/app/data`. Rebuild from Git. No pip dependencies were added.
3. Open the updated app via Telegram, wait for the cloud status, and go to **Библиотека → Аниме → Anixart Sync**. Only the owner identified by `STEAM_OWNER_ID` (or `ANIXART_OWNER_ID` if explicitly configured) can access imports. This is a numeric Telegram user ID, not an Anixart ID.
4. Enter your Anixart numeric profile ID, select a wheel mode (manual by default), choose the original UTF-8 Anixart CSV file and press **Приватно импортировать CSV**. Export all lists and all extra columns from Anixart. Do not upload the CSV to GitHub. No personal export, profile ID, secrets, or real database is included in this archive.
5. Reopen the dialog to see counts and the Anime Watch log. The library filters include each imported status, ratings, favorites and missing remote items. Re-import fresh CSVs when needed.

## Data model and safe import

- Import uses existing collection IDs plus an exact normalized Russian/original title pair fingerprint until a remote release ID is known. A unique unlinked manual title can be matched; ambiguity is kept separate (including different seasons). Distinct titles with the same Russian name are not collapsed. A previously linked remote ID remains stable if the title changes. No fuzzy matching or automatic rating-to-tier conversion.
- Four malformed quoting cases in the supplied export were recovered, and legitimate multi-line fields preserved. Invalid/unknown rows, duplicate identical title pairs or oversized exports cause an atomic rejection; the user can correct the input and retry. Max CSV 4 MB, max anime collection 5000; existing overall state limit still applies.
- Existing tier lists, notes, manual episodes, game/Steam data, catalog IDs and archive flags are preserved. Imported statuses/ratings/favorites are tagged separately. No episode counts, dates watched, or badges are invented. The first successful import is a baseline rather than a batch of new achievements. Re-import does not duplicate records. Records absent from a CSV are not deleted (the export could be partial). Records absent from a complete API snapshot are flagged, not deleted.
- Modes: manual keeps existing eligible selections; new automatically includes newly imported planned titles after the baseline; all includes eligible planned titles on the next import/sync. Non-planned Anixart items are excluded. Archived items are excluded. Mode changes alone do not automatically add/remove previous choices until an import; manual selection is still available.
- Source metadata belongs in `item.anixart`; existing `library.meta`, `watch`, and tier list remain independent. Two additive SQLite tables hold settings and up to 300 recent runs. Uses existing revision checks, transactional write, previous revision backups and server-side validation. Old protocol 43 clients cannot write after upgrade; reload all clients. Existing activity journal remains available.
- Startup saves `fortune-before-4.3.1.sqlite3` if absent. For rollback: stop the bot; save the current DB and any WAL/SHM separately; restore the pre-upgrade backup to the original database path (see earlier README), then redeploy previous source. Do not mix the restored DB with stale WAL/SHM. Changes made after the backup will not exist in that snapshot; export a fresh collection first if possible. No destructive downgrade migration is included.

## Optional Anixart public API (experimental, disabled by default)

CSV import does NOT depend on external Anixart API. No official supported third-party API agreement was established. The optional adapter uses the documented-by-community public interface; direct DNS resolution failed in the development environment, so live data access, rate limits, permissions and endpoint semantics remain unverified. Only enable after obtaining permission to use this interface and verifying its behavior on BotHost. No passwords, tokens, cookies, or writes to Anixart are needed.

Set `ANIXART_PUBLIC_SYNC=1` on BotHost only if permitted. In Anixart Sync save the profile ID, leave automatic sync off initially, run **Диагностика API**, then **Обновить журнал**. It queues a background probe of profile, lists, ratings and badge endpoints; diagnostic messages report accessible response fields or network/HTTP failures. A JSON response alone does not establish a correct schema or permissions. After the diagnostics confirm list access, request a manual sync, verify list counts and statuses against the export; only then check automatic sync. It attempts a snapshot every six hours, with bounded pagination, pacing, profile ID validation, stable counts, no redirects and no deletion on failure. The default map follows the newer community SDK: 1 watching, 2 planned, 3 completed, 4 paused, 5 dropped. An older wrapper used a different map. Do not change `ANIXART_LIST_MAP` unless the actual service mapping is verified. Errors are recorded and the next attempt is scheduled after six hours. No retries to bypass access controls.

Automatic ratings, favorites, exact viewed episodes and achievement import are not implemented: ratings/favorites are available through repeat CSV; badge/ratings endpoints are probed only. Public favorites are private according to Anixart help. API sync has not been verified against a real account. If it is unavailable, keep using CSV. The weekly Telegram Steam report gains an Anixart section for the same owner if Steam is configured; retains existing schedule. It distinguishes baseline import from later updates, counts successful API checks, errors, CSV imports and changes. No separate messages are sent. Reports depend on a working bot and existing Steam Watch configuration; no standalone report if Steam isn't configured.

## Tests

`python -m unittest discover -v` (110 tests passed in development; includes inherited tests, new CSV/merge/mode/API-mock and signed local HTTP tests). `node test_client.js`, `node test_hall_client.js`, `node test_library43.js`, `node test_anime431.js` (4 client helper suites passed). JavaScript syntax checked with `node --check`. Actual supplied CSV tested privately in temporary SQLite: 931 records, 61 rated, 19 favorites, 4 repairs; re-import zero additions/changes, revision unchanged. This test file is not bundled. Browser navigation blocked by environment policy, so no successful browser end-to-end test for this release. Real Telegram, BotHost Docker deployment, actual Steam/Anixart requests and notification delivery remain untested. Existing Steam Hall of Fame discrepancy is not fixed by this release.

---

# Previous 4.3 documentation (retained for other features)
# Fortune Hub 4.3 — The Great Library

Обновление с 4.2.4. Python 3.11, стандартная библиотека, SQLite, Telegram Mini App. Архитектура и три темы Minecraft сохранены. Серверный порт 3000, приложение и бот работают в одном контейнере.

## Установка на BotHost

1. В текущем приложении экспортируйте переносимый JSON. В BotHost сохраните полную резервную копию папки `/app/data` (остановите бот на время копирования файлов SQLite, либо используйте механизм согласованного снимка БД). Закройте Mini App на всех устройствах.
2. Распакуйте этот ZIP. Загрузите содержимое в корень существующего репозитория GitHub, с заменой файлов. Не создавайте дополнительную вложенную папку. Все файлы Dockerfile COPY должны присутствовать. Не загружайте `.env`, ключи, базу данных или пользовательские изображения на GitHub.
3. Оставьте существующие переменные BotHost и HTTPS-домен: `BOT_TOKEN`, `DATA_DIR=/app/data`, `PORT=3000`, `WEBAPP_URL`, `STEAM_API_KEY`, `STEAM_ID64`, `STEAM_OWNER_ID`. Используйте собственный Dockerfile, Python 3.11.
4. В BotHost → Репозиторий → Сохранить и пересобрать. Не удаляйте `/app/data`. Откройте свежий Mini App в Telegram; старая версия больше не может выполнять запись через `/api/sync`.
5. В логах ожидаются `Foundation storage ready (schema 43-compatible)`, `HTTP listening on 0.0.0.0:3000`, `Telegram bot ready`, сообщения Steam Watch. Проверьте `/health`, коллекцию, рейтинг, синхронизацию, библиотеку Steam и расписание.

## Каталоги и необязательные ключи

| Переменная | Назначение |
| --- | --- |
| `TMDB_READ_TOKEN` | Read Access Token TMDB; предпочтительный способ. Можно вместо него указать `TMDB_API_KEY` (v3). |
| `KINOPOISK_API_KEY` | Ключ стороннего Kinopoisk Unofficial API (не ключ официального Кинопоиска). |
| `OMDB_API_KEY` | Ключ OMDb для поиска сериалов по названию или IMDb ID. |
| `ANIMELIB_METADATA=1` | Экспериментальный импорт только метаданных по slug AnimeLib. По умолчанию выключен; включать только после проверки условий сервиса и разрешения использования. |
| `CATALOG_OWNER_ID` | Необязательный Telegram ID владельца доступа к внешним каталогам; если отсутствует, используется `STEAM_OWNER_ID`. |

Ключи задаются только в переменных BotHost. Не отправляйте их в чат и не сохраняйте в GitHub. Все три старые переменные Steam остаются прежними. Если внешний каталог не подключен, можно добавлять произведения вручную.

- Steam: личная библиотека/ачивки из Web API. Метаданные Steam Store по запросу; этот интерфейс не гарантирован, не влияет на доступ к библиотеке. Обложки берутся с CDN Steam, при ошибке показывается заглушка.
- Shikimori: поиск по названию, GraphQL и REST fallback при ошибке схемы GraphQL. Один тайтл = одна запись, количество серий и жанры; сезоны/продолжения франшизы не склеиваются автоматически. Реальный сетевой доступ к Shikimori в среде разработки не подтверждён.
- AnimeLib: ссылка на каталог + экспериментальный адаптер по slug из ссылки тайтла. Источник документации — неофициальные примеры LibSocial. Это не полнотекстовый поиск, не импорт видеопотоков и не синхронизация просмотров. Если API недоступен, используйте Shikimori или ручной ввод.
- TMDB: поиск сериалов на русском, внешние IMDb ID (`tt...` можно ввести в поиск TMDB), карточка, постер, фон, жанры, сезоны; список эпизодов каждого сезона загружается по запросу. Сезоны и количество серий записываются в журнал, названия эпизодов отображаются из каталога, не хранятся полным списком в коллекции. Будущие серии автоматически не отмечаются просмотренными. This product uses the TMDB API but is not endorsed or certified by TMDB. Для дальнейшего публичного распространения проверьте требования TMDB к логотипу, лицензии и атрибуции.
- Kinopoisk Unofficial: сторонний API, поиск сериалов и карточка, по возможности количество эпизодов сезонов. Не официальный API Кинопоиска.
- IMDb: поиск через OMDb (сторонний сервис), ссылка на оригинальную страницу, либо поиск TMDB по IMDb ID. Прямой коммерческий IMDb API не интегрирован. OMDb не аффилирован с IMDb.

Сайты и документация:
- https://steamcommunity.com/dev
- https://shikimori.one/api/doc/graphql
- https://github.com/shikimori/shikimori
- https://animelib.org/ru?section=home-updates
- https://github.com/MrTimoxaYT/libsocial-api-unofficial-docs/blob/main/API_EXAMPLES.md
- https://developer.themoviedb.org/reference/search-tv
- https://developer.themoviedb.org/docs/finding-data
- https://developer.themoviedb.org/reference/tv-season-details
- https://developer.themoviedb.org/docs/faq
- https://kinopoiskapiunofficial.tech/documentation/api/
- https://www.omdbapi.com/
- https://developer.imdb.com/

## Великая библиотека

Новая постоянная вкладка, три каталога: Арсенал, Хроники, Архив историй. В играх можно выбрать всю библиотеку Steam, личную коллекцию, Зал славы, неизвестную или ранее доступную статистику. Добавление в личную коллекцию по умолчанию не включает игру в колесо. Выберите карточку → «На колесо», «Начать», «Завершить», «Прогресс», «Награды Fortune Hub», «Оценить», «В избранное» или «В архив». Архив отключает участие в колесе. Избранное само по себе не увеличивает вес. Подтверждённые 100% Steam исключены независимо от веса. Возврат из архива не включает колесо автоматически.

Старые самостоятельные оценки по однозначным названиям связываются с произведениями; если такого произведения нет, создаётся личная карточка без постановки на колесо и без выдуманного завершения/прогресса. Неоднозначные старые совпадения сохраняются в рейтинге без принудительного объединения. Защита от новых дубликатов основана на источнике+ID, Steam AppID и на клиенте также по точному IMDb URL. Старые неоднозначные дубликаты автоматически не удаляются.

Постеры Steam и внешних каталогов отображаются по HTTPS-ссылкам. Загруженные ранее картинки тир-листа остаются в старом отдельном хранилище. Внешние картинки не копируются в базу автоматически и могут быть недоступны на устройстве. В этом случае остаётся карточка с заглушкой. Прогресс и оценка не зависят от загрузки изображений.

Выдача Steam: 24 карточки на страницу, достижения на отдельной странице по 50. Личная коллекция отображается по 24 записи, а существующий механизм синхронизации продолжает получать целое пользовательское состояние (не полная серверная пагинация всей базы). Серверная пагинация Steam уменьшает ответ по сети, однако итоговые показатели по-прежнему вычисляются из всех снимков; это не виртуализированная SQL-выборка. Жанры/год/рейтинг фильтруются в личной коллекции после загрузки метаданных. Для всей Steam-библиотеки доступны название, AppID, время, прогресс и последний запуск; жанры не загружаются фоном для всех игр. Метаданные Steam Store обновляются по кнопке в карточке. Лимиты 4.2 на личную коллекцию (1000 произведений в категории, 1000 карточек рейтинга, 12 МБ метаданных) сохраняются, изображения отдельно.

## Steam Watch, Зал славы и диагностика

Все три потребителя личного Steam Web API используют одну очередь FIFO с ограничением частоты, небольшим кэшем и общим cooldown HTTP 429. Отдельный Steam Store metadata API не относится к этой очереди. Библиотека продолжает обновляться независимо от пользовательской ревизии. Ежедневный мониторинг в 09:00 МСК, недельные отчёты в 10:00 МСК и старые снимки сохранены. Игры, добавленные только в личную библиотеку без колеса/активного или завершённого прохождения, не добавляются в ежедневный список Steam Watch, но остаются в общем импорте библиотеки.

Зал славы отображает только подтверждённые снимки. При первой загрузке число может быть неполным. Добавлен отдельный фильтр неизвестной статистики и недоступных игр, последняя диагностика, источник снимка, сравнение размера списка достижений со схемой Steam для заявленных 100%, резервный запрос даже при единичном HTTP 500. Серия ошибок прекращает пачку, HTTP 429 ставит общую паузу. При сбое Steam прежние данные сохраняются. После установки нажмите «Перепроверить запущенные», затем для конкретной отсутствующей игры «Проверить Steam». Истинные причины расхождения 3/9 на реальном аккаунте без ответа API не установлены; не подставляли вручную отсутствующие игры. Если игра отсутствует в GetOwnedGames, библиотека не может выдать её за подтверждённую. Если сбой сохраняется, пришлите диагностику карточки и лог импорта без ключей.

## Архитектура, миграция и откат

- `storage.py`: существующие таблицы f42, дополнительный маркер `f43_version`, новые метаданные внутри payload произведения `library.meta`, флаги `wheel`, `favorite`, `archived`. Существующие ID сохранены. Протокол API 43. Версия переносимого состояния остаётся 4 для совместимости; не переписываем БД с нуля.
- `catalog.py`: адаптеры каталогов, нормализация, кэш, ограничение частоты. Источники имеют фиксированные HTTPS endpoint; произвольные URL не запрашиваются сервером, редиректы не пересылаются. Нет ключей в клиенте.
- `steam_queue.py`: общая очередь Steam Web API; `steam_library.py`, `steam_monitor.py`: библиотека и мониторинг.
- `library43.js`, `library43.css`: чистые клиентские функции и оформление, `app.js`: интеграция с существующим интерфейсом.
- `fortune-before-4.3.sqlite3` в DATA_DIR: полный снимок перед изменениями. Существующие daily backup и ревизии сохранены. Миграция связывает оценки и не меняет тира, постера, историю и просмотренный прогресс. Для новых данных используется тот же механизм транзакций и проверки ревизий.
- Для 4.4 доступны жанры, длительность и статус; 4.5 получает стабильные ID и прежний журнал событий; 5.0 сможет использовать обложки, прогресс и историю. Отдельной таблицы эпизодов/полной серверной нормализации метаданных пока нет, чтобы не ломать рабочий клиент.

Откат: до отката экспортируйте свежие данные и сохраните всю текущую папку `data` отдельно. Остановите бот, верните GitHub к 4.2.4. Восстановление именно старого формата выполняется из согласованного снимка `fortune-before-4.3.sqlite3` в `fortune-v4.sqlite3` при остановленном сервере; старые `-wal` и `-shm` относятся к предыдущей БД, их не смешивают с восстановленной. Сохраните их в отдельной копии перед заменой. При откате теряются изменения после создания снимка, поэтому не удаляйте новую БД. Не используйте старый клиент для записи новой коллекции. При необходимости восстановление выполните с помощью поддержки BotHost.

## Проверки релиза

`python -m unittest discover` — 97 тестов (85 унаследованных + 11 новых серверных + 1 HTTP-интеграционный). `node test_client.js`, `node test_hall_client.js`, `node test_library43.js` — пройдены. `python -m py_compile *.py`, `node --check app.js`, `node --check library43.js` — пройдены. Локальный HTTP-сервер реально вернул 200 для HTML, ресурсов и /health; проверены авторизация с тестовой подписью и отказ старого протокола на запись. В Chromium проверен мобильный интерфейс 390x844 через локальную разметку и имитацию localStorage: 18 исходных игр, добавление аниме, перенос на колесо, избранное, архив, компактная выдача. Реальная сетевая навигация Chromium к локальному HTTP заблокирована средой; реальный BotHost, Telegram WebView, Steam, TMDB, Shikimori, AnimeLib, Kinopoisk, OMDb не тестировались с ключами. Shikimori DNS в среде разработки недоступен. Тесты интеграций выполнены с синтетическими ответами. Docker в среде разработки недоступен; файл Dockerfile проверен по путям/содержимому, но не реальной сборкой.

Не публикуйте приватные ссылки медиа и API-ключи. Полноценный внешний аудит безопасности, реальная нагрузка и синхронизация на физическом телефоне остаются следующими проверками. Minecraft Rus и изображения предыдущих версий сохранены; проверьте лицензии перед публичным распространением.

## 4.3.2 — Anime Cover Update

- Additive tables `f432_posters`, `f432_poster_config` in the same persistent SQLite database. No migration of user ratings, watch progress, or revisions. The worker starts automatically for `ANIXART_OWNER_ID` (or `STEAM_OWNER_ID`, then `CATALOG_OWNER_ID`). No new API key is required. The bot must remain running.
- Library → Anime → Posters shows how many URLs were found, pending requests, retries and ambiguous matches. You can pause, resume, retry and manually select a result or paste a direct HTTPS image URL. The `Без постера` filter helps review missing art. New titles enter the same queue automatically. Existing metadata posters and personal rating posters take precedence over the auto overlay.
- Shikimori requests use `shikimori.io` (the previous domain fix is included), original title first and Russian title second, matching exact normalized names including provider synonyms. Uncertain matches are never guessed. Rate limiting is shared with the existing catalogue adapter; the queue persists through restart and backs off on errors. Only titles, not user status or rating, are sent as search terms. The Shikimori CDN URLs are displayed directly (not copied into JSON or proxied); availability depends on the client network. Automatic poster URLs are included in full SQLite backups, not portable collection JSON. Reinstalling/reimporting will recreate the queue as needed.
- Install: export a JSON and download a BotHost database backup, upload **all** files in the release root (including `poster_watch.py`, `catalog.py`, `main.py`, `app.js`, `index.html`, `library43.css`, `Dockerfile`), rebuild. Preserve `/app/data` and all existing environment variables. No personal CSV, profile IDs, API keys or DB files are bundled. Rollback: redeploy 4.3.1 files; extra tables are ignored, user data are unchanged by this worker.
- Local verification: 116 Python tests and four JS test suites passed, plus a queue-size test with the real 931-row CSV and a synthetic poster response. Live Shikimori query failed at DNS in the test environment; actual poster coverage and CDN availability must be checked on BotHost. No claim is made that all 932 actual posters have been fetched.


## 4.3.3 — Library Management
- In Library → open any personal item → Edit title or Delete. Title changes preserve item ID, provider metadata, progress, and update the explicitly linked rating title.
- Delete moves the item to the Trash filter; no destructive purge. A trashed item is hidden from the normal library, archive, wheel and active achievement calculations. The linked tier-list card, progress and historical activity remain. Restore returns it to the personal library without automatically queueing it.
- Anixart imports continue matching the retained ID, but do not untrash or queue the item. Poster enrichment skips trash. Steam-owned games remain visible in the external Steam catalog, and the Steam account is never modified.
- Sync write protocol 433 is required; close older Mini App sessions and reopen all devices after rebuilding. No database schema change or new environment variables. Back up the database before installing.
- Tests: python -m unittest discover; node test_client.js; node test_hall_client.js; node test_library43.js; node test_anime431.js. Chromium navigation was blocked by the test environment; live Telegram UI and real external API calls are not tested for this release.
