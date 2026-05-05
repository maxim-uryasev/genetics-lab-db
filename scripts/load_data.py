"""
Загрузка данных из Excel в БД genetics_lab.

Читает data/research_data.xlsx, нормализует данные согласно спецификации БД
(8 таблиц, 3НФ) и заливает в MySQL через SQLAlchemy.

Запуск:
    python scripts/load_data.py

Перед запуском убедиться, что:
    1. Схема БД создана: mysql ... < sql/01_create_schema.sql
    2. В .env прописаны креды: DB_USER, DB_PASSWORD, DB_HOST, DB_PORT, DB_NAME
"""

import os
import sys
import re
from pathlib import Path
import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

# ---------- Конфигурация ----------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXCEL_PATH = PROJECT_ROOT / "data" / "research_data.xlsx"
load_dotenv(PROJECT_ROOT / ".env")

DB_USER = os.getenv("DB_USER", "lab_user")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = os.getenv("DB_PORT", "3306")
DB_NAME = os.getenv("DB_NAME", "genetics_lab")

if not DB_PASSWORD:
    sys.exit("❌ DB_PASSWORD не задан. Создайте файл .env (см. .env.example)")

CONN_URL = (
    f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}"
    f"@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
)


# ---------- Утилиты конвертации ----------
def to_db_date(val):
    """Любое pandas-значение даты → datetime.date или None."""
    if pd.isna(val):
        return None
    return pd.Timestamp(val).date()


def parse_full_name(fio):
    """
    Разбирает ФИО на фамилию, имя, отчество.
    В исходных данных встречаются форматы:
        'Адам Арсеньевич Белов' (Имя Отчество Фамилия)
        'Богданова Элеонора Степановна' (Фамилия Имя Отчество)
        'г-жа Полякова Елизавета Робертовна' (с титулом)
        'г-н Дементьев Ульян Афанасьевич'
    """
    if pd.isna(fio):
        return None, None, None

    # Убираем титулы
    fio = re.sub(r"^(г-н|г-жа)\s+", "", fio.strip())
    parts = fio.split()
    if len(parts) != 3:
        # Не наш формат — кладём в имя как есть
        return None, fio, None

    # Эвристика: отчества кончаются на -вич/-вна/-ьич/-инична и т.п.
    patronym_pattern = re.compile(
        r"(вич|вна|ьич|ична|инична)$", re.IGNORECASE
    )

    # Если третья часть похожа на отчество → формат Фамилия Имя Отчество
    if patronym_pattern.search(parts[2]):
        return parts[0], parts[1], parts[2]
    # Если вторая часть похожа на отчество → формат Имя Отчество Фамилия
    if patronym_pattern.search(parts[1]):
        return parts[2], parts[0], parts[1]
    # Фолбэк
    return parts[0], parts[1], parts[2]


def normalize_chart_number(val):
    """Номер карты приходит в разных форматах: '261/2018', '2.018000868E9', NaN."""
    if pd.isna(val):
        return None
    if isinstance(val, (int, float)):
        # Числа в научной нотации возвращаем как целое
        return str(int(val))
    return str(val).strip()


def parse_phenotype(text_val):
    """
    Превращает 'ЗПРР, café au lait macules, café au lait macules' в множество
    {'ЗПРР', 'café au lait macules'}. Удаляет дубли.
    """
    if pd.isna(text_val) or not str(text_val).strip():
        return set()
    parts = [p.strip() for p in str(text_val).split(",") if p.strip()]
    return set(parts)


# ---------- Маппинги для нормализации ----------
RELATION_MAP = {"пробанд": "proband", "мать": "mother", "отец": "father"}


def map_pipeline(raw):
    # В исходниках 'dorado+modkit' / 'bismark' / 'gatk' — совпадает с ENUM
    return raw


# ---------- Основной поток загрузки ----------
def load_dataframe():
    df = pd.read_excel(EXCEL_PATH, sheet_name="Данные")
    print(f"✓ Прочитано {len(df)} строк из {EXCEL_PATH.name}")
    return df


def main():
    df = load_dataframe()
    engine = create_engine(CONN_URL, future=True)

    # Чистим существующие данные (на случай повторного запуска)
    with engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        for tbl in [
            "sample", "case_symptom", "clinical_case",
            "patient", "family", "sequencing_run",
            "symptom", "partner",
        ]:
            conn.execute(text(f"TRUNCATE TABLE {tbl}"))
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
    print("✓ Таблицы очищены")

    # ---------- 1. partner ----------
    partners = sorted(df["Партнер"].dropna().unique())
    with engine.begin() as conn:
        for name in partners:
            conn.execute(
                text("INSERT INTO partner (name) VALUES (:n)"), {"n": name}
            )
    partner_id_map = dict(
        engine.connect().execute(
            text("SELECT name, partner_id FROM partner")
        ).all()
    )
    print(f"✓ partner: {len(partner_id_map)} записей")

    # ---------- 2. family ----------
    # Извлекаем близкородственный брак: он в исходнике у родителей (FALSE/TRUE),
    # но логически это атрибут семьи. Берём максимум по семье (если хоть у
    # одного родителя TRUE — считаем семью близкородственной).
    fam_consang = (
        df.groupby("Семья")["Близкородственный брак"]
        .apply(lambda s: bool(s.dropna().max()) if s.dropna().size else None)
        .to_dict()
    )

    with engine.begin() as conn:
        for fam_xlsx_id in sorted(fam_consang):
            val = fam_consang[fam_xlsx_id]
            # Явно приводим к нативному Python-типу, чтобы избежать сюрпризов
            # с numpy.bool_ / numpy.int64 в драйвере БД
            py_val = None if val is None else bool(val)
            conn.execute(
                text(
                    "INSERT INTO family (consanguineous) VALUES (:c)"
                ),
                {"c": py_val},
            )
    # Excel-id семьи (0..39) ↔ DB family_id (1..40). Сохраняем биекцию.
    family_id_map = {
        xid: dbid for xid, dbid in zip(
            sorted(fam_consang),
            range(1, len(fam_consang) + 1),
        )
    }
    print(f"✓ family: {len(family_id_map)} записей")

    # ---------- 3. patient ----------
    # Строим внутренний xlsx_patient_id → db patient_id, сохранив порядок
    patient_id_map = {}
    with engine.begin() as conn:
        for _, row in df.iterrows():
            last, first, middle = parse_full_name(row["ФИО"])
            res = conn.execute(
                text(
                    """
                    INSERT INTO patient
                        (family_id, partner_id,
                         last_name, first_name, middle_name,
                         sex, birth_date, relation)
                    VALUES
                        (:family_id, :partner_id,
                         :last, :first, :middle,
                         :sex, :bdate, :relation)
                    """
                ),
                {
                    "family_id": family_id_map[row["Семья"]],
                    "partner_id": partner_id_map[row["Партнер"]],
                    "last": last or "—",
                    "first": first or "—",
                    "middle": middle,
                    "sex": row["Пол"],
                    "bdate": to_db_date(row["Дата рождения"]),
                    "relation": RELATION_MAP[row["Степень родства"]],
                },
            )
            patient_id_map[row["Пациент"]] = res.lastrowid
    print(f"✓ patient: {len(patient_id_map)} записей")

    # ---------- 4. clinical_case (только для пробандов) ----------
    probands = df[df["Степень родства"] == "пробанд"]
    case_id_map = {}  # xlsx_patient_id → case_id
    with engine.begin() as conn:
        for _, row in probands.iterrows():
            res = conn.execute(
                text(
                    """
                    INSERT INTO clinical_case
                        (proband_id, icd10, chart_number, project)
                    VALUES (:p, :icd, :chart, :proj)
                    """
                ),
                {
                    "p": patient_id_map[row["Пациент"]],
                    "icd": row["Предполагаемый диагноз"]
                    if pd.notna(row["Предполагаемый диагноз"]) else None,
                    "chart": normalize_chart_number(row["Номер карты"]),
                    "proj": row["Проект"]
                    if pd.notna(row["Проект"]) else None,
                },
            )
            case_id_map[row["Пациент"]] = res.lastrowid
    print(f"✓ clinical_case: {len(case_id_map)} записей")

    # ---------- 5. symptom ----------
    all_symptoms = set()
    for _, row in probands.iterrows():
        all_symptoms |= parse_phenotype(row["Фенотип"])
    # Также добавим 'здоров' для родителей (в задании они тоже описаны)
    all_symptoms.add("здоров")

    with engine.begin() as conn:
        for sname in sorted(all_symptoms):
            conn.execute(
                text("INSERT INTO symptom (name) VALUES (:n)"),
                {"n": sname},
            )
    symptom_id_map = dict(
        engine.connect().execute(
            text("SELECT name, symptom_id FROM symptom")
        ).all()
    )
    print(f"✓ symptom: {len(symptom_id_map)} записей")

    # ---------- 6. case_symptom ----------
    rows_to_insert = []
    for _, row in probands.iterrows():
        case_id = case_id_map[row["Пациент"]]
        for sname in parse_phenotype(row["Фенотип"]):
            rows_to_insert.append(
                {"c": case_id, "s": symptom_id_map[sname]}
            )
    with engine.begin() as conn:
        for r in rows_to_insert:
            conn.execute(
                text(
                    "INSERT INTO case_symptom (case_id, symptom_id) "
                    "VALUES (:c, :s)"
                ),
                r,
            )
    print(f"✓ case_symptom: {len(rows_to_insert)} связей")

    # ---------- 7. sequencing_run ----------
    # На одном приборе за один run могут быть разные типы библиотек
    # (например, MiSeq делает и WGS-bismark, и WGBS), поэтому уникальный
    # запуск идентифицируется парой (Номер запуска, Тип секвенирования).
    runs = (
        df[["Номер запуска", "Тип секвенирования",
            "Пайплайн анализа", "Референсный геном"]]
        .drop_duplicates()
        .sort_values(["Номер запуска", "Тип секвенирования"])
    )
    run_id_map = {}  # (run_number, seq_type) → run_id
    with engine.begin() as conn:
        for _, row in runs.iterrows():
            res = conn.execute(
                text(
                    """
                    INSERT INTO sequencing_run
                        (run_number, seq_type, pipeline, reference_genome)
                    VALUES (:n, :t, :p, :r)
                    """
                ),
                {
                    "n": row["Номер запуска"],
                    "t": row["Тип секвенирования"],
                    "p": row["Пайплайн анализа"],
                    "r": row["Референсный геном"],
                },
            )
            run_id_map[(row["Номер запуска"], row["Тип секвенирования"])] = (
                res.lastrowid
            )
    print(f"✓ sequencing_run: {len(run_id_map)} записей")

    # ---------- 8. sample ----------
    sample_count = 0
    with engine.begin() as conn:
        for _, row in df.iterrows():
            conn.execute(
                text(
                    """
                    INSERT INTO sample
                        (external_uuid, patient_id, run_id,
                         intake_date, seq_date, analysis_date,
                         deadline, results_date, file_path,
                         mean_coverage, coverage_pct, read_count,
                         uniformity_pct, results_delivered)
                    VALUES
                        (:uuid, :pid, :rid,
                         :intake, :seq, :analysis,
                         :dl, :res_d, :path,
                         :mcov, :cov_pct, :reads,
                         :uni, :delivered)
                    """
                ),
                {
                    "uuid": row["УИН2"],
                    "pid": patient_id_map[row["Пациент"]],
                    "rid": run_id_map[
                        (row["Номер запуска"], row["Тип секвенирования"])
                    ],
                    "intake":   to_db_date(row["Дата поступления"]),
                    "seq":      to_db_date(row["Дата секвенирования"]),
                    "analysis": to_db_date(row["Дата анализа"]),
                    "dl":       to_db_date(row["Дедлайн"]),
                    "res_d":    None,  # в исходнике нет даты выдачи, только флаг
                    "path":     row["Путь к файлам"],
                    "mcov":     row["Средняя глубина покрытия"]
                                if pd.notna(row["Средняя глубина покрытия"])
                                else None,
                    "cov_pct":  row["Покрытие"]
                                if pd.notna(row["Покрытие"]) else None,
                    "reads":    int(row["Количество прочтений"])
                                if pd.notna(row["Количество прочтений"])
                                else None,
                    "uni":      row["Униформность"]
                                if pd.notna(row["Униформность"]) else None,
                    "delivered": bool(row["Выданы результаты партнерам"]),
                },
            )
            sample_count += 1
    print(f"✓ sample: {sample_count} записей")

    print("\n🎉 Загрузка завершена успешно!")


if __name__ == "__main__":
    main()
