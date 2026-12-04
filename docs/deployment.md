# Эксплуатация Bookuchet

## Установка prod

1. Скопировать проект в `/opt/bookuchet`
2. Создать пользователя `bookuchet`
3. Выполнить `./scripts/setup-databases.sh`
4. Настроить `.env.prod`
5. `./scripts/migrate.sh prod`
6. `./scripts/build.sh production`
7. Установить systemd unit из `deploy/bookuchet.service`
8. Включить timers:
   - `bookuchet-rules.timer`
   - `bookuchet-notifications.timer`

## Обновление из GitHub

Репозиторий: `https://github.com/IvLix13/bookhr` (ветка `main`).

Перед обновлением сохраните локальные файлы, которые не лежат в git: `.env.dev`, `.env.prod`, `backend/uploads/`, `backups/`.

### 1. Машина с git-клоном (сборка, export, dev)

```bash
cd /path/to/bookuchet
git fetch origin
git checkout main
git pull origin main
```

После pull:

- **dev:** `./scripts/dev.sh` (или перезапустите уже запущенный процесс)
- **повторный offline-export:** `./scripts/export-for-offline.sh $(date +%Y%m%d.%H%M%S)`
- **prod на этой же машине:** см. шаг 2

Если каталог ставили копированием без `.git`, один раз привяжите его к GitHub:

```bash
cd /opt/bookuchet
git init
git remote add origin https://github.com/IvLix13/bookhr.git
git fetch origin
git checkout -B main origin/main
```

Либо скачайте ZIP с `main` и распакуйте поверх проекта, не затирая `.env*` и `uploads/`.

### 2. Prod после обновления файлов

```bash
cd /opt/bookuchet
./scripts/migrate.sh prod
./scripts/build.sh production
sudo systemctl restart bookuchet
sudo systemctl restart bookuchet-rules.timer bookuchet-notifications.timer
```

`migrate.sh prod` сам делает `pg_dump` в `backups/` до применения миграций.

### 3. Офлайн-контур

На офлайн-машине GitHub недоступен. Обновление только новым bundle:

1. На онлайн-машине: `git pull origin main`, затем `./scripts/export-for-offline.sh <version>`
2. Перенести архив на офлайн-хост
3. Установить поверх `/opt/bookuchet` и выполнить `OFFLINE_MODE=1 ./scripts/migrate.sh prod`
4. `sudo systemctl restart bookuchet`

Подробности: [offline-deployment.md](offline-deployment.md#обновление-версии)

## Мероприятия «Договор до…» в календаре

Для текущего активного договора сотрудника создаются два автоматических мероприятия:
подготовка рапорта (за четыре месяца до окончания) и «Договор до…» (на дату окончания).
При изменении срока или продлении договора старое открытое мероприятие окончания
отменяется и скрывается из календаря, новое создаётся на актуальную дату.
Выполнение мероприятия окончания само по себе не продлевает договор.

Миграция БД для этой функции не требуется. После обновления backend и сборки frontend
создайте мероприятия для уже заведённых договоров, запустив правила с настройками
нужного контура. Для prod с установленными systemd units:

```bash
sudo systemctl start bookuchet-rules.service
```

Либо из `backend`, если окружение нужного контура уже загружено:

```bash
.venv/bin/flask --app wsgi:app run-rules
```

Повторный запуск не создаёт дубликаты. В календаре загружаются все страницы мероприятий
выбранного месяца или дня, в том числе когда записей больше 200.

## Nextcloud 26 и Talk

Bookuchet отправляет уведомления через отдельного пользователя Nextcloud и совместим
с Nextcloud 26. Создайте сервисного пользователя (например, `bookhr-bot`), войдите под
ним и выпустите пароль приложения в разделе «Настройки → Безопасность». Обычный пароль
пользователя в конфигурации не храните.

Добавьте в `.env.prod`:

```dotenv
NEXTCLOUD_BASE_URL=https://nextcloud.example.local
NEXTCLOUD_USERNAME=bookhr-bot
NEXTCLOUD_APP_PASSWORD=generated-app-password
NEXTCLOUD_VERIFY_SSL=false
```

Если Nextcloud установлен в подпапке, включите её в `NEXTCLOUD_BASE_URL`, например
`https://server/nextcloud`. После изменения перезапустите `bookuchet`; служба
`bookuchet-notifications.service` прочитает тот же EnvironmentFile при следующем запуске.

В интерфейсе Bookuchet администратор или HR ищет получателя по ФИО. Поиск выполняется
через autocomplete Nextcloud. После выбора сохраняется неизменяемый Nextcloud user ID,
а при отправке создаётся или повторно используется личный Talk-диалог сервисного
пользователя с получателем.

При переходе со старой схемы комнат миграция отключает существующие правила: токен
комнаты нельзя безопасно преобразовать в пользователя. После обновления откройте
«Настройки → Уведомления Nextcloud», выберите получателей и снова включите правила.

Для внутреннего Nextcloud с самоподписанным или недоверенным сертификатом проверка SSL отключается:

```dotenv
NEXTCLOUD_VERIFY_SSL=false
```

Настройка действует только на исходящие запросы Bookuchet к Nextcloud. Не используйте
`false` для подключения через недоверенные сети: без проверки сертификата соединение уязвимо
для перехвата. После установки доверенного сертификата проверку можно вернуть значением `true`.

## Корпоративный SSO (EsaSso)

Для перехода с LDAP на единый вход см. [настройку SSO](sso.md).
Нужны реквизиты OIDC-клиента, callback `/api/auth/sso/callback`, обновление
зависимостей, миграция `0028_user_sso_identity` и пересборка frontend.
Существующие LDAP-учётки связываются по прежнему логину с сохранением ролей.

## LDAP (опционально)

В `.env.prod` можно включить вход через LDAP:

```
LDAP_ENABLED=true
LDAP_URI=ldaps://ad.example.com:636
LDAP_BIND_DN=CN=svc-bookuchet,OU=Service,DC=example,DC=com
LDAP_BIND_PASSWORD=...
LDAP_USER_BASE_DN=OU=Users,DC=example,DC=com
LDAP_USER_FILTER=(sAMAccountName={username})
LDAP_USE_TLS=true
LDAP_TLS_CA_FILE=/path/to/ca.pem
LDAP_ATTR_USERNAME=sAMAccountName
LDAP_ATTR_FULL_NAME=displayName
LDAP_DEFAULT_ROLE=viewer
LDAP_LOCAL_ADMIN_USERNAME=admin
```

При `LDAP_ENABLED=true` обычные пользователи проходят LDAP-проверку и создаются в БД при первом входе с ролью `LDAP_DEFAULT_ROLE`. Локальный пароль сохраняется только для пользователя `LDAP_LOCAL_ADMIN_USERNAME` (аварийный администратор).

## Копирование БД: dev → prod

Скрипт `./scripts/copy-db-dev-to-prod.sh` полностью заменяет содержимое PostgreSQL из `.env.prod` данными из `.env.dev`.

Что делает:

1. Проверяет доступность обеих БД и печатает счётчики строк
2. Делает бэкап prod в `backups/bookuchet_prod_pre_copy_<TS>.sql`
3. Делает dump dev и восстанавливает его в prod (`--clean --if-exists`, без owner/ACL — объекты принадлежат prod-пользователю)
4. Опционально копирует `UPLOAD_DIR` и останавливает systemd-сервисы

```bash
./scripts/copy-db-dev-to-prod.sh --dry-run
./scripts/copy-db-dev-to-prod.sh --yes
./scripts/copy-db-dev-to-prod.sh --yes --stop-services --with-uploads
```

Важно:

- Операция **разрушающая** для prod: все текущие данные prod будут заменены
- Перед запуском желательно, чтобы оба контура были на одной схеме (`./scripts/migrate.sh dev` и `./scripts/migrate.sh prod`); иначе prod станет копией схемы/данных из source dump
- Секреты из `.env.prod` (SECRET_KEY, Nextcloud, LDAP) **не** копируются — меняются только таблицы PostgreSQL
- Пользователи и пароли из таблицы `users` тоже приедут из dev

## Резервное копирование

`deploy/backup.sh` — ежедневный pg_dump с ротацией 14 дней.

## Офлайн-разработка

1. На онлайн-машине: `./scripts/export-for-offline.sh <version>`
2. Перенести tar.gz на офлайн-машину
3. `OFFLINE_MODE=1 ./scripts/install-offline.sh <bundle.tar.gz>`
4. `sudo ./scripts/install-system-deps-offline.sh vendor/debs`
5. `OFFLINE_MODE=1 ./scripts/migrate.sh prod`

Prod может работать без Node.js, если frontend уже собран в bundle.

## Внешний кадровый сервис

Синхронизация должностей и формальных отделов, настройка ограничений нагрузки и запуск воркера описаны в [инструкции](staff-directory.md). Интеграция по умолчанию выключена.

## Ошибки в личных документах

Примените миграции BookHR (`./scripts/migrate.sh prod`). Подготовьте отдельную учётную запись PostgreSQL с доступом на чтение двух таблиц внешнего источника. В `.env.prod` укажите адреса и ID компании BookHR, которой разрешено видеть результаты.

```dotenv
PERSONAL_DOCUMENT_ERRORS_ENABLED=false
PERSONAL_DOCUMENT_ERRORS_DSN=
PERSONAL_DOCUMENT_ERRORS_BASE_URL=https://personal-files.example.local
PERSONAL_DOCUMENT_ERRORS_COMPANY_ID=
PERSONAL_DOCUMENT_ERRORS_CONNECT_TIMEOUT=3
PERSONAL_DOCUMENT_ERRORS_STATEMENT_TIMEOUT_MS=5000
PERSONAL_DOCUMENT_ERRORS_LOCK_TIMEOUT_MS=1000
```

DSN задаётся в формате PostgreSQL (`postgresql://...` или параметры libpq). Таймаут подключения задан в секундах, таймаут запроса и ожидания другой попытки — в миллисекундах. Базовый URL указывается со схемой HTTP или HTTPS, без учётных данных, параметров запроса и фрагмента.

Перед включением проверьте регистр литерала в утверждённом запросе. В коде используется исходное условие `upper(subdivision) = 'Urah'`. При регистрозависимом сравнении для подразделения `Urah` оно не вернёт строки. После подтверждения запроса задайте `PERSONAL_DOCUMENT_ERRORS_ENABLED=true`, перезапустите BookHR и откройте «Ошибки в ЛД» под HR или администратором разрешённой компании.

Каждый вход на вкладку запускает обновление. При сбое BookHR показывает последний успешный снимок и время его загрузки. Открытие карточки использует уже полученный список.
