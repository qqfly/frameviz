"""Keep ephemeral Viewer credentials out of pytest tracebacks and captured logs."""
import re

import pytest


_CREDENTIAL = re.compile(r"(?i)(\b(?:business_token|auth_token|token)=)[\w.%+~/-]+")


def _redact(text):
    return _CREDENTIAL.sub(r"\1[redacted]", text)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport():
    report = (yield).get_result()
    if report.failed:
        # Playwright includes the full navigation URL in errors. Keep the
        # original failure, call stack, timeout, view identity and exit code.
        original = report.longreprtext
        sanitized = _redact(original)
        if sanitized != original:
            report.longrepr = sanitized
    report.sections[:] = [(name, _redact(text)) for name, text in report.sections]
