"""The structured output every extractor returns, and how it is normalised for scoring."""

from __future__ import annotations

from pydantic import BaseModel, Field

from vndoc import normalize as N


class Field_(BaseModel):
    value: str | None = Field(None, description="The value as printed, or null when it is not on the receipt")
    confidence: float = Field(0.0, ge=0.0, le=1.0, description="How sure the reader is, 0 to 1")


class Extraction(BaseModel):
    seller: Field_ = Field(default_factory=Field_)
    address: Field_ = Field(default_factory=Field_)
    date: Field_ = Field(default_factory=Field_)
    time: Field_ = Field(default_factory=Field_)
    total: Field_ = Field(default_factory=Field_)

    def normalised(self) -> dict:
        """Values in the form the ground truth uses, plus each field's confidence."""
        return {
            "seller": N.seller(self.seller.value) or None,
            "address": N.address(self.address.value) or None,
            "date": N.date(self.date.value),
            "time": N.time(self.time.value),
            "total": N.amount(self.total.value),
            "confidence": {f: getattr(self, f).confidence for f in N.FIELDS},
        }


JSON_SCHEMA = {
    "name": "receipt",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "required": list(N.FIELDS),
        "properties": {
            f: {
                "type": "object",
                "additionalProperties": False,
                "required": ["value", "confidence"],
                "properties": {"value": {"type": ["string", "null"]}, "confidence": {"type": "number"}},
            }
            for f in N.FIELDS
        },
    },
}
