import pytest


@pytest.fixture
def strong_password() -> str:
    return "Orascom#Hse2026!Safe"


@pytest.fixture
def alt_strong_password() -> str:
    return "Orascom#New2026!Pass"
