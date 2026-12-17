# Italy Program Tracker

**An LLM pipeline that reads Italian university admission calls (*bandi*) and turns them into database rows, where every fact comes with a verbatim quote from its source.**

Each year every Italian university publishes new admission rules for its English-taught bachelor's programmes: deadlines, language certificates, entry tests, quotas and fees. They are spread across web pages and 40-page PDFs, often in Italian. Education agents who advise international students still check them by hand.

This project automates that work. Given a programme's start page, it:

1. crawls the university site, using a small model to decide which links are worth reading;
2. extracts requirements and deadlines into a strict schema with a large model;
3. **checks in code that every quote really appears in its source**, and flags facts whose quote does not;
4. loads the result into PostgreSQL, where a Streamlit catalog shows it to consultants.

> A wrong fact is worse than a missing one. The pipeline does not trust the model: it trusts the quote.

---

## Pipeline

```mermaid
flowchart LR
    A[Programme start page] --> B[Fetch HTML]
    B --> C[Find links<br/>+ heading & context]
    C --> D{Claude Haiku<br/>link triage}
    D -- relevant --> E[Read page / PDF<br/>PyMuPDF]
    D -- follow --> C
    E --> F[Source bundle<br/>=== SOURCE: url ===]
    F --> G[Claude Opus<br/>structured extraction]
    G --> H[Quote verification<br/>draft / needs_review]
    H --> I[(PostgreSQL)]
    I --> J[Streamlit catalog]
```

| Stage | File | What it does |
|---|---|---|
| Crawl | [`app/parser/parser.py`](app/parser/parser.py) | Downloads the start page and collects every link with its text, nearest heading and surrounding sentence. Drops junk links (social media, logins, images). |
| Link triage | `find_relevant_links` | **Claude Haiku** gives a verdict per link: `relevant` (read it) and `follow` (explore one level deeper). The crawl is 2 levels deep with a shared `visited` set. If Haiku fails, the pipeline reads *all* links rather than risk missing the bando. |
| Extraction | `extract` | **Claude Opus** with Pydantic structured output ([`schemas.py`](app/parser/schemas.py)). The system prompt covers which academic year to target, applicant groups, alternative requirements, and "unknown is not *no*". |
| Verification | `verify_quotes` / loader | Every fact's quote is searched for in the text of *its own* source after whitespace normalisation. Found → `draft`, not found → `needs_review`. |
| Load | [`app/loader/loader.py`](app/loader/loader.py) | One transaction: get-or-create university, programme, source and admission cycle, then insert the facts. Re-runs delete only machine-made, unreviewed rows (`origin = 'parser'`), so human-verified data is never overwritten. |
| UI | [`app/admin/streamlit_app.py`](app/admin/streamlit_app.py) | Catalog for consultants built on the `catalog` SQL view. |

## Design decisions

- **Evidence on every fact.** Each requirement and deadline carries `source_url`, a verbatim `quote`, a `locator` (e.g. `§7, p.11`) and a `verification_status`. A fact without a source does not get into the database.
- **Unknown ≠ no.** If a bando does not mention an English requirement, the status is `unknown`, not `not_required`. The model may set `not_required` only when a source says so explicitly.
- **Applicant groups.** EU applicants and non-EU applicants from abroad often have different deadlines and routes (Universitaly pre-enrolment, visa). Rules are stored per group, not merged.
- **Alternatives are modelled.** "IELTS 5.5 *or* TOEFL 72 *or* Cambridge B2" becomes three rows that share one `option_group`.
- **Two models, two jobs.** A cheap model triages dozens of links per page, and the expensive model reads only what matters.
- **Schema split.** The full extraction schema hit the API's structured-output grammar limit, so it is split into `MainExtraction` (cycle, requirements, deadlines) and `MoneyExtraction` (fees, quotas).
- **Year logic.** The model gets today's date. When next year's call is not published yet, it extracts the latest published year and labels it, because last year's rules are still useful to students.

## Example result

Sapienza University of Rome, *Applied Computer Science and Artificial Intelligence* (2026/27), test run:

- **23** requirements and **7** deadlines extracted from the programme page and the linked admission PDFs;
- **29 of 30** quotes found verbatim in their sources. The remaining one was flagged `needs_review` automatically.

A hand-entered ground-truth seed for the same programme ([`sql/seed_acsai_2026.sql`](sql/seed_acsai_2026.sql)) is used to measure accuracy.

## Data model

```
universities → programs → admission_cycles ─┬─ requirements  ─→ requirement_types, tests
                                            ├─ deadlines
                                            ├─ fees
                                            └─ quotas
                         sources ←── every fact (source_id, quote, locator, verification_status, origin)
```

10 tables in SQLAlchemy 2 ([`app/db/models.py`](app/db/models.py)) with Alembic migrations. CHECK constraints mirror the Pydantic literals, so an invalid value fails at both layers.

## Stack

Python 3.13 · Anthropic API (Claude Opus, Claude Haiku, structured outputs) · Pydantic 2 · requests · BeautifulSoup · PyMuPDF · PostgreSQL 17 (Docker) · SQLAlchemy 2 · Alembic · Streamlit

## Running it

```bash
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # set the DB password
export ANTHROPIC_API_KEY=...

docker compose up -d
alembic upgrade head

python app/parser/parser.py     # programmes listed in app/parser/universities.json → out/<code>_*.json
python -m app.loader.loader <code>   # e.g. unipd_psych → PostgreSQL
streamlit run app/admin/streamlit_app.py
```

The full database setup guide (in Russian) is in [`docs/SETUP_ru.md`](docs/SETUP_ru.md).

## Status

Working end to end on single programmes. Next steps:

- fee and quota extraction (`MoneyExtraction`) with prompt caching for shared bandi;
- runs on more universities (Padova, Bologna, Politecnico di Milano) and an accuracy report against hand-checked data;
- change detection: re-run only when a source document changes;
- scheduled runs and a review queue for `needs_review` facts.

## Authors

- **Ersaiyn Maratov**: extraction pipeline (crawler, Haiku link triage, Opus extraction, prompts, quote verification).
- **[Asylzhan](https://github.com/a-iliyassov)**: database design, migrations, loader, Streamlit catalog.

Built as a pilot for an education agency that helps students apply to Italian universities.
