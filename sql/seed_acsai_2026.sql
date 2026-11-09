-- seed_acsai_2026.sql — ACSAI (Sapienza), academic year 2026/27
-- Source: Call for applications, Rector's Decree 946/2026 (EN version)
BEGIN;

-- ===== Вуз, программа, год =====
INSERT INTO universities (name, city, type, website)
VALUES ('Sapienza University of Rome', 'Rome', 'public', 'https://www.uniroma1.it');

INSERT INTO programs (university_id, name, level, language, city, official_code, degree_class)
SELECT id, 'Applied Computer Science and Artificial Intelligence', 'bachelor', 'en', 'Rome', '14824', 'L-31'
FROM universities WHERE name = 'Sapienza University of Rome';

INSERT INTO admission_cycles (program_id, start_year, access_type, cycle_status,
                              english_status, admission_test_status, note)
SELECT id, 2026, 'restricted', 'closed', 'required', 'required',
       'Tuition is not in the call: see Sapienza fees page (foreign tax residents pay a fixed amount by country). Score < 40/100 -> OFA in Mathematics.'
FROM programs WHERE official_code = '14824';

-- ===== Источники =====
INSERT INTO sources (university_id, url, source_type, title, doc_language)
SELECT u.id, v.url, v.stype, v.title, v.lang
FROM universities u,
     (VALUES
        ('https://www.uniroma1.it/it/node/40540',
         'call_listing', 'Restricted-access programmes: calls listing (I3S)', 'it'),
        ('https://www.uniroma1.it/sites/default/files/field_file_allegati/14824_en_0.pdf',
         'bando', 'ACSAI call 2026/27 (EN), Rector''s Decree 946/2026', 'en'),
        ('https://www.uniroma1.it/sites/default/files/field_file_allegati/14824_i_0.pdf',
         'bando', 'ACSAI bando 2026/27 (IT), D.R. 946/2026', 'it')
     ) AS v(url, stype, title, lang)
WHERE u.name = 'Sapienza University of Rome';

-- ===== Переменные для дальнейших вставок =====
SELECT ac.id AS cycle_id
FROM admission_cycles ac JOIN programs p ON p.id = ac.program_id
WHERE p.official_code = '14824' AND ac.start_year = 2026 \gset

SELECT id AS src_en
FROM sources
WHERE url = 'https://www.uniroma1.it/sites/default/files/field_file_allegati/14824_en_0.pdf' \gset

-- ===== Требования =====
INSERT INTO requirements (cycle_id, source_id, type_id, test_id, applicant_group, option_group,
                          min_score, score_max, min_cefr, taken_from, taken_until, is_conditional,
                          raw_test_name, note, verification_status, quote, locator, raw_text)
SELECT :cycle_id, :src_en, rt.id, t.id, v.grp, v.og,
       v.min_score, v.score_max, v.cefr, v.tf, v.tu, v.cond,
       v.raw_test, v.note, v.status, v.quote, v.loc, v.quote
FROM (VALUES
  -- Вступительный тест: EU и приравненные (любой один, группа 1)
  ('admission_test', 'tolc_i', 'eu_and_equivalent', 1, NULL::numeric, NULL::numeric, NULL::text,
   DATE '2024-07-01', NULL::date, false, NULL::text, NULL::text, 'draft',
   'TOLC-I taken from 1 July 2024', '§2.1, p.5'),
  ('admission_test', 'tolc_s', 'eu_and_equivalent', 1, NULL, NULL, NULL,
   DATE '2024-07-01', NULL, false, NULL, NULL, 'draft',
   'TOLC-S taken from 1 July 2024', '§2.1, p.5'),
  ('admission_test', 'english_tolc_i', 'eu_and_equivalent', 1, NULL, NULL, NULL,
   DATE '2024-07-01', NULL, false, NULL, 'Valid until "November 2025" (month only, no exact day)', 'needs_review',
   'English TOLC-I from 1 July 2024 to November 2025', '§2.1, p.5'),
  ('admission_test', 'cent_s', 'eu_and_equivalent', 1, NULL, NULL, NULL,
   NULL, NULL, false, NULL, 'Taken from "November 2025" (month only); sections M, R, P only', 'needs_review',
   'CEnT-S taken from November 2025', '§2.1, p.5'),
  ('admission_test', 'sat', 'eu_and_equivalent', 1, NULL, NULL, NULL,
   DATE '2024-01-01', NULL, false, NULL, 'Score must reach Sapienza (code 9038) by the round deadline', 'draft',
   'SAT General Test taken from 1 January 2024', '§2.1, p.5'),
  -- Вступительный тест: non-EU с визой (любой один, группа 1)
  ('admission_test', 'english_tolc_i', 'non_eu_abroad', 1, NULL, NULL, NULL,
   DATE '2024-07-01', NULL, false, NULL, 'Valid until "November 2025" (month only, no exact day)', 'needs_review',
   'English TOLC-I from 1 July 2024 to November 2025', '§2.2, p.6'),
  ('admission_test', 'cent_s', 'non_eu_abroad', 1, NULL, NULL, NULL,
   NULL, NULL, false, NULL, 'Taken from "November 2025" (month only); sections M, R, P only', 'needs_review',
   'CENT-S taken from November 2025 onwards', '§2.2, p.6'),
  ('admission_test', 'sat', 'non_eu_abroad', 1, NULL, NULL, NULL,
   DATE '2024-01-01', NULL, false, NULL, 'Score must reach Sapienza (code 9038) by the round deadline', 'draft',
   'SAT General Test taken from 1 January 2024', '§2.2, p.6'),
  -- Общий порог по единой шкале
  ('admission_test', NULL, 'all', NULL, 36, 100, NULL,
   NULL, NULL, false, NULL, 'Unified score across TOLC / CEnT-S / SAT (Annex 1, A1.4)', 'draft',
   'The minimum score required for admission to the degree programme is 36/100.', '§5, p.10'),
  -- Интервью по запросу комиссии
  ('interview', NULL, 'all', NULL, NULL, NULL, NULL,
   NULL, NULL, true, NULL, 'Failing the interview means losing the place regardless of the score', 'draft',
   'attend an online interview, if requested by the examination board', '§3, p.7'),
  -- Только для non-EU с визой
  ('pre_selection', NULL, 'non_eu_abroad', NULL, NULL, NULL, NULL,
   NULL, NULL, false, NULL, 'MoveIn pre-selection; pre-acceptance letter required', 'draft',
   'You do not receive the pre-acceptance letter via the MoveIn platform', '§2.2, p.6'),
  ('min_gpa', NULL, 'non_eu_abroad', NULL, 75, 100, NULL,
   NULL, NULL, false, NULL, 'Upper secondary school diploma GPA', 'draft',
   'with a GPA of no less than 75/100', '§2.2, p.6'),
  -- Диплом
  ('prerequisites', NULL, 'all', NULL, NULL, NULL, NULL,
   NULL, NULL, false, NULL, 'Foreign qualifications: see Sapienza list of required documents', 'draft',
   'upper secondary school diploma already obtained or to be obtained in 2026', '§2.1, p.5'),
  -- Английский B2: любой один (группа 2)
  ('language_test', 'cambridge', 'all', 2, NULL, NULL, 'B2',
   NULL, NULL, false, 'FCE / CAE / CPE', NULL, 'draft',
   'FCE – First Certificate in English', 'Annex 2, p.22'),
  ('language_test', 'ielts', 'all', 2, 5.5, 9, NULL,
   NULL, NULL, false, NULL, 'Home-Based Test accepted', 'draft',
   'IELTS (academic)* with a minimum score of 5.5 out of 9', 'Annex 2, p.22'),
  ('language_test', 'toefl_ibt', 'all', 2, 72, 120, NULL,
   NULL, NULL, false, NULL, 'Home Edition accepted', 'draft',
   'TOEFL iBT * with a minimum score of 72 out of 120', 'Annex 2, p.22'),
  ('language_test', 'pte_general', 'all', 2, NULL, NULL, 'B2',
   NULL, NULL, false, 'PTE General Level 3', NULL, 'draft',
   'PTE – Pearson Test of English General, Level 3 – B2 CEFR or higher', 'Annex 2, p.22'),
  ('language_test', 'pte', 'all', 2, 42, NULL, NULL,
   NULL, NULL, false, NULL, NULL, 'draft',
   'PTE – Pearson Test of English – Academic with a minimum score of 42', 'Annex 2, p.22'),
  ('language_test', 'ib_diploma', 'all', 2, NULL, NULL, NULL,
   NULL, NULL, false, NULL, NULL, 'draft',
   'an International Baccalaureate (IB) Diploma', 'Annex 2, p.22'),
  ('language_test', 'english_taught_degree', 'all', 2, NULL, NULL, NULL,
   NULL, NULL, false, NULL, 'Accredited institution in EU/EEA/Schengen, Australia, Canada, NZ, UK or US', 'draft',
   'a degree awarded in English by an accredited institution', 'Annex 2, p.22'),
  ('language_test', 'gce', 'all', 2, NULL, NULL, NULL,
   NULL, NULL, false, NULL, NULL, 'draft',
   'a General Certificate of Education (GCE)', 'Annex 2, p.22'),
  ('language_test', 'sat', 'all', 2, NULL, NULL, NULL,
   NULL, NULL, false, NULL, 'Wording says "and", context implies any one of SAT / English TOLC-I / CEnT-S', 'needs_review',
   'Have taken the SAT, the English TOLC-I and CEnT-S', 'Annex 2, p.22'),
  ('language_test', 'english_tolc_i', 'all', 2, NULL, NULL, NULL,
   NULL, NULL, false, NULL, 'Wording says "and", context implies any one of SAT / English TOLC-I / CEnT-S', 'needs_review',
   'Have taken the SAT, the English TOLC-I and CEnT-S', 'Annex 2, p.22'),
  ('language_test', 'cent_s', 'all', 2, NULL, NULL, NULL,
   NULL, NULL, false, NULL, 'Wording says "and", context implies any one of SAT / English TOLC-I / CEnT-S', 'needs_review',
   'Have taken the SAT, the English TOLC-I and CEnT-S', 'Annex 2, p.22'),
    ('language_test', 'tolc_i', 'all', 2, 24, 30, NULL,
   NULL, NULL, false, 'English section of Italian TOLC-I',
   'English section only (30 questions), not the overall TOLC score', 'draft',
   'Achieve at least 24/30 marks in the English section of the TOLC-I or TOLC-S in Italian', 'Annex 2, p.22'),
  ('language_test', 'tolc_s', 'all', 2, 24, 30, NULL,
   NULL, NULL, false, 'English section of Italian TOLC-S',
   'English section only (30 questions), not the overall TOLC score', 'draft',
   'Achieve at least 24/30 marks in the English section of the TOLC-I or TOLC-S in Italian', 'Annex 2, p.22')
) AS v(type_code, test_code, grp, og, min_score, score_max, cefr, tf, tu, cond,
       raw_test, note, status, quote, loc)
JOIN requirement_types rt ON rt.code = v.type_code
LEFT JOIN tests t ON t.code = v.test_code;

-- ===== Дедлайны =====
INSERT INTO deadlines (cycle_id, source_id, deadline_type, applicant_group, round,
                       opens_date, closes_date, verification_status, quote, locator, raw_text)
SELECT :cycle_id, :src_en, v.dtype, v.grp, v.rnd, v.opens, v.closes, v.status, v.quote, v.loc, v.quote
FROM (VALUES
  ('pre_selection',       'non_eu_abroad',     1, NULL::date,        DATE '2026-05-15', 'draft',
   'You can register for the pre-selection process by 15 May 2026', '§2.2, p.6'),
  ('pre_enrollment',      'non_eu_abroad',     1, NULL,              DATE '2026-06-30', 'draft',
   'must be completed and submitted by 30 June 2026', '§2.2, p.6'),
  ('application',         'all',               1, DATE '2026-05-08', DATE '2026-06-18', 'draft',
   'From 8 May to 18 June 2026', '§7, p.11'),
  ('admission_test',      'all',               1, NULL,              DATE '2026-06-18', 'draft',
   'by 18 June 2026, in accordance with the exam schedule', '§3, p.7'),
  ('ranking_publication', 'all',               1, NULL,              DATE '2026-07-29', 'draft',
   'Publication of the merit ranking 29 July 2026', '§7, p.11'),
  ('enrollment',          'all',               1, DATE '2026-09-01', DATE '2026-09-07', 'draft',
   'from 1 September to 7 September 2026', '§7, p.11'),
  ('application',         'eu_and_equivalent', 2, DATE '2026-06-22', DATE '2026-08-24', 'draft',
   'from 22 June to 24 August 2026', '§7, p.11'),
  ('admission_test',      'eu_and_equivalent', 2, NULL,              DATE '2026-08-24', 'draft',
   'by 24 August 2026, in accordance with the exam schedule', '§3, p.7'),
  ('ranking_publication', 'eu_and_equivalent', 2, NULL,              DATE '2026-09-23', 'draft',
   'for those eligible 23 September 2026', '§7, p.12'),
  ('enrollment',          'eu_and_equivalent', 2, DATE '2026-09-23', DATE '2026-09-28', 'draft',
   'Payment deadline for those on the ranking list 28 September 2026', '§7, p.12')
) AS v(dtype, grp, rnd, opens, closes, status, quote, loc);

-- ===== Взносы (обучения в бандо нет) =====
INSERT INTO fees (cycle_id, source_id, fee_type, applicant_group, payer_category,
                  amount_min, amount_max, period, note, verification_status, quote, locator, raw_text)
SELECT :cycle_id, :src_en, v.ftype, v.grp, 'all', v.amt, v.amt, v.period, v.note, 'draft', v.quote, v.loc, v.quote
FROM (VALUES
  ('application_fee',  'all',           10::numeric, 'per_round',
   'Non-refundable; paid separately for each selection round', 'pay the fee of € 10,00', '§3, p.7'),
  ('preselection_fee', 'non_eu_abroad', 30,          'one_time',
   'MoveIn pre-selection, separate from the €10 selection fee', 'A fee of 30,00 euros is required', 'p.3'),
  ('other',            'all',           16,          'one_time',
   'Stamp duty (marca da bollo) at enrolment', 'The € 16,00 stamp duty is payable in all cases.', '§8, p.12')
) AS v(ftype, grp, amt, period, note, quote, loc);

-- ===== Места =====
INSERT INTO quotas (cycle_id, source_id, applicant_group, round, seats, note,
                    verification_status, quote, locator, raw_text)
SELECT :cycle_id, :src_en, v.grp, v.rnd, v.seats, v.note, 'draft', v.quote, '§4, p.9', v.quote
FROM (VALUES
  ('eu_and_equivalent', 1, 60, NULL::text,                                        'Total places 180 UE 120 Non-UE 60'),
  ('eu_and_equivalent', 2, 60, 'Plus any places not filled in round 1',           'Total places 180 UE 120 Non-UE 60'),
  ('non_eu_abroad',     1, 60, '5 reserved for Marco Polo; unfilled seats go to the EU quota', 'Total places 180 UE 120 Non-UE 60')
) AS v(grp, rnd, seats, note, quote);

COMMIT;