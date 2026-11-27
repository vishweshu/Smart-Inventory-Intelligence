from app.services.ambiguity_service import (
    analyze_instruction,
    evaluate_ambiguity_benchmark,
    resolve_clarification,
)


def test_all_seven_ambiguity_categories(db_session):
    cases = [
        ("Prioritize important orders.", "LEXICAL"),
        ("Reorder those materials.", "REFERENTIAL"),
        ("Order enough RM-102.", "QUANTITATIVE"),
        ("Deliver RM-102 soon.", "TEMPORAL"),
        ("Handle the critical orders.", "CONTEXTUAL"),
        ("Update all orders.", "SCOPE"),
        ("Can we order more RM-102?", "INTENT"),
    ]
    for text, expected_cat in cases:
        res = analyze_instruction(db_session, text, persist=True)
        assert res["detected_ambiguity"] is True, f"Failed to detect ambiguity for: {text}"
        assert res["ambiguity_category"] == expected_cat, f"Expected {expected_cat} for '{text}', got {res['ambiguity_category']}"
        assert res["uncertainty_score"] > 30


def test_unambiguous_instructions_not_over_flagged(db_session):
    clear_inputs = [
        "How much RM-102 is available right now?",
        "Which materials are at risk of running out?",
        "Why is order ORD-1005 delayed?",
        "Create a purchase order proposal for 100 units of RM-102 by 2026-12-10.",
    ]
    for text in clear_inputs:
        res = analyze_instruction(db_session, text, persist=False)
        assert res["detected_ambiguity"] is False
        assert res["ambiguity_category"] == "NO_AMBIGUITY"
        assert res["uncertainty_band"] == "LOW"


def test_clarification_and_correction_workflow(db_session):
    amb = analyze_instruction(db_session, "Prioritize the urgent orders.", persist=True)
    assert amb["id"] is not None

    resolved = resolve_clarification(
        db_session,
        ambiguity_record_id=amb["id"],
        selected_interpretation="Orders with the earliest Customer Request Date (CRD).",
    )
    assert resolved["resolution_status"] == "RESOLVED"

    corrected = resolve_clarification(
        db_session,
        ambiguity_record_id=amb["id"],
        selected_interpretation="Orders with the highest customer priority tier (STRATEGIC / CRITICAL).",
        is_correction=True,
    )
    assert corrected["resolution_status"] == "CORRECTED"
    assert corrected["is_correction"] is True


def test_ambiguity_benchmark_metrics(db_session):
    bm = evaluate_ambiguity_benchmark(db_session)
    assert bm["dataset_size"] == 20
    assert bm["metrics"]["precision"] >= 0.90
    assert bm["metrics"]["recall"] >= 0.90
    assert bm["metrics"]["f1"] >= 0.90
