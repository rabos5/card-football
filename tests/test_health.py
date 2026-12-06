import requests


def test_healthz(server_url: str) -> None:
    response = requests.get(f"{server_url}/healthz", timeout=5)
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
