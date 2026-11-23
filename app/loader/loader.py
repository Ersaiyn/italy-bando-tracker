"""Загрузчик: out/<code>_result.json -> Postgres одной транзакцией.

Запуск из корня проекта:
    python -m app.loader.loader <code>

Формат out/<code>_result.json:
    {
      "university": {"name": ..., "city": ..., "type": "public"|"private", "website": ...},
      "program":    {"name": ..., "level": "bachelor"|"master"|"single_cycle", "city": ...,
                     "language": "en", "official_code": null, "degree_class": null},
      "extraction": { ...MainExtraction... }
    }
Опционально out/<code>_sources.json: {url: {"type": ..., "text": ...}} — берём оттуда source_type.

Верификации цитат пока нет: все факты пишутся как needs_review.
Повторный прогон удаляет машинные факты (draft, needs_review) этого года и пишет заново,
verified/rejected не трогает.
"""

import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import Session

from app.db.models import (
    AdmissionCycle, Deadline, Program, Requirement, RequirementType, Source, Test, University,
)
from app.parser.schemas import MainExtraction

OUT_DIR = Path(__file__).resolve().parents[2] / "out"
MACHINE_STATUSES = ("draft", "needs_review")
SOURCE_TYPES = {"bando", "program_page", "fees_page", "call_listing", "other"}


def get_or_create(session, model, lookup, defaults=None):
    obj = session.scalars(select(model).filter_by(**lookup)).one_or_none()
    if obj is None:
        obj = model(**lookup, **(defaults or {}))
        session.add(obj)
        session.flush()
    return obj


def load(code):
    result_path = OUT_DIR / f"{code}_result.json"
    data = json.loads(result_path.read_text(encoding="utf-8"))
    extraction = MainExtraction.model_validate(data["extraction"])

    sources_path = OUT_DIR / f"{code}_sources.json"
    sources_meta = json.loads(sources_path.read_text(encoding="utf-8")) if sources_path.exists() else {}

    load_dotenv()
    engine = create_engine(os.environ["DATABASE_URL"])

    with Session(engine) as session, session.begin():
        u = data["university"]
        university = get_or_create(
            session, University, {"name": u["name"]},
            {"city": u["city"], "type": u["type"], "website": u.get("website")},
        )

        p = data["program"]
        program = get_or_create(
            session, Program,
            {"university_id": university.id, "name": p["name"], "level": p["level"], "city": p["city"]},
            {k: p[k] for k in ("language", "official_code", "degree_class") if p.get(k) is not None},
        )

        c = extraction.cycle
        cycle = get_or_create(
            session, AdmissionCycle,
            {"program_id": program.id, "start_year": c.start_year, "intake": c.intake},
        )
        # поля года — машинные, обновляем при каждом прогоне
        cycle.access_type = c.access_type
        cycle.cycle_status = c.cycle_status
        cycle.english_status = c.english_status
        cycle.admission_test_status = c.admission_test_status
        cycle.note = c.note

        # стираем только машинные факты этого года
        for model in (Deadline, Requirement):
            session.execute(
                delete(model).where(
                    model.cycle_id == cycle.id,
                    model.verification_status.in_(MACHINE_STATUSES),
                )
            )

        source_ids = {}

        def source_id(url):
            if url not in source_ids:
                stype = sources_meta.get(url, {}).get("type")
                source = get_or_create(
                    session, Source, {"url": url},
                    {"university_id": university.id,
                     "source_type": stype if stype in SOURCE_TYPES else "other"},
                )
                source_ids[url] = source.id
            return source_ids[url]

        type_ids = dict(session.execute(select(RequirementType.code, RequirementType.id)).all())
        test_ids = dict(session.execute(select(Test.code, Test.id)).all())

        def evidence(fact):
            return {
                "cycle_id": cycle.id,
                "source_id": source_id(fact.source_url),
                "quote": fact.quote,
                "raw_text": fact.quote,
                "locator": fact.locator,
                "verification_status": "needs_review",
            }

        for r in extraction.requirements:
            session.add(Requirement(
                **evidence(r),
                type_id=type_ids[r.type],
                test_id=test_ids[r.test] if r.test else None,
                raw_test_name=r.raw_test_name,
                applicant_group=r.applicant_group,
                option_group=r.option_group,
                is_conditional=r.is_conditional,
                min_score=r.min_score,
                score_max=r.score_max,
                min_cefr=r.min_cefr,
                taken_from=r.taken_from,
                taken_until=r.taken_until,
                note=r.note,
            ))

        for d in extraction.deadlines:
            session.add(Deadline(
                **evidence(d),
                deadline_type=d.deadline_type,
                round=d.round,
                applicant_group=d.applicant_group,
                opens_date=d.opens_date,
                closes_date=d.closes_date,
                closes_time=d.closes_time,
                timezone=d.timezone,
            ))

    print(f"{code}: {u['name']} / {p['name']} {c.start_year} — "
          f"requirements: {len(extraction.requirements)}, deadlines: {len(extraction.deadlines)}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python -m app.loader.loader <code>")
    load(sys.argv[1])
