import io
import urllib.error

import pytest

from lifecycle import common


class Resp(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_http_parses_json(monkeypatch):
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout: Resp(b'{"a": 1}'))
    assert common.http("GET", "http://h/x") == (200, {"a": 1})


@pytest.mark.parametrize("code,error", [(403, common.WorkflowError), (503, common.TransientError)])
def test_http_errors(monkeypatch, code, error):
    def fail(req, timeout):
        raise urllib.error.HTTPError(req.full_url, code, "x", {}, io.BytesIO(b'{"user": "anna@innovatech.test"}'))

    monkeypatch.setattr("urllib.request.urlopen", fail)
    with pytest.raises(error) as e:
        common.http("GET", "http://h/admin/x")
    assert "anna" not in str(e.value)  # response bodies may hold personal data


def test_http_network_error_is_transient(monkeypatch):
    def fail(req, timeout):
        raise urllib.error.URLError("refused")

    monkeypatch.setattr("urllib.request.urlopen", fail)
    with pytest.raises(common.TransientError):
        common.http("GET", "http://h/x")


def test_http_accepts_listed_status(monkeypatch):
    def fail(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 409, "x", {}, io.BytesIO(b""))

    monkeypatch.setattr("urllib.request.urlopen", fail)
    assert common.http("POST", "http://h/x", body={}, ok=(201, 409)) == (409, None)
