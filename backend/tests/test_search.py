from app.search import domain_allowed


def test_domain_whitelist() -> None:
    assert domain_allowed("https://www.cdc.gov/test")
    assert not domain_allowed("https://example.com/post")
