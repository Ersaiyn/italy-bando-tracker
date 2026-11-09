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

   DROP TABLE programs;
   DROP TABLE universities;