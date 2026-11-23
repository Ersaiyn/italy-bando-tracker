"""Загрузчик: out/<code>_result.json + out/<code>_sources.json -> Postgres одной транзакцией.

Запуск из корня проекта:
    python -m app.loader.loader <code>

- Вуз и программа берутся из app/parser/universities.json по code.
- out/<code>_result.json — MainExtraction как есть.
- out/<code>_sources.json — {url: {"type": ..., "text": ...}}: тип источника и текст для проверки цитат.

Статус факта: цитата найдена в тексте своего источника (после схлопывания пробелов) -> draft,
иначе -> needs_review.
Повторный прогон удаляет только строки загрузчика (origin = 'parser') в статусах draft/needs_review.
Ручные данные (origin = 'manual', например сид ACSAI) и verified/rejected не трогаются.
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

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "out"
UNIVERSITIES_JSON = ROOT / "app" / "parser" / "universities.json"
MACHINE_STATUSES = ("draft", "needs_review")
SOURCE_TYPES = {"bando", "program_page", "fees_page", "call_listing", "other"}


def normalize(text):
    return " ".join(text.split())


def get_or_create(session, model, lookup, defaults=None):
    obj = session.scalars(select(model).filter_by(**lookup)).one_or_none()
    created = obj is None
    if created:
        obj = model(**lookup, **(defaults or {}))
        session.add(obj)
        session.flush()
    return obj, created


def load(code):
    items = json.loads(UNIVERSITIES_JSON.read_text(encoding="utf-8"))
    item = next((i for i in items if i.get("code") == code), None)
    if item is None:
        sys.exit(f"code '{code}' not found in {UNIVERSITIES_JSON}")

    extraction = MainExtraction.model_validate_json(
        (OUT_DIR / f"{code}_result.json").read_text(encoding="utf-8"))
    sources = json.loads((OUT_DIR / f"{code}_sources.json").read_text(encoding="utf-8"))
    source_texts = {url: normalize(s["text"]) for url, s in sources.items()}

    load_dotenv()
    engine = create_engine(os.environ["DATABASE_URL"])

    with Session(engine) as session, session.begin():
        university, _ = get_or_create(
            session, University, {"name": item["university"]},
            {"city": item["city"], "type": item["type"], "website": item.get("website")},
        )
        program, _ = get_or_create(
            session, Program,
            {"university_id": university.id, "name": item["program"],
             "level": item["level"], "city": item["city"]},
        )

        c = extraction.cycle
        cycle, created = get_or_create(
            session, AdmissionCycle,
            {"program_id": program.id, "start_year": c.start_year, "intake": c.intake},
        )
        # Новый год заполняем целиком. В существующем (например, из сида) меняем только
        # 'unknown' и пустую заметку: внесённое человеком не перезаписываем.
        for field in ("access_type", "cycle_status", "english_status", "admission_test_status"):
            if created or getattr(cycle, field) == "unknown":
                setattr(cycle, field, getattr(c, field))
        if cycle.note is None:
            cycle.note = c.note

        for model in (Deadline, Requirement):
            session.execute(
                delete(model).where(
                    model.cycle_id == cycle.id,
                    model.origin == "parser",
                    model.verification_status.in_(MACHINE_STATUSES),
                )
            )

        source_ids = {}

        def source_id(url):
            if url not in source_ids:
                stype = sources.get(url, {}).get("type")
                source, _ = get_or_create(
                    session, Source, {"url": url},
                    {"university_id": university.id,
                     "source_type": stype if stype in SOURCE_TYPES else "other"},
                )
                source_ids[url] = source.id
            return source_ids[url]

        type_ids = dict(session.execute(select(RequirementType.code, RequirementType.id)).all())
        test_ids = dict(session.execute(select(Test.code, Test.id)).all())
        counts = {"draft": 0, "needs_review": 0}

        def evidence(fact):
            found = normalize(fact.quote) in source_texts.get(fact.source_url, "")
            status = "draft" if found else "needs_review"
            counts[status] += 1
            return {
                "cycle_id": cycle.id,
                "source_id": source_id(fact.source_url),
                "quote": fact.quote,
                "raw_text": fact.quote,
                "locator": fact.locator,
                "verification_status": status,
                "origin": "parser",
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

    print(f"{code}: {item['university']} / {item['program']} {c.start_year} "
          f"({'new' if created else 'existing'} cycle) — "
          f"requirements: {len(extraction.requirements)}, deadlines: {len(extraction.deadlines)}, "
          f"draft: {counts['draft']}, needs_review: {counts['needs_review']}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python -m app.loader.loader <code>")
    load(sys.argv[1])
