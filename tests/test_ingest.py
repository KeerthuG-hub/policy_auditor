"""
test_ingest.py — Tests for Stage 1 ingestion.
"""

import pytest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.audit.ingest import ingest_company


class TestIngest:
    """Tests for document ingestion."""

    def test_ingest_meridian_goods(self):
        """Should successfully ingest meridian_goods documents."""
        result = ingest_company("meridian_goods")
        assert "policy_chunks" in result
        assert "bot_chunks" in result
        assert len(result["policy_chunks"]) > 0
        assert len(result["bot_chunks"]) > 0

    def test_ingest_northwind_travel(self):
        """Should successfully ingest northwind_travel documents."""
        result = ingest_company("northwind_travel")
        assert len(result["policy_chunks"]) > 0
        assert len(result["bot_chunks"]) > 0

    def test_ingest_nonexistent_company(self):
        """Should raise FileNotFoundError for unknown company."""
        with pytest.raises(FileNotFoundError):
            ingest_company("nonexistent_company_xyz")

    def test_chunks_have_content(self):
        """Each chunk should have non-empty content and metadata."""
        result = ingest_company("meridian_goods")
        for chunk in result["policy_chunks"]:
            assert chunk.content.strip() != ""
            assert chunk.source_file != ""
            assert chunk.section_title != ""

    def test_bot_chunks_are_rules(self):
        """Bot chunks should be split by RULE declarations."""
        result = ingest_company("meridian_goods")
        for chunk in result["bot_chunks"]:
            assert chunk.section_title.startswith("RULE:")
