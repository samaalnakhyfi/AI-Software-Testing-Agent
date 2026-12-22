import pytest

from main import validate_url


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
