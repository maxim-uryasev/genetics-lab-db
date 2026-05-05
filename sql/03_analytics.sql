-- =====================================================================
-- Аналитические запросы по БД genetics_lab — задание 27.3
-- Запуск: mysql -u lab_user -p genetics_lab < sql/03_analytics.sql
-- =====================================================================

USE genetics_lab;

-- ---------------------------------------------------------------------
-- 1. Распределение метрик качества секвенирования
-- ---------------------------------------------------------------------
SELECT
    'mean_coverage'  AS metric,
    ROUND(MIN(mean_coverage), 2) AS min_v,
    ROUND(AVG(mean_coverage), 2) AS avg_v,
    ROUND(MAX(mean_coverage), 2) AS max_v,
    ROUND(STDDEV(mean_coverage), 2) AS std_v
FROM sample
UNION ALL
SELECT 'coverage_pct',
    ROUND(MIN(coverage_pct), 2),  ROUND(AVG(coverage_pct), 2),
    ROUND(MAX(coverage_pct), 2),  ROUND(STDDEV(coverage_pct), 2)
FROM sample
UNION ALL
SELECT 'uniformity_pct',
    ROUND(MIN(uniformity_pct), 2), ROUND(AVG(uniformity_pct), 2),
    ROUND(MAX(uniformity_pct), 2), ROUND(STDDEV(uniformity_pct), 2)
FROM sample
UNION ALL
SELECT 'read_count',
    MIN(read_count), ROUND(AVG(read_count)),
    MAX(read_count), ROUND(STDDEV(read_count))
FROM sample;

-- ---------------------------------------------------------------------
-- 2. Сколько результатов выдано партнёрам
-- ---------------------------------------------------------------------
SELECT
    CASE results_delivered WHEN 1 THEN 'Выдано' ELSE 'Не выдано' END AS status,
    COUNT(*) AS n,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 1) AS pct
FROM sample
GROUP BY results_delivered;

-- ---------------------------------------------------------------------
-- 3. Семьи и доля близкородственных браков
-- ---------------------------------------------------------------------
SELECT
    COUNT(*) AS total_families,
    SUM(consanguineous = TRUE)  AS consanguineous,
    ROUND(SUM(consanguineous = TRUE) * 100.0 / COUNT(*), 1) AS pct_consanguineous
FROM family;

-- ---------------------------------------------------------------------
-- 4. Партнёры × тип секвенирования
-- ---------------------------------------------------------------------
SELECT
    p.name        AS partner,
    sr.seq_type   AS seq_type,
    COUNT(*)      AS n_samples
FROM sample s
JOIN patient pt        ON pt.patient_id = s.patient_id
JOIN partner p         ON p.partner_id  = pt.partner_id
JOIN sequencing_run sr ON sr.run_id     = s.run_id
GROUP BY p.name, sr.seq_type
ORDER BY p.name, sr.seq_type;

-- ---------------------------------------------------------------------
-- 5. Доля просроченных анализов
-- ---------------------------------------------------------------------
SELECT
    SUM(analysis_date >  deadline) AS overdue,
    SUM(analysis_date <= deadline) AS on_time,
    ROUND(SUM(analysis_date > deadline) * 100.0 / COUNT(*), 1) AS pct_overdue
FROM sample
WHERE analysis_date IS NOT NULL AND deadline IS NOT NULL;

-- ---------------------------------------------------------------------
-- 6. Распределение по проектам
-- ---------------------------------------------------------------------
SELECT
    COALESCE(project, 'Не указан') AS project,
    COUNT(*) AS n_cases
FROM clinical_case
GROUP BY project
ORDER BY n_cases DESC;

-- ---------------------------------------------------------------------
-- 7. Соотношение полов и средний возраст пробандов
-- ---------------------------------------------------------------------
SELECT
    sex,
    COUNT(*) AS n,
    ROUND(AVG(TIMESTAMPDIFF(YEAR, birth_date, CURRENT_DATE)), 1) AS avg_age,
    MIN(TIMESTAMPDIFF(YEAR, birth_date, CURRENT_DATE)) AS min_age,
    MAX(TIMESTAMPDIFF(YEAR, birth_date, CURRENT_DATE)) AS max_age
FROM patient
WHERE relation = 'proband'
GROUP BY sex;

-- ---------------------------------------------------------------------
-- 8. Грубая оценка размера вставки (insert size, bp)
-- Формула: (длина_генома × coverage_pct/100 × mean_coverage) / read_count
-- Длина генома человека ~3.1e9 п.о.
-- ---------------------------------------------------------------------
SELECT
    sr.seq_type,
    COUNT(*) AS n,
    ROUND(AVG((3.1e9 * s.coverage_pct/100 * s.mean_coverage) / s.read_count), 1)
        AS avg_insert_bp,
    ROUND(MIN((3.1e9 * s.coverage_pct/100 * s.mean_coverage) / s.read_count), 1)
        AS min_insert_bp,
    ROUND(MAX((3.1e9 * s.coverage_pct/100 * s.mean_coverage) / s.read_count), 1)
        AS max_insert_bp
FROM sample s
JOIN sequencing_run sr ON sr.run_id = s.run_id
WHERE s.read_count IS NOT NULL
  AND s.coverage_pct IS NOT NULL
  AND s.mean_coverage IS NOT NULL
GROUP BY sr.seq_type;

-- ---------------------------------------------------------------------
-- 9. Нагрузка приборов по годам (прибор зашит в run_number)
-- ---------------------------------------------------------------------
SELECT
    SUBSTRING_INDEX(sr.run_number, '-', -1) AS instrument,
    YEAR(s.intake_date) AS year,
    COUNT(*) AS n_samples
FROM sample s
JOIN sequencing_run sr ON sr.run_id = s.run_id
GROUP BY instrument, year
ORDER BY year, instrument;

-- ---------------------------------------------------------------------
-- 10. Заболевания пробандов (МКБ-10)
-- ---------------------------------------------------------------------
SELECT
    icd10,
    COUNT(*) AS n_probands
FROM clinical_case
WHERE icd10 IS NOT NULL
GROUP BY icd10
ORDER BY n_probands DESC;
