import asyncio
from pathlib import Path

import pytest

from services.gemini_service import analyze_report_files

pytestmark = pytest.mark.integration

FIXTURE_PDF = Path(__file__).parent / "fixtures" / "sample.pdf"


def test_gemini_analyzes_pdf_end_to_end():
    data = FIXTURE_PDF.read_bytes()
    assert data.startswith(b"%PDF-")

    result = asyncio.run(analyze_report_files([(data, "application/pdf")]))

    assert isinstance(result["overall_summary"], str)
    assert result["overall_summary"].strip()
    assert isinstance(result["reports"], list)
    assert len(result["reports"]) > 0
