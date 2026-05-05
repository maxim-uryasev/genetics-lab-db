"""
Аналитика по БД genetics_lab — задание 27.3.

Отвечает на 10 вопросов: распределение метрик качества, доля
близкородственных браков, нагрузка приборов, типы заболеваний и т.д.
Графики сохраняются в figures/, текстовые ответы печатаются в консоль.

Запуск:
    python scripts/analytics.py
"""

import os
import sys
from pathlib import Path

import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from sqlalchemy import create_engine
from dotenv import load_dotenv

# ---------- Конфигурация ----------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
FIGURES_DIR = PROJECT_ROOT / "figures"
FIGURES_DIR.mkdir(exist_ok=True)
load_dotenv(PROJECT_ROOT / ".env")

DB_USER = os.getenv("DB_USER", "lab_user")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = os.getenv("DB_PORT", "3306")
DB_NAME = os.getenv("DB_NAME", "genetics_lab")

if not DB_PASSWORD:
    sys.exit("❌ DB_PASSWORD не задан в .env")

CONN_URL = (
    f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}"
    f"@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
)

# Стиль графиков
sns.set_theme(style="whitegrid", palette="deep")
plt.rcParams["figure.figsize"] = (10, 6)
plt.rcParams["font.size"] = 11
plt.rcParams["axes.titlesize"] = 13
plt.rcParams["axes.titleweight"] = "bold"

# Поддержка кириллицы в matplotlib (DejaVu Sans есть на Ubuntu по умолчанию)
plt.rcParams["font.family"] = "DejaVu Sans"


def section(num, title):
    """Печатает заголовок секции."""
    print(f"\n{'='*70}\n{num}. {title}\n{'='*70}")


def save_fig(name, fig=None):
    """Сохраняет текущую фигуру в figures/<name>.png."""
    path = FIGURES_DIR / f"{name}.png"
    (fig or plt).savefig(path, dpi=120, bbox_inches="tight")
    plt.close()
    print(f"  → график: {path.relative_to(PROJECT_ROOT)}")


def main():
    engine = create_engine(CONN_URL, future=True)

    # ============================================================
    # 1. Распределение метрик качества секвенирования
    # ============================================================
    section(1, "Распределение метрик качества секвенирования")

    q1 = pd.read_sql(
        """
        SELECT mean_coverage, coverage_pct, uniformity_pct, read_count
        FROM sample
        """,
        engine,
    )
    print(q1.describe().round(2))

    fig, axes = plt.subplots(2, 2, figsize=(12, 8))
    metrics = [
        ("mean_coverage", "Средняя глубина покрытия (X)"),
        ("coverage_pct", "Покрытие, %"),
        ("uniformity_pct", "Униформность, %"),
        ("read_count", "Количество прочтений"),
    ]
    for ax, (col, label) in zip(axes.flat, metrics):
        sns.histplot(q1[col].dropna(), kde=True, ax=ax, bins=20)
        ax.set_title(label)
        ax.set_xlabel("")
    fig.suptitle("Распределения метрик качества (n=120)", fontsize=14, y=1.02)
    fig.tight_layout()
    save_fig("01_quality_metrics", fig)

    # ============================================================
    # 2. Сколько результатов выдано партнёрам
    # ============================================================
    section(2, "Результаты, выданные партнёрам")

    q2 = pd.read_sql(
        """
        SELECT
            results_delivered,
            COUNT(*) AS n
        FROM sample
        GROUP BY results_delivered
        """,
        engine,
    )
    q2["label"] = q2["results_delivered"].map({1: "Выдано", 0: "Не выдано"})
    total = q2["n"].sum()
    q2["share, %"] = (q2["n"] / total * 100).round(1)
    print(q2[["label", "n", "share, %"]].to_string(index=False))

    plt.figure(figsize=(7, 7))
    plt.pie(
        q2["n"], labels=q2["label"], autopct="%1.1f%%",
        colors=sns.color_palette("Set2"), startangle=90,
        wedgeprops={"edgecolor": "white", "linewidth": 2},
    )
    plt.title(f"Выдача результатов партнёрам (n={total})")
    save_fig("02_results_delivered")

    # ============================================================
    # 3. Сколько семей и какова доля близкородственных браков
    # ============================================================
    section(3, "Семьи и близкородственные браки")

    q3 = pd.read_sql(
        """
        SELECT
            COUNT(*) AS total_families,
            SUM(consanguineous = TRUE)  AS consanguineous,
            SUM(consanguineous = FALSE OR consanguineous IS NULL) AS not_consanguineous
        FROM family
        """,
        engine,
    ).iloc[0]
    print(f"  Всего семей:                 {q3.total_families}")
    print(f"  Близкородственных:           {q3.consanguineous} "
          f"({q3.consanguineous/q3.total_families*100:.1f}%)")
    print(f"  Без близкородственного брака:{q3.not_consanguineous}")

    plt.figure(figsize=(6, 6))
    plt.pie(
        [q3.consanguineous, q3.not_consanguineous],
        labels=["Близкородственный", "Не близкородственный"],
        autopct="%1.1f%%",
        colors=["#e76f51", "#2a9d8f"],
        startangle=90,
        wedgeprops={"edgecolor": "white", "linewidth": 2},
    )
    plt.title(f"Близкородственные браки в семьях (n={q3.total_families})")
    save_fig("03_consanguineous")

    # ============================================================
    # 4. Соотношение типов исследований и вклад партнёров
    # ============================================================
    section(4, "Соотношение типов исследований и вклад партнёров")

    q4 = pd.read_sql(
        """
        SELECT
            p.name           AS partner,
            sr.seq_type      AS seq_type,
            COUNT(*)         AS n
        FROM sample s
        JOIN patient pt        ON pt.patient_id = s.patient_id
        JOIN partner p         ON p.partner_id  = pt.partner_id
        JOIN sequencing_run sr ON sr.run_id     = s.run_id
        GROUP BY p.name, sr.seq_type
        ORDER BY p.name, sr.seq_type
        """,
        engine,
    )
    pivot = q4.pivot(index="partner", columns="seq_type", values="n").fillna(0)
    pivot["Всего"] = pivot.sum(axis=1)
    print(pivot.astype(int))

    fig, axes = plt.subplots(1, 2, figsize=(14, 6))

    # Левый — общее соотношение типов
    type_totals = q4.groupby("seq_type")["n"].sum()
    axes[0].pie(
        type_totals, labels=type_totals.index, autopct="%1.1f%%",
        colors=sns.color_palette("Set2"), startangle=90,
        wedgeprops={"edgecolor": "white", "linewidth": 2},
    )
    axes[0].set_title("Соотношение типов секвенирования")

    # Правый — вклад партнёров с разбивкой по типам
    pivot_no_total = pivot.drop(columns="Всего")
    pivot_no_total.plot(
        kind="bar", stacked=True, ax=axes[1],
        color=sns.color_palette("Set2"),
    )
    axes[1].set_title("Вклад партнёров и заказанные типы исследований")
    axes[1].set_xlabel("Партнёр")
    axes[1].set_ylabel("Кол-во образцов")
    axes[1].legend(title="Тип секвенирования")
    axes[1].tick_params(axis="x", rotation=0)

    fig.tight_layout()
    save_fig("04_seq_types_and_partners", fig)

    # ============================================================
    # 5. Доля просроченных анализов
    # ============================================================
    section(5, "Просроченные анализы")

    q5 = pd.read_sql(
        """
        SELECT
            SUM(analysis_date > deadline) AS overdue,
            SUM(analysis_date <= deadline) AS on_time,
            SUM(analysis_date IS NULL OR deadline IS NULL) AS unknown,
            COUNT(*) AS total
        FROM sample
        """,
        engine,
    ).iloc[0]
    overdue = int(q5.overdue or 0)
    on_time = int(q5.on_time or 0)
    total = int(q5.total)
    print(f"  Всего образцов: {total}")
    print(f"  Сделано в срок (analysis_date ≤ deadline):  {on_time} "
          f"({on_time/total*100:.1f}%)")
    print(f"  Просрочено   (analysis_date > deadline):    {overdue} "
          f"({overdue/total*100:.1f}%)")
    print(f"  Не определено (нет даты):                   {int(q5.unknown or 0)}")

    plt.figure(figsize=(6, 6))
    plt.pie(
        [on_time, overdue],
        labels=["В срок", "Просрочено"],
        autopct="%1.1f%%",
        colors=["#2a9d8f", "#e76f51"],
        startangle=90,
        wedgeprops={"edgecolor": "white", "linewidth": 2},
    )
    plt.title("Соблюдение дедлайнов анализа")
    save_fig("05_overdue")

    # ============================================================
    # 6. Распределение анализов по проектам
    # ============================================================
    section(6, "Анализы по проектам")

    q6 = pd.read_sql(
        """
        SELECT
            COALESCE(cc.project, 'Не указан') AS project,
            COUNT(*) AS n_samples
        FROM sample s
        JOIN patient pt        ON pt.patient_id = s.patient_id
        LEFT JOIN clinical_case cc ON cc.proband_id = pt.patient_id
        WHERE pt.relation = 'proband'  -- считаем только пробандов
        GROUP BY cc.project
        ORDER BY n_samples DESC
        """,
        engine,
    )
    print(q6.to_string(index=False))

    plt.figure(figsize=(9, 5))
    sns.barplot(data=q6, x="project", y="n_samples", palette="viridis")
    plt.title("Распределение случаев по проектам (только пробанды)")
    plt.xlabel("Проект")
    plt.ylabel("Количество случаев")
    for i, v in enumerate(q6["n_samples"]):
        plt.text(i, v + 0.3, str(v), ha="center", fontweight="bold")
    save_fig("06_projects")

    # ============================================================
    # 7. Соотношение полов и возраст пробандов
    # ============================================================
    section(7, "Пол и возраст пробандов")

    q7 = pd.read_sql(
        """
        SELECT
            sex,
            TIMESTAMPDIFF(YEAR, birth_date, CURRENT_DATE) AS age
        FROM patient
        WHERE relation = 'proband'
        """,
        engine,
    )
    sex_dist = q7["sex"].value_counts()
    print(f"Соотношение полов:")
    for sx, n in sex_dist.items():
        label = "Женский (XX)" if sx == "XX" else "Мужской (XY)"
        print(f"  {label}: {n} ({n/len(q7)*100:.1f}%)")
    print(f"\nВозраст (лет):")
    print(q7["age"].describe().round(1))

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))

    axes[0].pie(
        sex_dist, labels=[f"{s}" for s in sex_dist.index],
        autopct="%1.1f%%",
        colors=["#f4a261", "#264653"],
        startangle=90,
        wedgeprops={"edgecolor": "white", "linewidth": 2},
    )
    axes[0].set_title(f"Соотношение полов пробандов (n={len(q7)})")

    sns.histplot(
        data=q7, x="age", hue="sex", multiple="stack",
        bins=15, ax=axes[1], palette=["#f4a261", "#264653"],
    )
    axes[1].set_title("Распределение возраста пробандов")
    axes[1].set_xlabel("Возраст, лет")
    axes[1].set_ylabel("Количество")

    fig.tight_layout()
    save_fig("07_sex_age", fig)

    # ============================================================
    # 8. Грубая оценка размера вставки (insert size)
    # ============================================================
    section(8, "Размер вставки (insert size)")

    # Insert size ≈ (длина генома × средняя глубина) / количество прочтений
    # длина генома человека ~3.1 × 10^9 п.о., скорректирована на покрытие
    # т.к. coverage_pct это % покрытых баз, эффективный геном = 3.1e9 * coverage_pct/100
    print("Формула:  insert_size ≈ (3.1e9 × coverage_pct/100 × mean_coverage) / read_count")
    print()

    q8 = pd.read_sql(
        """
        SELECT
            sr.seq_type,
            (3.1e9 * s.coverage_pct/100 * s.mean_coverage) / s.read_count
                AS insert_size_bp
        FROM sample s
        JOIN sequencing_run sr ON sr.run_id = s.run_id
        WHERE s.read_count IS NOT NULL
          AND s.coverage_pct IS NOT NULL
          AND s.mean_coverage IS NOT NULL
        """,
        engine,
    )
    print("Оценочный размер вставки (медиана) по типам:")
    print(q8.groupby("seq_type")["insert_size_bp"].describe().round(1))

    print("""
Сравнение с техническими возможностями:
  - Illumina MiSeq (WGS, WGBS): фактическая длина прочтения 150–300 bp,
    типичный insert size парного чтения 300–800 bp
  - ONT (MinION):                длина прочтения от ~1 kb до >100 kb
""")

    plt.figure(figsize=(10, 6))
    sns.boxplot(data=q8, x="seq_type", y="insert_size_bp", palette="Set2")
    sns.stripplot(data=q8, x="seq_type", y="insert_size_bp",
                  color="black", alpha=0.4, size=4)
    plt.yscale("log")
    plt.title("Грубая оценка размера вставки по типам секвенирования\n"
              "(шкала логарифмическая)")
    plt.xlabel("Тип секвенирования")
    plt.ylabel("Insert size, bp (log)")
    save_fig("08_insert_size")

    # ============================================================
    # 9. Нагрузка приборов
    # ============================================================
    section(9, "Нагрузка приборов")

    # Прибор зашит в run_number: 'YYYY-NNNN-Прибор' → берём последний компонент
    q9 = pd.read_sql(
        """
        SELECT
            SUBSTRING_INDEX(sr.run_number, '-', -1) AS instrument,
            YEAR(s.intake_date)                      AS year,
            COUNT(*)                                 AS n_samples
        FROM sample s
        JOIN sequencing_run sr ON sr.run_id = s.run_id
        GROUP BY instrument, year
        ORDER BY year, instrument
        """,
        engine,
    )
    pivot9 = q9.pivot(index="year", columns="instrument", values="n_samples").fillna(0).astype(int)
    pivot9["Всего"] = pivot9.sum(axis=1)
    print("Образцов по прибору и году поступления:")
    print(pivot9)

    plt.figure(figsize=(10, 6))
    pivot9.drop(columns="Всего").plot(
        kind="bar", stacked=False, ax=plt.gca(),
        color=sns.color_palette("Set2"),
    )
    plt.title("Нагрузка приборов по годам (по дате поступления образца)")
    plt.xlabel("Год")
    plt.ylabel("Количество образцов")
    plt.xticks(rotation=0)
    plt.legend(title="Прибор")
    save_fig("09_instruments_load")

    # ============================================================
    # 10. Сколько пробандов с какими заболеваниями
    # ============================================================
    section(10, "Заболевания пробандов")

    q10 = pd.read_sql(
        """
        SELECT
            cc.icd10            AS icd10,
            COUNT(*)            AS n_probands
        FROM clinical_case cc
        GROUP BY cc.icd10
        ORDER BY n_probands DESC
        """,
        engine,
    )

    # Расшифровки МКБ-10 (минимальные, для отчёта)
    icd_descriptions = {
        "Q85.0": "Нейрофиброматоз (не злокачественный)",
        "E84.0": "Кистозный фиброз с лёгочными проявлениями",
        "E70.0": "Классическая фенилкетонурия",
        "G11.3": "Мозжечковая атаксия с дефектом репарации ДНК",
        "Q87.2": "Синдромы с преимуществ. поражением конечностей",
        "Q87.3": "Синдромы врождённых аномалий с гигантизмом",
    }
    q10["disease"] = q10["icd10"].map(icd_descriptions).fillna("—")
    print(q10.to_string(index=False))

    plt.figure(figsize=(11, 6))
    bars = sns.barplot(
        data=q10, x="icd10", y="n_probands", palette="rocket_r",
    )
    plt.title("Распределение пробандов по предполагаемым диагнозам (МКБ-10)")
    plt.xlabel("Код МКБ-10")
    plt.ylabel("Количество пробандов")
    for i, (n, desc) in enumerate(zip(q10["n_probands"], q10["disease"])):
        plt.text(i, n + 0.3, str(n), ha="center", fontweight="bold")
    # Легенда с расшифровками
    legend_text = "\n".join(
        f"{r['icd10']} — {r['disease']}" for _, r in q10.iterrows()
    )
    plt.gcf().text(
        0.98, 0.5, legend_text, fontsize=9, va="center",
        ha="left", bbox=dict(boxstyle="round", facecolor="#f5f5f5", alpha=0.8),
    )
    plt.subplots_adjust(right=0.65)
    save_fig("10_diseases")

    print("\n" + "="*70)
    print("✓ Аналитика завершена. Все графики сохранены в figures/")
    print("="*70)


if __name__ == "__main__":
    main()
