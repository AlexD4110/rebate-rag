"""Records shared across the package."""

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Utility = Literal["PGE", "OTHER"]
Status = Literal["open", "waitlist", "fully_reserved", "closed"]
Verdict = Literal["qualifies", "may_qualify", "over_limit"]
Audience = Literal["homeowner"]
IncentiveType = Literal["free_install", "rebate", "financing", "bill_discount"]

HOUSEHOLD_SIZES = range(1, 9)

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
ZipCode = Annotated[str, StringConstraints(pattern=r"^\d{5}$")]
ZipPrefix = Annotated[str, StringConstraints(pattern=r"^\d{3}(\d{2})?$")]
HttpsUrl = Annotated[str, StringConstraints(pattern=r"^https://\S+$")]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class IncomeTable(Record):
    """Highest yearly income for each household size, for one area."""

    area: str | None = None
    limits: dict[int, int]

    @model_validator(mode="after")
    def _covers_every_size(self) -> Self:
        if set(self.limits) != set(HOUSEHOLD_SIZES):
            raise ValueError("limits must list household sizes 1 to 8")
        return self


class IncomeRule(Record):
    tables: list[IncomeTable] = Field(min_length=1)
    # Incomes at or below the floor belong to a different program.
    floor: IncomeTable | None = None
    valid_through: date | None = None
    source_doc_id: Slug


class Program(Record):
    program_id: Slug
    name: str
    administrator: str
    summary: str
    utilities: list[Utility] = Field(min_length=1)
    territory: Literal["all"] | list[ZipPrefix]
    audience: Audience
    incentive_type: IncentiveType
    income_rule: IncomeRule | None = None
    # Set when there is an income test but no dollar table to check it against.
    income_note: str | None = None
    # Set when the service area is narrower than `territory` can express.
    location_note: str | None = None
    requirements: list[str] = []
    status: Status
    status_as_of: date
    deadline: date | None = None
    source_doc_ids: list[Slug] = Field(min_length=1)
    apply_label: str | None = None
    apply_url: HttpsUrl | None = None
    notice_url: HttpsUrl | None = None

    @model_validator(mode="after")
    def _has_the_link_its_status_needs(self) -> Self:
        if self.status in ("open", "waitlist") and not (self.apply_url and self.apply_label):
            raise ValueError(f"{self.program_id}: needs apply_url and apply_label")
        if (self.status in ("fully_reserved", "closed") or self.deadline) and not self.notice_url:
            raise ValueError(f"{self.program_id}: needs notice_url")
        return self


class ProgramFile(Record):
    """The shape of `data/programs/programs.json`."""

    verified_on: date
    programs: list[Program]

    @model_validator(mode="after")
    def _ids_are_unique(self) -> Self:
        ids = [program.program_id for program in self.programs]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate program_id")
        return self


class Household(Record):
    zip: ZipCode
    utility: Utility
    household_size: int = Field(ge=HOUSEHOLD_SIZES.start, lt=HOUSEHOLD_SIZES.stop)
    income_min: int = Field(ge=0)
    income_max: int | None = None  # None for the open-ended top band


class RuleResult(Record):
    rule: Literal["income", "location", "requirement"]
    outcome: Literal["passed", "failed", "unknown"]
    text: str
    source_doc_id: Slug


class ProgramMatch(Record):
    program: Program
    status: Status
    verdict: Verdict
    rules: list[RuleResult]
