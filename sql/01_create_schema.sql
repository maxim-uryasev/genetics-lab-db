-- =====================================================================
-- Схема БД "Медико-генетическая лаборатория"
-- Реализация спецификации (8 таблиц), 3НФ
-- Целевая СУБД: MySQL 8.4 LTS
-- =====================================================================

-- Используем БД (предполагается, что она уже создана)
USE genetics_lab;

-- На всякий случай удаляем таблицы в обратном порядке зависимостей
SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS sample;
DROP TABLE IF EXISTS sequencing_run;
DROP TABLE IF EXISTS case_symptom;
DROP TABLE IF EXISTS symptom;
DROP TABLE IF EXISTS clinical_case;
DROP TABLE IF EXISTS patient;
DROP TABLE IF EXISTS family;
DROP TABLE IF EXISTS partner;
SET FOREIGN_KEY_CHECKS = 1;

-- ---------------------------------------------------------------------
-- 1. partner — организации-партнёры (РДКБ, ДГОИ, НЦЗД, МГНЦ)
-- ---------------------------------------------------------------------
CREATE TABLE partner (
    partner_id  TINYINT UNSIGNED NOT NULL AUTO_INCREMENT,
    name        VARCHAR(50)      NOT NULL,
    PRIMARY KEY (partner_id),
    UNIQUE KEY uq_partner_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Организации-партнёры, направляющие пациентов на исследование';

-- ---------------------------------------------------------------------
-- 2. family — семьи (по 1 записи на семью; флаг близкородственного брака)
-- ---------------------------------------------------------------------
CREATE TABLE family (
    family_id       SMALLINT UNSIGNED NOT NULL AUTO_INCREMENT,
    consanguineous  BOOLEAN           NULL DEFAULT FALSE
                    COMMENT 'Близкородственный брак между родителями',
    PRIMARY KEY (family_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Семьи: по одной записи, объединяет пробанда и родителей';

-- ---------------------------------------------------------------------
-- 3. patient — пациенты (физические лица)
-- ---------------------------------------------------------------------
CREATE TABLE patient (
    patient_id   INT UNSIGNED      NOT NULL AUTO_INCREMENT,
    family_id    SMALLINT UNSIGNED NOT NULL,
    partner_id   TINYINT UNSIGNED  NOT NULL,
    last_name    VARCHAR(50)       NOT NULL,
    first_name   VARCHAR(50)       NOT NULL,
    middle_name  VARCHAR(50)       NULL,
    sex          ENUM('XY','XX')   NOT NULL
                 COMMENT 'Биологический пол по кариотипу',
    birth_date   DATE              NOT NULL,
    relation     ENUM('proband','mother','father') NOT NULL
                 COMMENT 'Роль пациента в семье',
    PRIMARY KEY (patient_id),
    UNIQUE KEY uq_family_relation (family_id, relation)
        COMMENT 'В семье ровно один пробанд, одна мать, один отец',
    KEY idx_patient_name (last_name, first_name),
    CONSTRAINT fk_patient_family
        FOREIGN KEY (family_id)  REFERENCES family(family_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_patient_partner
        FOREIGN KEY (partner_id) REFERENCES partner(partner_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_patient_birth
        CHECK (birth_date BETWEEN '1900-01-01' AND '2100-12-31')
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Пациенты — пробанды и их родители';

-- ---------------------------------------------------------------------
-- 4. clinical_case — клинические случаи (только для пробандов)
-- ---------------------------------------------------------------------
CREATE TABLE clinical_case (
    case_id       INT UNSIGNED NOT NULL AUTO_INCREMENT,
    proband_id    INT UNSIGNED NOT NULL,
    icd10         VARCHAR(7)   NULL
                  COMMENT 'Код предполагаемого диагноза по МКБ-10',
    chart_number  VARCHAR(20)  NULL
                  COMMENT 'Номер амбулаторной карты партнёра',
    project       ENUM('Новообразования','Скрининг','Эпигенетика') NULL,
    PRIMARY KEY (case_id),
    UNIQUE KEY uq_case_proband (proband_id)
        COMMENT 'У одного пробанда — один случай',
    CONSTRAINT fk_case_proband
        FOREIGN KEY (proband_id) REFERENCES patient(patient_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT chk_case_icd10
        CHECK (icd10 IS NULL OR icd10 REGEXP '^[A-Z][0-9]{2}(\\.[0-9])?$')
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Клинические случаи: открываются для пробанда';

-- ---------------------------------------------------------------------
-- 5. symptom — справочник фенотипических проявлений
-- ---------------------------------------------------------------------
CREATE TABLE symptom (
    symptom_id  SMALLINT UNSIGNED NOT NULL AUTO_INCREMENT,
    name        VARCHAR(100)      NOT NULL,
    PRIMARY KEY (symptom_id),
    UNIQUE KEY uq_symptom_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Справочник симптомов / фенотипических признаков';

-- ---------------------------------------------------------------------
-- 6. case_symptom — связь M:N между случаем и симптомами
-- ---------------------------------------------------------------------
CREATE TABLE case_symptom (
    case_id     INT UNSIGNED      NOT NULL,
    symptom_id  SMALLINT UNSIGNED NOT NULL,
    PRIMARY KEY (case_id, symptom_id),
    KEY idx_cs_symptom (symptom_id),
    CONSTRAINT fk_cs_case
        FOREIGN KEY (case_id)    REFERENCES clinical_case(case_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_cs_symptom
        FOREIGN KEY (symptom_id) REFERENCES symptom(symptom_id)
        ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Связующая таблица: какие симптомы у какого случая';

-- ---------------------------------------------------------------------
-- 7. sequencing_run — запуски секвенатора
-- ---------------------------------------------------------------------
CREATE TABLE sequencing_run (
    run_id            SMALLINT UNSIGNED NOT NULL AUTO_INCREMENT,
    run_number        VARCHAR(20)       NOT NULL
                      COMMENT 'Идентификатор запуска: YYYY-NNNN-Прибор',
    seq_type          ENUM('WGS','WGBS','ONT')                  NOT NULL,
    pipeline          ENUM('gatk','bismark','dorado+modkit')    NOT NULL,
    reference_genome  ENUM('hg19','hg38','hg38bs','T2T')        NOT NULL,
    PRIMARY KEY (run_id),
    UNIQUE KEY uq_run_number_seqtype (run_number, seq_type)
        COMMENT 'На одном приборе за один день могут быть разные типы библиотек'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Запуски секвенатора: тип, пайплайн, референс';

-- ---------------------------------------------------------------------
-- 8. sample — образцы / результаты секвенирования
-- ---------------------------------------------------------------------
CREATE TABLE sample (
    sample_id          INT UNSIGNED      NOT NULL AUTO_INCREMENT
                       COMMENT 'УИН1 — внутренний идентификатор образца',
    external_uuid      CHAR(36)          NOT NULL
                       COMMENT 'УИН2 — UUID партнёра',
    patient_id         INT UNSIGNED      NOT NULL,
    run_id             SMALLINT UNSIGNED NOT NULL,
    intake_date        DATE              NOT NULL,
    seq_date           DATE              NULL,
    analysis_date      DATE              NULL,
    deadline           DATE              NULL,
    results_date       DATE              NULL,
    file_path          VARCHAR(255)      NOT NULL,
    mean_coverage      DECIMAL(7,4)      NULL,
    coverage_pct       DECIMAL(5,2)      NULL,
    read_count         BIGINT UNSIGNED   NULL,
    uniformity_pct     DECIMAL(5,2)      NULL,
    results_delivered  BOOLEAN           NOT NULL DEFAULT FALSE,
    PRIMARY KEY (sample_id),
    UNIQUE KEY uq_sample_uuid (external_uuid),
    KEY idx_sample_patient (patient_id),
    KEY idx_sample_intake  (intake_date),
    KEY idx_sample_run     (run_id),
    CONSTRAINT fk_sample_patient
        FOREIGN KEY (patient_id) REFERENCES patient(patient_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_sample_run
        FOREIGN KEY (run_id)     REFERENCES sequencing_run(run_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_sample_mean_coverage
        CHECK (mean_coverage  IS NULL OR mean_coverage >= 0),
    CONSTRAINT chk_sample_coverage_pct
        CHECK (coverage_pct   IS NULL OR (coverage_pct   BETWEEN 0 AND 100)),
    CONSTRAINT chk_sample_uniformity
        CHECK (uniformity_pct IS NULL OR (uniformity_pct BETWEEN 0 AND 100))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Образцы и метрики качества секвенирования';
