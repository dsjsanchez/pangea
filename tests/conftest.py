import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from . import factories


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def user(db):
    return factories.make_user()


@pytest.fixture
def auth_client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def client_for(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


@pytest.fixture
def address(user):
    return factories.make_address(user)
