# Italy Program Tracker

Таблица англоязычных программ университетов Италии: требования, стоимость, уровень, дедлайны и источники для каждого значения. Общий замысел описан в документе архитектуры. Здесь только то, что уже построено: база, схема, миграции и первая страница витрины.

## Стек

Python 3.13 · PostgreSQL 17 (Docker) · SQLAlchemy 2 · Alembic · psycopg 3 · Streamlit + pandas

## Что нужно установить

- Python 3.13 (версия записана в `.python-version`)
- Docker Desktop
- Git

## Быстрый старт

```bash
git clone https://github.com/a-iliyassov/italy-program-tracker.git
cd italy-program-tracker

python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# открой .env и замени change_me на свой пароль (в ДВУХ местах: POSTGRES_PASSWORD и DATABASE_URL)

docker compose up -d
alembic upgrade head
docker compose exec -T postgres psql -U tracker -d tracker -v ON_ERROR_STOP=1 < sql/seed_acsai_2026.sql

streamlit run app/admin/streamlit_app.py
```

Страница откроется на http://localhost:8501.

Проверка: `docker compose exec postgres psql -U tracker -d tracker -c 'SELECT count(*) FROM catalog'` должна вернуть `1`.

Если порт 5432 занят (у тебя уже стоит свой Postgres), останови его или поменяй порт слева в `docker-compose.yml` и в `DATABASE_URL`.

## Важно про данные

У каждого разработчика своя локальная база. Код и схема общие (через Git), а строки в таблицах нет. Общие эталонные данные передаются seed-файлами из `sql/`. Общая живая база появится вместе с сервером.

`.env` никогда не коммитим. Секреты (пароли, API-ключи) передаём только лично, не через Git.

## Структура

```
app/db/base.py          Base и шаблоны имён ограничений
app/db/models.py        10 таблиц (SQLAlchemy)
app/admin/streamlit_app.py   витрина
migrations/             история схемы (Alembic)
sql/schema_v2.sql       исходный прототип схемы, эталон для сверки
sql/seed_acsai_2026.sql тестовые данные: ACSAI, Sapienza, 2026/27
sql/views.sql           исходник витрины catalog
```

## Схема данных

- `universities` → `programs` → `admission_cycles`: вуз, программа (создаётся один раз), программа в конкретном году.
- `sources`: официальные ссылки (бандо, страницы программ и взносов).
- `requirement_types`, `tests`: справочники. Тип `unclassified` нужен для новых требований, которых нет в списке: они не теряются.
- `requirements`, `deadlines`, `fees`, `quotas`: факты. В каждой есть блок доказательств: `source_id`, `quote`, `locator`, `raw_text`, `verification_status`.
- `catalog`: view для консультантов, одна строка на программу и год.

Принципы:
1. Неизвестное не равно «нет». Отсутствие данных нельзя показывать как отсутствие требования.
2. Факт без цитаты и источника в базу не попадает.
3. Автоматически загруженное начинается со статуса `draft`.
4. Условия зависят от группы заявителя (`all`, `eu_and_equivalent`, `non_eu_abroad`, `unknown`).
5. Дата, время и часовой пояс дедлайна хранятся раздельно, как в источнике.
6. Деньги только в `NUMERIC`. Программы не удаляются, а переводятся в `closed`.

## Как менять схему

1. Изменить модель в `app/db/models.py`.
2. `git pull`, чтобы не создать вторую «голову» миграций.
3. `alembic revision --autogenerate -m "что изменилось"`.
4. Прочитать сгенерированный файл. Autogenerate не видит view, домены и данные справочников: их добавляют вручную.
5. Проверить `alembic upgrade head`, затем `alembic downgrade -1`.
6. Закоммитить модель и миграцию вместе и сразу запушить.

Нельзя: править уже применённую миграцию, создавать таблицы руками в базе, запускать `--autogenerate`, если модели не совпадают с реальной схемой (Alembic запишет удаление недостающего).

Миграции выполняют одну SQL-команду на один `op.execute` (особенность psycopg 3).

## Бэкап

```bash
mkdir -p backups
docker compose exec -T postgres pg_dump -U tracker -d tracker > backups/tracker_$(date +%F).sql
```

Делать перед любым `DROP` и перед миграциями на базе с реальными данными.

## Известные ограничения

- В базе одна программа (ACSAI 2026/27), статусы `draft` / `needs_review`, данные внесены вручную.
- Колонка `english` в витрине показывает `TOLC-I 24` без пояснения «из 30, только английская секция».
- В `source_links` не попадают источники взносов и мест.
- Стоимость обучения ACSAI в бандо отсутствует (лежит на странице взносов вуза), пока не загружена.
- `seed_acsai_2026.sql` использует `\gset`, это команда psql: через DBeaver или Python файл не запустится.
- Нет таблицы `snapshots`, парсера, загрузки документов и импорта CSV.

## Дальше

1. 5 разных программ для «золотого набора» (PDF-бандо, HTML-страница, другой вуз, магистратура, общий бандо).
2. Скачивание документов и таблица `snapshots`.
3. Извлечение текста (PyMuPDF), затем LLM-извлечение кандидатов с цитатами и проверка кодом.
4. Сверка с ручным эталоном по ACSAI.
5. Импорт CSV, карточка программы в витрине, сервер.