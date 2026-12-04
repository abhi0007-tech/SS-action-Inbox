"""Opt-in behavior checks against the configured Groq model (real API calls)."""
import os

import pytest

from app.processing import extract_tasks


@pytest.mark.skipif(os.getenv("RUN_LIVE_GROQ_TESTS") != "1",
                    reason="Set RUN_LIVE_GROQ_TESTS=1 to make real Groq API calls")
@pytest.mark.parametrize("text,expected_count", [
    ("Please pay Priya INR 1200 for dinner by Friday. Amount: INR 1200. "
     "Recipient: Priya. Pay now. Choose payment method. View details.", 1),
    ("Payment successful. INR 1200 paid to Priya. Transaction completed. "
     "Share receipt. Download receipt. View details. Home.", 0),
    ("Bank transfer pending. INR 1200 to Priya. Transaction processing. "
     "View details. Help. Home.", 0),
    ("Please pay the INR 850 electricity bill by Friday. "
     "Also email the project update to Priya by Monday.", 2),
    ("Payment received, thank you. Please email me the receipt.", 1),
])
def test_only_genuine_unfinished_actions(text, expected_count):
    result = extract_tasks(text)
    assert len(result.tasks) == expected_count, result.model_dump()
