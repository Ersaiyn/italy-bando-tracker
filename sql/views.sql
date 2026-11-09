-- views.sql — publication layer for consultants
CREATE OR REPLACE VIEW catalog AS
SELECT
    u.name AS university,
    p.name AS program,
    p.level,
    p.city,
    c.start_year || '/' || lpad(((c.start_year + 1) % 100)::text, 2, '0') AS year,
    c.access_type,

    -- Места
    (SELECT string_agg(
              CASE q.applicant_group WHEN 'eu_and_equivalent' THEN 'EU'
                                     WHEN 'non_eu_abroad'     THEN 'non-EU'
                                     ELSE 'all' END
              || COALESCE(' R' || q.round, '') || ': ' || q.seats,
              '; ' ORDER BY q.applicant_group, q.round)
     FROM quotas q
     WHERE q.cycle_id = c.id AND q.verification_status <> 'rejected') AS seats,

    -- Дедлайны для EU и приравненных
    (SELECT string_agg(
              replace(d.deadline_type, '_', ' ') || COALESCE(' R' || d.round, '') || ': '
              || COALESCE(to_char(d.opens_date, 'DD Mon') || ' – ', '')
              || COALESCE(to_char(d.closes_date, 'DD Mon YYYY'), '?'),
              '; ' ORDER BY d.closes_date)
     FROM deadlines d
     WHERE d.cycle_id = c.id
       AND d.applicant_group IN ('eu_and_equivalent', 'all')
       AND d.deadline_type IN ('application', 'enrollment')
       AND d.verification_status <> 'rejected') AS deadlines_eu,

    -- Дедлайны для non-EU с визой
    (SELECT string_agg(
              replace(d.deadline_type, '_', ' ') || COALESCE(' R' || d.round, '') || ': '
              || COALESCE(to_char(d.opens_date, 'DD Mon') || ' – ', '')
              || COALESCE(to_char(d.closes_date, 'DD Mon YYYY'), '?'),
              '; ' ORDER BY d.closes_date)
     FROM deadlines d
     WHERE d.cycle_id = c.id
       AND d.applicant_group IN ('non_eu_abroad', 'all')
       AND d.deadline_type IN ('pre_selection', 'pre_enrollment', 'application', 'enrollment')
       AND d.verification_status <> 'rejected') AS deadlines_non_eu,

    -- Вступительные тесты
    (SELECT string_agg(t.name, ' / ' ORDER BY t.name)
     FROM requirements r
     JOIN requirement_types rt ON rt.id = r.type_id
     JOIN tests t ON t.id = r.test_id
     WHERE r.cycle_id = c.id AND rt.code = 'admission_test'
       AND r.applicant_group IN ('eu_and_equivalent', 'all')
       AND r.verification_status <> 'rejected') AS admission_tests_eu,

    (SELECT string_agg(t.name, ' / ' ORDER BY t.name)
     FROM requirements r
     JOIN requirement_types rt ON rt.id = r.type_id
     JOIN tests t ON t.id = r.test_id
     WHERE r.cycle_id = c.id AND rt.code = 'admission_test'
       AND r.applicant_group IN ('non_eu_abroad', 'all')
       AND r.verification_status <> 'rejected') AS admission_tests_non_eu,

    -- Порог по тесту
    (SELECT string_agg(trim_scale(r.min_score) || '/' || trim_scale(r.score_max), '; ')
     FROM requirements r
     JOIN requirement_types rt ON rt.id = r.type_id
     WHERE r.cycle_id = c.id AND rt.code = 'admission_test'
       AND r.test_id IS NULL AND r.min_score IS NOT NULL
       AND r.verification_status <> 'rejected') AS min_test_score,

    -- Английский
    (SELECT string_agg(
              COALESCE(t.name, r.raw_test_name, '?')
              || COALESCE(' ' || trim_scale(r.min_score), '')
              || COALESCE(' ' || r.min_cefr, ''),
              ' / ' ORDER BY t.name)
     FROM requirements r
     JOIN requirement_types rt ON rt.id = r.type_id
     LEFT JOIN tests t ON t.id = r.test_id
     WHERE r.cycle_id = c.id AND rt.code = 'language_test'
       AND r.verification_status <> 'rejected') AS english,

    -- Остальные требования
    (SELECT string_agg(
              rt.name
              || CASE r.applicant_group WHEN 'non_eu_abroad'     THEN ' [non-EU]'
                                        WHEN 'eu_and_equivalent' THEN ' [EU]'
                                        ELSE '' END
              || COALESCE(' ' || trim_scale(r.min_score) || '/' || trim_scale(r.score_max), '')
              || CASE WHEN r.is_conditional THEN ' (if requested)' ELSE '' END,
              '; ' ORDER BY rt.name)
     FROM requirements r
     JOIN requirement_types rt ON rt.id = r.type_id
     WHERE r.cycle_id = c.id AND rt.code NOT IN ('language_test', 'admission_test')
       AND r.verification_status <> 'rejected') AS other_requirements,

    -- Взносы
    (SELECT string_agg(
              replace(f.fee_type, '_', ' ')
              || CASE f.applicant_group WHEN 'non_eu_abroad'     THEN ' [non-EU]'
                                        WHEN 'eu_and_equivalent' THEN ' [EU]'
                                        ELSE '' END
              || ': ' || CASE WHEN f.amount_min = f.amount_max THEN trim_scale(f.amount_min)::text
                              ELSE trim_scale(f.amount_min) || '–' || trim_scale(f.amount_max) END
              || ' ' || f.currency || ' ' || replace(f.period, '_', ' '),
              '; ' ORDER BY f.fee_type)
     FROM fees f
     WHERE f.cycle_id = c.id AND f.verification_status <> 'rejected') AS fees,

    c.note,

    -- Худший статус среди всех данных программы
    (SELECT CASE WHEN count(*) = 0                    THEN 'no_data'
                 WHEN bool_or(x.st = 'needs_review')  THEN 'needs_review'
                 WHEN bool_or(x.st = 'draft')         THEN 'draft'
                 ELSE 'verified' END
     FROM (SELECT verification_status AS st FROM requirements WHERE cycle_id = c.id
           UNION ALL SELECT verification_status FROM deadlines WHERE cycle_id = c.id
           UNION ALL SELECT verification_status FROM fees      WHERE cycle_id = c.id
           UNION ALL SELECT verification_status FROM quotas    WHERE cycle_id = c.id) x
     WHERE x.st <> 'rejected') AS data_status,

    -- Источники
    (SELECT string_agg(DISTINCT s.url, ' ')
     FROM sources s
     WHERE s.id IN (SELECT source_id FROM requirements WHERE cycle_id = c.id
                    UNION SELECT source_id FROM deadlines WHERE cycle_id = c.id)) AS source_links

FROM admission_cycles c
JOIN programs p     ON p.id = c.program_id
JOIN universities u ON u.id = p.university_id;