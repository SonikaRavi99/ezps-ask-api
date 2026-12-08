"""Golden few-shot selection for NL→SQL prompts."""

from __future__ import annotations

from app.context_loader import load_golden_few_shot
from app.settings import Settings


def test_milestone_question_prioritizes_milestone_goldens(tmp_path) -> None:
    gdir = tmp_path / "golden_queries"
    gdir.mkdir()
    (gdir / "01_other.sql").write_text(
        "/* Intent: unrelated */\nSELECT 1 AS x FROM dbo.Project AS p WHERE p.OrganizationID = 1",
        encoding="utf-8",
    )
    (gdir / "25_missed_milestones_by_milestone_type.sql").write_text(
        "/* Intent: Which milestone types account for most missed milestones? */\n"
        "SELECT mt.Name FROM dbo.ProjectMilestoneType AS mt WHERE mt.OrganisationId = 1",
        encoding="utf-8",
    )
    (gdir / "33_list_milestone_types.sql").write_text(
        "/* Intent: List all milestone types */\n"
        "SELECT mt.Id, mt.Name FROM dbo.ProjectMilestoneType AS mt WHERE mt.OrganisationId = 1",
        encoding="utf-8",
    )
    settings = Settings(
        golden_queries_dir=gdir,
        max_llm_golden_chars=5000,
        max_exploratory_golden_examples=3,
    )
    text = load_golden_few_shot(
        settings,
        question="Which milestone types account for most missed milestones?",
    )
    assert "25_missed_milestones_by_milestone_type.sql" in text
    # Unrelated zero-score goldens are no longer stuffed into the exploratory prompt
    assert "01_other.sql" not in text
    assert "33_list_milestone_types.sql" in text
    assert text.index("25_missed_milestones") < text.index("33_list_milestone")


def test_pinned_tables_always_included_even_with_tight_budget(tmp_path) -> None:
    from pathlib import Path

    from app.context_loader import load_schema_snippet

    csv_path = Path(__file__).resolve().parents[2] / "schema_exports" / "live_tables_columns.csv"
    if not csv_path.is_file():
        return
    settings = Settings(
        schema_tables_csv=csv_path,
        schema_source="csv",
        schema_slice_enabled=True,
        schema_slice_mode="keyword",
        schema_slice_always_tables="Project,ProjectCost,InventorySupplier",
        max_llm_schema_chars=4000,  # intentionally tiny — pins must still appear
    )
    text = load_schema_snippet(
        settings,
        question="Which suppliers show increasing delivery delays over time?",
    )
    assert "ProjectCost" in text
    assert "InventorySupplier" in text
