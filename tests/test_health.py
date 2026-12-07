import requests


def test_healthz(server_url: str) -> None:
    response = requests.get(f"{server_url}/healthz", timeout=5)
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_static_frontend_served(server_url: str) -> None:
    index = requests.get(f"{server_url}/", timeout=5)
    assert index.status_code == 200
    assert "/js/app.js" in index.text and "/css/app.css" in index.text
    assert requests.get(f"{server_url}/js/app.js", timeout=5).status_code == 200
