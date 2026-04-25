from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class QuestionCreate(BaseModel):
    text: str = Field(..., min_length=20, description="Scientific hypothesis or question")

    model_config = {"json_schema_extra": {"example": {
        "text": (
            "Supplementing C57BL/6 mice with Lactobacillus rhamnosus GG for 4 weeks "
            "will reduce intestinal permeability by at least 30% compared to controls, "
            "measured by FITC-dextran assay, due to upregulation of tight junction "
            "proteins claudin-1 and occludin"
        )
    }}}


class QuestionAnalysis(BaseModel):
    domain: str = Field(..., description="Primary scientific domain")
    subdomain: str = Field(..., description="Specific subdomain or field")
    organism_or_subject: Optional[str] = Field(None, description="Model organism, cell line, or subject")
    intervention: str = Field(..., description="Experimental intervention or treatment")
    measurement: str = Field(..., description="Primary outcome measure / assay")
    expected_outcome: str = Field(..., description="Stated or implied expected result")
    key_variables: list[str] = Field(default_factory=list, description="Independent and dependent variables")
    keywords: list[str] = Field(default_factory=list, description="Extracted scientific keywords")
    techniques: list[str] = Field(default_factory=list, description="Relevant laboratory techniques identified")
    complexity_score: float = Field(..., ge=0, le=1, description="Estimated experimental complexity 0-1")
    safety_flags: list[str] = Field(default_factory=list, description="Any biosafety or chemical hazard flags")


class QuestionResponse(BaseModel):
    id: str = Field(..., description="MongoDB document ID")
    text: str
    analysis: QuestionAnalysis
    status: str = Field(default="analyzed", description="Processing status")
    created_at: datetime
    updated_at: datetime
