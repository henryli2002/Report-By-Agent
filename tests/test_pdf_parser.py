import pytest
from report_by_agent.pdf_parser import extract_body


def test_extract_body_standard():
    content = "This is the body.\n# References\nSmith, J. (2020)..."
    assert extract_body(content) == "This is the body."


def test_extract_body_numbered():
    content = "This is the body.\n## 8. References\nSmith, J. (2020)..."
    assert extract_body(content) == "This is the body."


def test_extract_body_lowercase():
    content = "This is the body.\n# references\nSmith, J. (2020)..."
    assert extract_body(content) == "This is the body."


def test_extract_body_chinese():
    content = "This is the body.\n# 参考文献\nSmith, J. (2020)..."
    assert extract_body(content) == "This is the body."


def test_extract_body_bold():
    content = "This is the body.\n**References**\nSmith, J. (2020)..."
    assert extract_body(content) == "This is the body."


def test_extract_body_no_references():
    content = "This is the body."
    assert extract_body(content) == "This is the body."


def test_extract_body_bibliography():
    content = "This is the body.\n# 12. Bibliography\nSmith, J. (2020)..."
    assert extract_body(content) == "This is the body."
