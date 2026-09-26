from pathlib import Path

import httpx
import pytest

from app.object_storage import (
    LocalObjectStorage,
    StorageError,
    SupabaseObjectStorage,
    key_from_url,
    materialized_path,
)


def test_local_storage_round_trip_and_delete(tmp_path):
    storage = LocalObjectStorage(str(tmp_path))

    storage.put("answers/page.png", b"image-bytes", "image/png")

    assert storage.get("answers/page.png") == b"image-bytes"
    assert storage.delete("answers/page.png") is True
    assert storage.delete("answers/page.png") is False


@pytest.mark.parametrize(
    "url",
    ["", "/etc/passwd", "/uploads/../secret", "/uploads/../../secret"],
)
def test_object_urls_cannot_escape_storage(url):
    assert key_from_url(url) is None


def test_remote_object_is_materialized_only_for_the_context(monkeypatch, tmp_path):
    monkeypatch.setenv("OBJECT_STORAGE", "supabase")
    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_test")
    monkeypatch.setenv("SUPABASE_STORAGE_BUCKET", "examai-uploads")

    def fake_request(method, url, **kwargs):
        request = httpx.Request(method, url)
        return httpx.Response(200, request=request, content=b"remote-image")

    monkeypatch.setattr("app.object_storage.httpx.request", fake_request)

    with materialized_path("/uploads/answers/page.png") as path:
        assert path is not None
        temporary = Path(path)
        assert temporary.read_bytes() == b"remote-image"
        assert temporary.exists()

    assert not temporary.exists()


def test_supabase_storage_keeps_secret_in_headers_not_object_url(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_test")
    monkeypatch.setenv("SUPABASE_STORAGE_BUCKET", "examai-uploads")
    calls = []

    def fake_request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        request = httpx.Request(method, url)
        content = b"downloaded" if method == "GET" else b"{}"
        return httpx.Response(200, request=request, content=content)

    monkeypatch.setattr("app.object_storage.httpx.request", fake_request)
    storage = SupabaseObjectStorage()

    storage.put("answers/a page.png", b"upload", "image/png")
    assert storage.get("answers/a page.png") == b"downloaded"
    assert storage.delete("answers/a page.png") is True

    assert [call[0] for call in calls] == ["POST", "GET", "DELETE"]
    assert all("sb_secret_test" not in call[1] for call in calls)
    assert calls[0][2]["headers"]["apikey"] == "sb_secret_test"
    assert "a%20page.png" in calls[0][1]


def test_unknown_storage_provider_is_rejected(monkeypatch):
    from app.object_storage import get_storage

    monkeypatch.setenv("OBJECT_STORAGE", "unknown")
    with pytest.raises(StorageError, match="Unsupported"):
        get_storage()
