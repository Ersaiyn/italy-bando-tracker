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


select * 
from requirements: