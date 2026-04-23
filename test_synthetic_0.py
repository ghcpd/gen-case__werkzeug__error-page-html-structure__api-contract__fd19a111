"""Regression test: HTTPException error page HTML structure changed unexpectedly."""
from werkzeug.exceptions import NotFound, BadRequest, Forbidden, default_exceptions
from markupsafe import escape


def test_http_exception_html_body_structure():
    """Verify that HTTPException.get_body() produces the expected HTML structure.

    The error page HTML should start with the standard doctype and html tag
    format that downstream consumers depend on for parsing.
    """
    exc = NotFound()
    body = exc.get_body()
    # The HTML should start with the standard prefix
    assert body.startswith("<!doctype html>\n<html lang=en>\n"), (
        f"Unexpected HTML structure in error page body: {body[:100]!r}"
    )
    # Should contain the status code and name in the title
    assert f"{exc.code} {escape(exc.name)}" in body
    # Should contain the description
    assert exc.get_description() in body
