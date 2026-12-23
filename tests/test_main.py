import pytest
from fastapi import HTTPException

from main import validate_url
from app import health, validate_public_url


@pytest.mark.parametrize("url", [
    "https://example.com",
    "http://localhost:8080/path",
])
def test_accepts_valid_urls(url):
    validate_url(url)


@pytest.mark.parametrize("url", [
    "example.com",
    "ftp://example.com",
    "https://user:pass@example.com",
    "https://example.com/some page",
])
def test_rejects_invalid_urls(url):
    with pytest.raises(ValueError):
        validate_url(url)


def test_health_endpoint():
    assert health()["status"] == "ok"


@pytest.mark.parametrize("url", [
    "http://127.0.0.1",
    "http://localhost",
    "http://192.168.1.1",
])
def test_web_demo_rejects_private_urls(url):
    with pytest.raises(HTTPException):
        validate_public_url(url)
