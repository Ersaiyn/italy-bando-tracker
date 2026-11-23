-- schema_v2.sql — MVP schema, Italy program tracker
BEGIN;

-- ===== Общие типы =====
CREATE DOMAIN applicant_group_t AS TEXT
    CHECK (VALUE IN ('all', 'eu_and_equivalent', 'non_eu_abroad', 'unknown'));

CREATE DOMAIN payer_category_t AS TEXT
    CHECK (VALUE IN ('all', 'italy_tax_resident', 'foreign_tax_resident', 'unknown'));

CREATE DOMAIN verification_status_t AS TEXT
    CHECK (VALUE IN ('draft', 'verified', 'needs_review', 'rejected'));

-- ===== Каталог =====
CREATE TABLE universities (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name       TEXT NOT NULL UNIQUE,
    city       TEXT NOT NULL,
    type       TEXT NOT NULL CHECK (type IN ('public', 'private')),
    website    TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE programs (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id BIGINT NOT NULL REFERENCES universities(id),
    name          TEXT NOT NULL,
    level         TEXT NOT NULL CHECK (level IN ('bachelor', 'master', 'single_cycle')),
    language      TEXT NOT NULL DEFAULT 'en' CHECK (language IN ('en', 'it', 'mixed')),
    city          TEXT NOT NULL,
    official_code TEXT,
    degree_class  TEXT,
    status        TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'closed')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (university_id, name, level, city),
    UNIQUE (university_id, official_code)
);

CREATE TABLE admission_cycles (
    id                    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    program_id            BIGINT NOT NULL REFERENCES programs(id),
    start_year            SMALLINT NOT NULL CHECK (start_year BETWEEN 2020 AND 2100),
    intake                TEXT NOT NULL DEFAULT 'fall' CHECK (intake IN ('fall', 'spring')),
    access_type           TEXT NOT NULL DEFAULT 'unknown'
                          CHECK (access_type IN ('open', 'restricted', 'unknown')),
    cycle_status          TEXT NOT NULL DEFAULT 'unknown'
                          CHECK (cycle_status IN ('not_published', 'open', 'closed', 'unknown')),
    english_status        TEXT NOT NULL DEFAULT 'unknown'
                          CHECK (english_status IN ('required', 'not_required', 'unknown')),
    admission_test_status TEXT NOT NULL DEFAULT 'unknown'
                          CHECK (admission_test_status IN ('required', 'not_required', 'unknown')),
    note                  TEXT,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (program_id, start_year, intake)
);

-- ===== Источники =====
CREATE TABLE sources (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id   BIGINT NOT NULL REFERENCES universities(id),
    url             TEXT NOT NULL UNIQUE,
    source_type     TEXT NOT NULL
                    CHECK (source_type IN ('bando', 'program_page', 'fees_page', 'call_listing', 'other')),
    title           TEXT,
    doc_language    TEXT CHECK (doc_language IN ('it', 'en')),
    last_checked_at TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ===== Справочники =====
CREATE TABLE requirement_types (
    id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL
);

CREATE TABLE tests (
    id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code     TEXT NOT NULL UNIQUE,
    name     TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('english', 'admission'))
);

-- ===== Требования =====
CREATE TABLE requirements (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cycle_id            BIGINT NOT NULL REFERENCES admission_cycles(id),
    type_id             BIGINT NOT NULL REFERENCES requirement_types(id),
    test_id             BIGINT REFERENCES tests(id),
    raw_test_name       TEXT,
    applicant_group     applicant_group_t NOT NULL DEFAULT 'unknown',
    option_group        SMALLINT CHECK (option_group > 0),
    is_conditional      BOOLEAN NOT NULL DEFAULT false,
    min_score           NUMERIC(7,2) CHECK (min_score >= 0),
    score_max           NUMERIC(7,2) CHECK (score_max > 0),
    min_cefr            TEXT CHECK (min_cefr IN ('A1', 'A2', 'B1', 'B2', 'C1', 'C2')),
    taken_from          DATE,
    taken_until         DATE,
    note                TEXT,
    -- доказательства
    source_id           BIGINT NOT NULL REFERENCES sources(id),
    quote               TEXT NOT NULL,
    locator             TEXT,
    raw_text            TEXT NOT NULL,
    verification_status verification_status_t NOT NULL DEFAULT 'draft',
    origin              TEXT NOT NULL DEFAULT 'manual' CHECK (origin IN ('manual', 'parser')),
    checked_at          TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (min_score <= score_max),
    CHECK (taken_until >= taken_from),
    UNIQUE (id, cycle_id)
);

-- ===== Дедлайны =====
CREATE TABLE deadlines (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cycle_id            BIGINT NOT NULL REFERENCES admission_cycles(id),
    requirement_id      BIGINT,
    deadline_type       TEXT NOT NULL CHECK (deadline_type IN (
                            'pre_selection', 'application', 'pre_enrollment',
                            'admission_test', 'requirement_submission',
                            'ranking_publication', 'enrollment', 'deposit',
                            'scholarship', 'other')),
    round               SMALLINT CHECK (round > 0),
    applicant_group     applicant_group_t NOT NULL DEFAULT 'unknown',
    opens_date          DATE,
    closes_date         DATE,
    closes_time         TIME,
    timezone            TEXT NOT NULL DEFAULT 'Europe/Rome',
    -- доказательства
    source_id           BIGINT NOT NULL REFERENCES sources(id),
    quote               TEXT NOT NULL,
    locator             TEXT,
    raw_text            TEXT NOT NULL,
    verification_status verification_status_t NOT NULL DEFAULT 'draft',
    origin              TEXT NOT NULL DEFAULT 'manual' CHECK (origin IN ('manual', 'parser')),
    checked_at          TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (requirement_id, cycle_id) REFERENCES requirements(id, cycle_id),
    CHECK (closes_date >= opens_date),
    CHECK (closes_time IS NULL OR closes_date IS NOT NULL)
);

-- ===== Стоимость =====
CREATE TABLE fees (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cycle_id            BIGINT NOT NULL REFERENCES admission_cycles(id),
    fee_type            TEXT NOT NULL DEFAULT 'tuition'
                        CHECK (fee_type IN ('tuition', 'application_fee', 'preselection_fee', 'other')),
    applicant_group     applicant_group_t NOT NULL DEFAULT 'all',
    payer_category      payer_category_t NOT NULL DEFAULT 'all',
    amount_min          NUMERIC(10,2) CHECK (amount_min >= 0),
    amount_max          NUMERIC(10,2),
    currency            TEXT NOT NULL DEFAULT 'EUR',
    period              TEXT NOT NULL CHECK (period IN ('per_year', 'one_time', 'per_round', 'total')),
    note                TEXT,
    -- доказательства
    source_id           BIGINT NOT NULL REFERENCES sources(id),
    quote               TEXT NOT NULL,
    locator             TEXT,
    raw_text            TEXT NOT NULL,
    verification_status verification_status_t NOT NULL DEFAULT 'draft',
    origin              TEXT NOT NULL DEFAULT 'manual' CHECK (origin IN ('manual', 'parser')),
    checked_at          TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (amount_max >= amount_min)
);

-- ===== Места =====
CREATE TABLE quotas (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cycle_id            BIGINT NOT NULL REFERENCES admission_cycles(id),
    applicant_group     applicant_group_t NOT NULL,
    round               SMALLINT CHECK (round > 0),
    seats               INTEGER NOT NULL CHECK (seats >= 0),
    note                TEXT,
    -- доказательства
    source_id           BIGINT NOT NULL REFERENCES sources(id),
    quote               TEXT NOT NULL,
    locator             TEXT,
    raw_text            TEXT NOT NULL,
    verification_status verification_status_t NOT NULL DEFAULT 'draft',
    origin              TEXT NOT NULL DEFAULT 'manual' CHECK (origin IN ('manual', 'parser')),
    checked_at          TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (cycle_id, applicant_group, round)
);

-- ===== Начальные данные справочников =====
INSERT INTO requirement_types (code, name) VALUES
    ('language_test',      'Language test'),
    ('admission_test',     'Admission test'),
    ('pre_selection',      'Pre-selection (e.g. MoveIn / pre-acceptance letter)'),
    ('interview',          'Interview'),
    ('portfolio',          'Portfolio'),
    ('motivation_letter',  'Motivation letter'),
    ('reference_letters',  'Reference letters'),
    ('cv',                 'CV'),
    ('transcript',         'Transcript of records'),
    ('degree_recognition', 'Degree recognition (CIMEA / DoV)'),
    ('min_gpa',            'Minimum GPA'),
    ('prerequisites',      'Prerequisites (diploma / ECTS / degree)'),
    ('unclassified',       'Unclassified');

INSERT INTO tests (code, name, category) VALUES
    ('ielts',                 'IELTS Academic',                 'english'),
    ('toefl_ibt',             'TOEFL iBT',                      'english'),
    ('duolingo',              'Duolingo English Test',          'english'),
    ('cambridge',             'Cambridge English (FCE/CAE/CPE)', 'english'),
    ('pte',                   'PTE Academic',                   'english'),
    ('pte_general',           'PTE General',                    'english'),
    ('cefr_certificate',      'Any CEFR-level certificate',     'english'),
    ('ib_diploma',            'International Baccalaureate Diploma', 'english'),
    ('gce',                   'General Certificate of Education', 'english'),
    ('english_taught_degree', 'Degree taught in English',       'english'),
    ('cent_s',                'CEnT-S',                         'admission'),
    ('tolc_i',                'TOLC-I',                         'admission'),
    ('tolc_e',                'TOLC-E',                         'admission'),
    ('tolc_s',                'TOLC-S',                         'admission'),
    ('tolc_f',                'TOLC-F',                         'admission'),
    ('tolc_b',                'TOLC-B',                         'admission'),
    ('english_tolc_i',        'English TOLC-I',                 'admission'),
    ('english_tolc_e',        'English TOLC-E',                 'admission'),
    ('sat',                   'SAT',                            'admission'),
    ('gre',                   'GRE',                            'admission'),
    ('gmat',                  'GMAT',                           'admission'),
    ('other',                 'Other (see raw_test_name)',      'admission');

COMMIT;