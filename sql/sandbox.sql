create table universities(
id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
name TEXT NOT NULL UNIQUE,
city TEXT NOT NULL,
type TEXT not null, CHECK(type in('public', 'private')),
website TEXT,
created_at timestamptz not null default now()
);


insert into universities (name,city,type,website)
values('Sapienza University of Rome','Rome','public', 'https://www.uniroma1.it'),
('Bocconi University', 'Milan', 'private', 'https://www.unibocconi.it');


select created_at  from universities
where universities.name = 'Sapienza University of Rome';


CREATE TABLE programs (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    university_id BIGINT NOT NULL REFERENCES universities(id),
    name          TEXT NOT NULL,
    level         TEXT NOT NULL CHECK (level IN ('bachelor', 'master', 'single_cycle')),
    language      TEXT NOT NULL DEFAULT 'en' CHECK (language IN ('en', 'it', 'mixed')),
    city          TEXT NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (university_id, name, level, city);

insert into programs(university_id,name,level,city)
VALUES (1, 'Applied Computer Science and Artificial Intelligence', 'bachelor', 'Rome'),
       (1, 'Data Science', 'master', 'Rome'),
       (2, 'Artificial Intelligence', 'master', 'Milan');

select * from programs;


select u.name as university,
p.name as program,
p.level,
p.language,
p.city
from programs p 
join universities u on u.id = p.university_id 
order by u.name, p.level, p.name;

DELETE FROM tests WHERE code = 'tolc';

INSERT INTO tests (code, name, category) VALUES
    ('tolc_i',         'TOLC-I',         'admission'),
    ('tolc_e',         'TOLC-E',         'admission'),
    ('tolc_s',         'TOLC-S',         'admission'),
    ('tolc_f',         'TOLC-F',         'admission'),
    ('tolc_b',         'TOLC-B',         'admission'),
    ('english_tolc_i', 'English TOLC-I', 'admission'),
    ('english_tolc_e', 'English TOLC-E', 'admission');

SELECT code, name FROM tests ORDER BY code;



DROP SCHEMA public CASCADE;
CREATE SCHEMA public;


SELECT 'requirements' AS t, count(*) FROM requirements
UNION ALL SELECT 'deadlines', count(*) FROM deadlines
UNION ALL SELECT 'fees',      count(*) FROM fees
UNION ALL SELECT 'quotas',    count(*) FROM quotas
UNION ALL SELECT 'sources',   count(*) FROM sources;


SELECT quote FROM requirements WHERE test_id IS NULL AND raw_test_name IS NULL
  AND type_id IN (SELECT id FROM requirement_types WHERE code = 'language_test');

SELECT r.id,
       rt.code          AS type,
       t.code           AS test,
       r.raw_test_name,
       r.applicant_group,
       r.option_group,
       r.min_score,
       r.score_max,
       r.min_cefr,
       r.taken_from,
       r.is_conditional,
       r.verification_status,
       r.quote,
       r.locator
FROM requirements r
JOIN requirement_types rt ON rt.id = r.type_id
LEFT JOIN tests t         ON t.id = r.test_id
ORDER BY r.applicant_group, r.option_group, rt.code;


-- 1. Существующую строку привязываем к TOLC-I
UPDATE requirements
SET test_id       = (SELECT id FROM tests WHERE code = 'tolc_i'),
    raw_test_name = 'English section of Italian TOLC-I',
    note          = 'English section only (30 questions), not the overall TOLC score'
WHERE raw_test_name = 'English section of Italian TOLC-I / TOLC-S';

-- 2. Копия этой строки для TOLC-S
INSERT INTO requirements (cycle_id, source_id, type_id, test_id, raw_test_name, applicant_group,
                          option_group, min_score, score_max, note, verification_status,
                          quote, locator, raw_text)
SELECT cycle_id, source_id, type_id,
       (SELECT id FROM tests WHERE code = 'tolc_s'),
       'English section of Italian TOLC-S',
       applicant_group, option_group, min_score, score_max, note, verification_status,
       quote, locator, raw_text
FROM requirements
WHERE raw_test_name = 'English section of Italian TOLC-I';



SELECT * FROM catalog;
SELECT * FROM catalog WHERE city = 'Rome' AND level = 'bachelor';


select * 
from fees;