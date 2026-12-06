import httpx

from security.oss_inventory import describe, metadata_client


def test_metadata_client_verifies_certificates(monkeypatch):
    original = httpx.Client
    options = {}

    def capture(**kwargs):
        options.update(kwargs)
        return original(**kwargs)

    monkeypatch.setattr(httpx, "Client", capture)
    with metadata_client():
        assert options["verify"] is True
        assert options["follow_redirects"] is False
        assert options["base_url"] == "https://pypi.org"


def test_redirect_cannot_move_metadata_request_to_another_host(monkeypatch):
    requests = []

    def respond(request):
        requests.append(str(request.url))
        return httpx.Response(
            302, headers={"Location": "https://untrusted.example/metadata"}
        )

    monkeypatch.setattr("security.oss_inventory.time.sleep", lambda _: None)
    with metadata_client(transport=httpx.MockTransport(respond)) as client:
        item = describe({"name": "demo", "version": "1.0"}, client=client)
    assert len(requests) == 3
    assert all(url.startswith("https://pypi.org/pypi/") for url in requests)
    assert item["error"] and item["license"] == "UNKNOWN"


def test_certificate_failure_is_reported_as_failed_metadata(monkeypatch):
    def respond(request):
        raise httpx.ConnectError("certificate verification failed", request=request)

    monkeypatch.setattr("security.oss_inventory.time.sleep", lambda _: None)
    with metadata_client(transport=httpx.MockTransport(respond)) as client:
        item = describe({"name": "demo", "version": "1.0"}, client=client)
    assert "certificate verification failed" in item["error"]


def test_successful_retry_clears_prior_transport_error(monkeypatch):
    attempts = []

    def respond(request):
        attempts.append(request)
        if len(attempts) == 1:
            raise httpx.ConnectError("temporary connection failure", request=request)
        return httpx.Response(200, json={"info": {"license_expression": "MIT"}})

    monkeypatch.setattr("security.oss_inventory.time.sleep", lambda _: None)
    with metadata_client(transport=httpx.MockTransport(respond)) as client:
        item = describe({"name": "demo", "version": "1.0"}, client=client)
    assert item["license"] == "MIT" and item["error"] is None
