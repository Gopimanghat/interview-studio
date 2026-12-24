import pytest


@pytest.mark.parametrize("path", ["/login", "/signup"])
def test_authenticated_user_is_redirected_from_auth_pages(client, path):
    response = client.get(path, follow_redirects=False)

    assert response.status_code == 302
    assert response.headers["location"] == "/app"
