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


def test_browsers_must_revalidate_the_page_and_scripts(server_url: str) -> None:
    """Without this, browsers keep running old JS after an update."""
    for path in ("/", "/js/store.js"):
        response = requests.get(server_url + path, timeout=5)
        assert response.headers["cache-control"] == "no-cache", path
        again = requests.get(
            server_url + path,
            headers={"If-None-Match": response.headers["etag"]},
            timeout=5,
        )
        assert again.status_code == 304  # unchanged files are not resent
