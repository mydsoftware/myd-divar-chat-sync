from pathlib import Path

import pytest

from myd_chat_sync.collectors.windows import (
    _safe_conversation_id,
    create_profile,
    list_profiles,
    validate_profile_name,
)


def test_validate_profile_name():
    assert validate_profile_name("account-1") == "account-1"
    with pytest.raises(ValueError):
        validate_profile_name("../default")
    with pytest.raises(ValueError):
        validate_profile_name("name with spaces")


def test_create_and_list_profiles(tmp_path: Path):
    create_profile("personal", tmp_path)
    create_profile("work", tmp_path)
    assert list_profiles(tmp_path) == ["personal", "work"]


@pytest.mark.parametrize("href,expected", [
    ("/chat/waI42N2O", "waI42N2O"),
    ("https://divar.ir/chat/a915ba4e-ebb8-4f36-9d03-9f35a9906457", "a915ba4e-ebb8-4f36-9d03-9f35a9906457"),
    ("/chat/postchi", None),
    ("/chat/id/extra", None),
    ("https://example.com/chat/id", None),
    ("/about", None),
])
def test_safe_conversation_id(href, expected):
    assert _safe_conversation_id(href) == expected
