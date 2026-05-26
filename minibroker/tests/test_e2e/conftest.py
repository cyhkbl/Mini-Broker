"""E2E test fixtures — requires docker-compose up."""
import os

import pytest
import requests

BASE_URL = os.getenv("E2E_BASE_URL", "http://localhost:8000")


@pytest.fixture(scope="session")
def base_url():
    return BASE_URL


@pytest.fixture(scope="session")
def api(base_url):
    """HTTP client for the running API."""

    class ApiClient:
        def __init__(self, base: str):
            self.base = f"{base}/api/v1"
            self._token = None

        def _headers(self):
            h = {"Content-Type": "application/json"}
            if self._token:
                h["Authorization"] = f"Bearer {self._token}"
            return h

        def login(self, username="admin", password="secret"):
            resp = requests.post(
                f"{self.base}/auth/token",
                json={"username": username, "password": password},
            )
            resp.raise_for_status()
            self._token = resp.json()["access_token"]
            return self._token

        def get(self, path, **kwargs):
            return requests.get(f"{self.base}{path}", headers=self._headers(), **kwargs)

        def post(self, path, **kwargs):
            return requests.post(f"{self.base}{path}", headers=self._headers(), **kwargs)

        def put(self, path, **kwargs):
            return requests.put(f"{self.base}{path}", headers=self._headers(), **kwargs)

        def delete(self, path, **kwargs):
            return requests.delete(f"{self.base}{path}", headers=self._headers(), **kwargs)

    client = ApiClient(base_url)
    return client
