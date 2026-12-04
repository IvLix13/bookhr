# Вход через корпоративный EsaSso

Bookhr использует Flask. Интеграция адаптирует присланный пример FastAPI к
существующим Flask-Login, cookie-сессии, CSRF, ролям и привязке viewer к сотруднику.
Протокол: OpenID Connect Authorization Code с PKCE S256 через Authlib.

## Настройка

В нужном `.env.dev` или `.env.prod`:

```dotenv
SSO_ENABLED=true
LDAP_ENABLED=false
ESASSO_ISSUER=https://sso.example.local
ESASSO_CLIENT_ID=bookhr
ESASSO_CLIENT_SECRET=получить-у-администратора-SSO
APP_BASE_URL=https://bookhr.example.local
SECRET_KEY=длинный-случайный-секрет-для-сессий
SESSION_COOKIE_SECURE=true
ESASSO_USERNAME_CLAIM=preferred_username
ESASSO_SCOPE="openid profile roles"
ESASSO_ROLES_CLAIM=role
ESASSO_REQUIRED_ROLE=
ESASSO_INSECURE_TLS=0
ESASSO_CA_FILE=
ESASSO_TIMEOUT=10
SSO_COMPANY_ID=1
SSO_LOCAL_ADMIN_USERNAME=admin
```

`ESASSO_ISSUER` — точное значение issuer провайдера, включая путь, если он есть.
Discovery читается по `ISSUER/.well-known/openid-configuration`. Не используйте
сокращённый адрес `https://sso.` из примера. Нужны реальные issuer, client ID и secret.
`SECRET_KEY` должен быть одинаковым у всех процессов приложения и сохраняться
между перезапусками. Секреты задаются только на сервере.

`APP_BASE_URL` — адрес **frontend**, видимый пользователю, без завершающего слеша
и пути. Callback строится из этого адреса, а не из заголовков прокси.
В карточке OIDC-клиента EsaSso зарегистрируйте redirect URI:

```text
https://bookhr.example.local/api/auth/sso/callback
```

Разрешите Authorization Code, PKCE S256 и `response_mode=query` (callback GET).
Требуется подписанный ID token. Сервер проверяет подпись по JWKS, issuer, audience,
срок, nonce и state. При необходимости профиль дополняется из UserInfo с проверкой
совпадения `sub`. Access/ID tokens не сохраняются в cookie или localStorage.

Для dev с Vite используйте `APP_BASE_URL=http://localhost:5173`, callback
`http://localhost:5173/api/auth/sso/callback`, `SESSION_COOKIE_SECURE=false`.
Встроенный Vite proxy уже направляет `/api` на Flask; callback должен идти через
тот же origin, с которого начат вход. Не смешивайте `localhost` и IP/другое имя.

При `SSO_ENABLED=true` SSO имеет приоритет: LDAP не вызывается, обычный вход по
паролю закрыт. При `SSO_ENABLED=false` сохраняется прежняя локальная/LDAP схема.

## Существующие учётки и права

Перед включением уточните у администратора EsaSso поле, содержащее прежний LDAP-логин
(`sAMAccountName`), и задайте его в `ESASSO_USERNAME_CLAIM`.
По умолчанию используется `preferred_username`. Значение должно совпадать с
логином Bookhr; сравнение при первом связывании не учитывает регистр. Если SSO
возвращает `DOMAIN\\ivanov` или `ivanov@example.local`, а Bookhr хранит `ivanov`,
нужно настроить соответствующее поле у провайдера. Автоматического удаления домена
и поиска по ФИО для связывания **учёток** нет.

При первом входе:

- Единственная активная незаблокированная LDAP-учётка с таким логином связывается
  с `(issuer, sub)`. Сохраняются её ID, роль, компания и привязка сотрудника.
- Если учётки нет, создаётся пользователь `viewer` в `SSO_COMPANY_ID`.
  Компания уже должна существовать; SSO-группы не назначают `admin` или `hr`.
- Локальная учётка с таким логином, неоднозначное совпадение, неактивная/заблокированная
  учётка или другая сохранённая SSO-идентичность означают отказ в доступе.
- Последующие входы используют `(issuer, sub)`: смена логина в SSO не создаёт дубликат.
  Локальный логин при этом остаётся прежним.

SSO обновляет полное ФИО из `name`. Роли назначаются администратором Bookhr в
«Настройки → Пользователи». Автопривязка viewer к сотруднику продолжает работать
по существующим правилам полного совпадения ФИО, внутри его компании.

Чтобы дополнительно требовать группу из примера, задайте
`ESASSO_REQUIRED_ROLE=8_otdel`. Поддерживается строка или список в claim `role`;
если поле другое, укажите `ESASSO_ROLES_CLAIM`. Пустое значение не ограничивает
вход по группе. Проверка выполняется при каждом входе через SSO; действующие
сессии Bookhr не опрашивают провайдера на каждом запросе и живут до выхода/истечения.

Заранее проверьте аварийного администратора: локальная активная учётка с ролью
`admin`, логином `SSO_LOCAL_ADMIN_USERNAME` и рабочим паролем. На странице входа
она доступна по кнопке «Локальный администратор». Её нельзя автоматически связать
с SSO, отключить или понизить роль через управление пользователями.

Кнопка «Выйти» завершает сессию **Bookhr**. Общая сессия EsaSso остаётся активной,
как в присланном примере: повторный вход через SSO может пройти без ввода пароля.

## Сертификаты

По умолчанию TLS проверяется (`ESASSO_INSECURE_TLS=0`). Для внутреннего центра
сертификации укажите PEM bundle в `ESASSO_CA_FILE` либо установите CA в доверенные.
`ESASSO_INSECURE_TLS=1` явно отключает проверку для диагностики, аналогично примеру;
предпочтительно настроить доверенный CA. Настройка применяется к discovery, обмену
кода на токены, JWKS и UserInfo. Таймаут каждого запроса — `ESASSO_TIMEOUT` секунд.

## Обновление

1. Обновить зависимости: `backend/.venv/bin/pip install -r backend/requirements.txt`
   (используйте путь своего venv). Для закрытого контура пересобрать offline bundle,
   чтобы перенести Authlib, joserfc и cryptography с зависимостями.
2. Выполнить `./scripts/migrate.sh prod` (или `dev`). Нужна миграция
   `0028_user_sso_identity`: два поля и уникальная пара issuer/subject в `users`.
   Старые пользователи не удаляются, массовое изменение ролей не выполняется.
3. Настроить env и OIDC-клиента; собрать frontend:
   `./scripts/build.sh production`; перезапустить приложение.
4. Проверить аварийный вход, вход существующего LDAP-пользователя с сохранением
   роли, нового viewer и выход. Для viewer проверить привязку к отделу.

Nginx из репозитория уже проксирует `/api/`, отдельный location для callback
не нужен. Для HTTPS настройте TLS на внешнем прокси и secure cookie. Без secure
cookie сессия не должна использоваться в production.

При ошибке Bookhr возвращает на `/login?sso_error=...` с понятным сообщением.
В серверный лог попадает этап и тип ошибки без token, secret и тела ответа SSO.
`failed` обычно означает отказ провайдера, потерянную/истёкшую state-сессию,
проблему сертификата либо неверный ID token; `denied` — отсутствие группы,
блокировку или конфликт учётки; `unavailable` — сбой начала авторизации.

Документация библиотеки: [Authlib Flask OIDC](https://docs.authlib.org/en/stable/oauth2/client/web/flask.html).
