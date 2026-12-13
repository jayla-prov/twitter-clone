from fastapi.testclient import TestClient
from app import create_app


def test_signup_login_post(tmp_path):
    app = create_app(tmp_path / "test.db")

    with TestClient(app) as client:
        client.post('/create_user', data={
            'username': 'jayla',
            'password': 'hello123',
            'confirm': 'hello123'
        })

        client.post('/login', data={
            'username': 'jayla',
            'password': 'hello123'
        })

        client.post('/create_message', data={
            'message': 'Hello CMC everyone!'
        })

        response = client.get('/')

        assert response.status_code == 200
        assert 'Hello CMC everyone!' in response.text
        assert 'jayla' in response.text


def test_rejected_requests(tmp_path):
    app = create_app(tmp_path / "test.db")

    with TestClient(app) as client:
        client.post('/create_user', data={
            'username': 'jayla',
            'password': 'hello123',
            'confirm': 'hello123'
        })

        client.post('/login', data={
            'username': 'jayla',
            'password': 'wrongpassword'
        })

        response = client.get('/')

        assert 'Logout' not in response.text
        assert 'Login' in response.text

        client.post('/create_message', data={
            'message': 'This should not be posted'
        })

        response = client.get('/')

        assert 'This should not be posted' not in response.text


def test_sql_injection(tmp_path):
    app = create_app(tmp_path / "test.db")

    with TestClient(app) as client:
        client.post('/create_user', data={
            'username': 'jayla',
            'password': 'hello123',
            'confirm': 'hello123'
        })

        client.post('/login', data={
            'username': "jayla' OR '1'='1",
            'password': 'wrongpassword'
        })

        response = client.get('/')

        assert 'Logout' not in response.text
        assert 'Login' in response.text

        client.post('/login', data={
            'username': 'jayla',
            'password': 'hello123'
        })

        response = client.get('/')

        assert 'Logout' in response.text


def test_logout(tmp_path):
    app = create_app(tmp_path / "test.db")

    with TestClient(app) as client:
        client.post('/create_user', data={
            'username': 'jayla',
            'password': 'hello123',
            'confirm': 'hello123'
        })

        client.post('/login', data={
            'username': 'jayla',
            'password': 'hello123'
        })

        response = client.get('/')

        assert 'Logout' in response.text

        client.get('/logout')

        client.post('/create_message', data={
            'message': 'Posted after logout'
        })

        response = client.get('/')

        assert 'Posted after logout' not in response.text
        assert 'Logout' not in response.text
        assert 'Login' in response.text