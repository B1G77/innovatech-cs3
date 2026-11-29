import json
import logging

from portal.logs import JsonFormatter


def test_access_log_drops_query_string():
    # The OIDC callback carries code and state in the query; only the path may be logged.
    record = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
                               ("10.0.0.1:5000", "GET", "/callback?code=secret-code&state=abc", "1.1", 302), None)
    line = json.loads(JsonFormatter().format(record))
    assert "secret-code" not in line["msg"]
    assert "/callback" in line["msg"]
