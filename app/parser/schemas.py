from datetime import date, time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

ApplicantGroup = Literal["all", "eu_and_equivalent", "non_eu_abroad", "unknown"]
PayerCategory = Literal["all", "italy_tax_resident", "foreign_tax_resident", "unknown"]
Status3 = Literal["required", "not_required", "unknown"]

RequirementTypeCode = Literal[
    "language_test", "admission_test", "pre_selection", "interview", "portfolio",
    "motivation_letter", "reference_letters", "cv", "transcript", "degree_recognition",
    "min_gpa", "prerequisites", "unclassified",
]

TestCode = Literal[
    "ielts", "toefl_ibt", "duolingo", "cambridge", "pte", "pte_general", "cefr_certificate",
    "ib_diploma", "gce", "english_taught_degree", "cent_s", "tolc_i", "tolc_e", "tolc_s",
    "tolc_f", "tolc_b", "english_tolc_i", "english_tolc_e", "sat", "gre", "gmat", "other",
]


# ===== Блок доказательств: обязателен у каждого факта =====
class Evidence(BaseModel):
    source_url: str = Field(description="URL from the '=== SOURCE: ... ===' header where this fact was found")
    quote: str = Field(min_length=1, description="Verbatim quote copied exactly from the source text, no paraphrasing")
    locator: str | None = Field(None, description="Where in the document, e.g. '§2.1, p.5'")


# ===== Год приёма (admission_cycles) =====
class Cycle(BaseModel):
    start_year: int = Field(ge=2020, le=2100)
    intake: Literal["fall", "spring"] = "fall"
    access_type: Literal["open", "restricted", "unknown"] = "unknown"
    cycle_status: Literal["not_published", "open", "closed", "unknown"] = "unknown"
    english_status: Status3 = "unknown"
    admission_test_status: Status3 = "unknown"
    note: str | None = None


# ===== Факты =====
class Requirement(Evidence):
    type: RequirementTypeCode
    test: TestCode | None = None
    raw_test_name: str | None = Field(None, description="Test name as written in the source, if test is 'other'")
    applicant_group: ApplicantGroup = "unknown"
    option_group: int | None = Field(None, gt=0, description="Requirements with the same number are alternatives: the applicant needs any one of them. Null if the requirement is mandatory on its own")
    is_conditional: bool = False
    min_score: Decimal | None = Field(None, ge=0)
    score_max: Decimal | None = Field(None, gt=0)
    min_cefr: Literal["A1", "A2", "B1", "B2", "C1", "C2"] | None = None
    taken_from: date | None = None
    taken_until: date | None = None
    note: str | None = None

    @model_validator(mode="after")
    def _check(self):
        if self.min_score is not None and self.score_max is not None and self.min_score > self.score_max:
            raise ValueError("min_score > score_max")
        if self.taken_from and self.taken_until and self.taken_until < self.taken_from:
            raise ValueError("taken_until < taken_from")
        return self


class Deadline(Evidence):
    deadline_type: Literal[
        "pre_selection", "application", "pre_enrollment", "admission_test",
        "requirement_submission", "ranking_publication", "enrollment",
        "deposit", "scholarship", "other",
    ]
    round: int | None = Field(None, gt=0)
    applicant_group: ApplicantGroup = "unknown"
    opens_date: date | None = None
    closes_date: date | None = None
    closes_time: time | None = None
    timezone: str = "Europe/Rome"

    @model_validator(mode="after")
    def _check(self):
        if self.opens_date and self.closes_date and self.closes_date < self.opens_date:
            raise ValueError("closes_date < opens_date")
        if self.closes_time is not None and self.closes_date is None:
            raise ValueError("closes_time без closes_date")
        return self


class Fee(Evidence):
    fee_type: Literal["tuition", "application_fee", "preselection_fee", "other"] = "tuition"
    applicant_group: ApplicantGroup = "all"
    payer_category: PayerCategory = "all"
    amount_min: Decimal | None = Field(None, ge=0)
    amount_max: Decimal | None = None
    currency: str = "EUR"
    period: Literal["per_year", "one_time", "per_round", "total"]
    note: str | None = None

    @model_validator(mode="after")
    def _check(self):
        if self.amount_min is not None and self.amount_max is not None and self.amount_max < self.amount_min:
            raise ValueError("amount_max < amount_min")
        return self


class Quota(Evidence):
    applicant_group: ApplicantGroup
    round: int | None = Field(None, gt=0)
    seats: int = Field(ge=0)
    note: str | None = None

class LinkVerdict(BaseModel):
    relevant: bool
    reason: str
    index: int
    follow: bool
    
class LinkVerdicts(BaseModel):
    docs: list[LinkVerdict] = []


class MainExtraction(BaseModel):
    cycle: Cycle
    requirements: list[Requirement] = []
    deadlines: list[Deadline] = []

class MoneyExtraction(BaseModel):
    fees: list[Fee] = []
    quotas: list[Quota] = []

# прошлый класс Extraction, не работает 400, запрос не правильный
# class Extraction(BaseModel):
#     cycle: Cycle
#     requirements: list[Requirement] = []
#     deadlines: list[Deadline] = []
#     fees: list[Fee] = []
#     quotas: list[Quota] = []


