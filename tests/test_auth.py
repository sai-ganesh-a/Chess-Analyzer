from tests.conftest import login_user, register_user


class TestRegistration:
    def test_register_creates_user(self, client, db):
        from app.models import User

        response = register_user(client)
        assert response.status_code == 200
        assert User.query.filter_by(username="tester").first() is not None

    def test_duplicate_username_rejected(self, client):
        register_user(client)
        response = register_user(client, email="different@example.com")
        assert b"already taken" in response.data

    def test_password_mismatch_rejected(self, client):
        response = client.post("/auth/register", data={
            "username": "mismatcher", "email": "mismatcher@example.com",
            "password": "SecurePass123", "confirm_password": "DifferentPass123",
        })
        assert b"must match" in response.data


class TestLogin:
    def test_login_with_valid_credentials(self, client):
        register_user(client)
        response = login_user(client)
        assert response.status_code == 200
        assert b"Dashboard" in response.data or b"Welcome" in response.data

    def test_login_with_invalid_password_rejected(self, client):
        register_user(client)
        response = login_user(client, password="WrongPassword")
        assert b"Invalid username" in response.data

    def test_logout_clears_session(self, client):
        register_user(client)
        login_user(client)
        response = client.get("/auth/logout", follow_redirects=True)
        assert response.status_code == 200
        dashboard_response = client.get("/dashboard")
        assert dashboard_response.status_code in (302, 401, 403)
