"""CORA analysis pipeline.

Step 3 will implement the full pipeline:
- build a strict-JSON prompt for Google Gemini
- send reviews in small chunks
- validate the response structure, ranges and review IDs
- retry once on invalid output, then persist results atomically
- run from the command line against data/sample_reviews.csv
"""

from __future__ import annotations

SENTIMENTS = ("positive", "neutral", "negative")
URGENCIES = ("low", "medium", "high")


class AnalysisError(Exception):
    """Error raised by the analysis pipeline with a stable error code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def analyze_batch(batch_id: int) -> dict:
    """Analyse all pending reviews in a batch. Implemented in step 3."""
    raise NotImplementedError("The analysis pipeline is implemented in step 3.")
