# Genetics Lab DB — БД медико-генетической лаборатории

Учебный проект по курсу «Реляционные базы данных».
Реализация БД для хранения данных о трио (пробанд + родители) и
секвенировании их образцов, с последующей аналитикой.

## Структура

```
genetics-lab-db/
├── sql/
│   ├── 01_create_schema.sql   ← DDL: 8 таблиц по спецификации, 3НФ
│   ├── 02_insert_data.sql     ← Дамп с данными (генерируется)
│   └── 03_analytics.sql       ← 10 аналитических запросов
├── scripts/
│   ├── load_data.py           ← Excel → MySQL: чистка и заливка
│   └── analytics.py           ← Графики и таблицы по 10 вопросам
├── data/
│   └── research_data.xlsx     ← Исходная гугл-таблица
├── figures/                   ← Графики (.png), создаются analytics.py
├── specification.md           ← Спецификация БД (концепт + ER + физ. модель)
├── requirements.txt
├── .env.example
└── README.md
```

## Запуск

### 1. Подготовка окружения

```bash
# Виртуальное окружение
python3 -m venv .venv
source .venv/bin/activate

# Зависимости
pip install -r requirements.txt

# Креды БД
cp .env.example .env
# отредактируйте .env, впишите пароль lab_user
```

### 2. Создание БД и пользователя (один раз)

```bash
# Под root MySQL:
sudo mysql -u root -p <<'SQL'
CREATE DATABASE IF NOT EXISTS genetics_lab
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'lab_user'@'localhost'
    IDENTIFIED BY 'ВАШ_ПАРОЛЬ';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, DROP, ALTER, INDEX, REFERENCES
    ON genetics_lab.* TO 'lab_user'@'localhost';
FLUSH PRIVILEGES;
SQL
```

> **Зачем расширенные права?** Только для разработки — чтобы lab_user мог
> создавать таблицы и заливать данные. После загрузки можно отозвать
> лишние привилегии (`REVOKE ... ON genetics_lab.* FROM 'lab_user'@'localhost'`)
> и оставить только `SELECT, INSERT, UPDATE`, как в исходной лабораторной.

### 3. Создание схемы и заливка данных

```bash
# Схема
mysql -u lab_user -p genetics_lab < sql/01_create_schema.sql

# Данные
python scripts/load_data.py
```

### 4. Снятие дампа для git

```bash
mysqldump -u lab_user -p \
    --no-create-info \
    --extended-insert \
    --skip-add-locks \
    genetics_lab > sql/02_insert_data.sql
```

### 5. Аналитика

```bash
# Чистый SQL — 10 запросов:
mysql -u lab_user -p genetics_lab < sql/03_analytics.sql

# Python с графиками:
python scripts/analytics.py
# → результаты в figures/*.png
```

## Схема БД

См. `specification.md` для полной спецификации (концептуальная модель,
ER-диаграмма, физическая модель с типами и ограничениями).

Кратко — 8 таблиц в 3НФ:

- `partner` — организации-партнёры (РДКБ, ДГОИ, НЦЗД, МГНЦ)
- `family` — семьи (40 шт. в данных)
- `patient` — пациенты, привязаны к семье и партнёру
- `clinical_case` — случай открыт для пробанда (диагноз МКБ-10, проект)
- `symptom` — справочник симптомов
- `case_symptom` — связь M:N между случаем и симптомами
- `sequencing_run` — запуск секвенатора (тип, пайплайн, реф. геном)
- `sample` — образец и метрики качества
