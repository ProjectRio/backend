"""
Tests for POST /change_password/: only the code from a reset request may change
a password, and only once.

These wipe the database, so they need a disposable one (see helpers.wipe_db).
"""

import pytest
import requests

from helpers import BASE_URL, User, db, wipe_db

NEW_PASSWORD = 'a-new-password'
MISSING = object()


def password_hashes():
    rows = db.query('SELECT id, password FROM rio_user ORDER BY id', ())
    return {row['id']: row['password'] for row in rows}


def stored_code(user):
    return db.query('SELECT active_url FROM rio_user WHERE id = %s', (user.pk,))[0]['active_url']


def change_password(**body):
    body = {key: value for key, value in body.items() if value is not MISSING}
    return requests.post(f'{BASE_URL}/change_password/', json=body)


def log_in(user, password):
    return requests.post(f'{BASE_URL}/login/', json={'Email': user.email, 'Password': password})


@pytest.fixture
def user(server):
    """A verified user, so with no reset code outstanding."""
    wipe_db()
    user = User({'Username': 'resetuser', 'Email': 'resetuser@example.invalid', 'Password': 'old-password'})
    user.register()
    assert user.verify_user()
    assert stored_code(user) is None
    return user


@pytest.fixture
def code(user):
    """The code a reset request stores. The route saves it before it sends the
    email, so this works without a mail server."""
    requests.post(f'{BASE_URL}/request_password_change/', json={'username_or_email': user.username})
    code = stored_code(user)
    assert code
    return code


@pytest.mark.parametrize('bad_code', [MISSING, None, '', ' ', 'not-a-code', 0, False, [], {}],
                         ids=lambda value: 'missing' if value is MISSING else repr(value))
def test_anything_but_a_reset_code_is_refused(user, bad_code):
    before = password_hashes()

    response = change_password(active_url=bad_code, password=NEW_PASSWORD)

    assert password_hashes() == before
    assert response.status_code == 422


def test_reset_code_changes_only_its_own_account_once(user, code):
    before = password_hashes()

    assert change_password(active_url=code, password=NEW_PASSWORD).status_code == 200

    after = password_hashes()
    assert [pk for pk in before if before[pk] != after[pk]] == [user.pk]
    assert log_in(user, NEW_PASSWORD).status_code == 200

    assert change_password(active_url=code, password='another-password').status_code == 422
    assert password_hashes() == after


@pytest.mark.parametrize('no_password', [MISSING, None, ''], ids=['missing', 'null', 'empty'])
def test_reset_needs_a_password_and_keeps_the_code(user, code, no_password):
    before = password_hashes()

    response = change_password(active_url=code, password=no_password)

    assert response.status_code == 400
    assert password_hashes() == before
    assert stored_code(user) == code
