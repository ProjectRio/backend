'''Announcements the ProjectRio client shows in a popup at launch.

The client calls GET /client_announcements/?version=<its version> after its update check and shows
each announcement it hasn't shown before, in the same style as the update prompt. Admins write
them with the POST routes below.
'''
import time

from flask import request, jsonify, abort
from flask import current_app as app
from flask_jwt_extended import jwt_required
from sqlalchemy import or_

from ..decorators import api_key_check
from ..models import db, ClientAnnouncement
from ..user_util import get_user

cMAX_TITLE_LENGTH = 200
cMAX_BODY_LENGTH = 20000
cMAX_VERSION_LENGTH = 20
# Buttons a client can show with an announcement. The client only knows these names and ignores any
# other, and an action never carries a URL: check_update runs the client's own update check, which
# installs only from the signed GitHub releases built into that client.
cACTIONS = ('check_update',)


def parse_version(version):
    '''"2.3.0" or "v2.3.0" -> (2, 3, 0). None if it isn't purely dot-separated numbers.'''
    if not isinstance(version, str):
        return None
    version = version.strip()
    if version[:1] in ('v', 'V'):
        version = version[1:]
    parts = version.split('.')
    # ASCII digits only: str.isdigit() also accepts characters like "²" that int() refuses.
    if len(version) > cMAX_VERSION_LENGTH or not all(p.isascii() and p.isdigit() for p in parts):
        return None
    # Drop trailing zeros so "2.3", "2.3.0" and "2.3.0.0" compare equal, as the client's do.
    nums = [int(p) for p in parts]
    while len(nums) > 1 and nums[-1] == 0:
        nums.pop()
    return tuple(nums)


def applies_to_version(announcement, client_version):
    '''True if a client reporting client_version (a tuple, or None if unknown) should see it.

    A client that doesn't say its version only sees announcements with no version limits.
    '''
    if not announcement.min_version and not announcement.max_version:
        return True
    if client_version is None:
        return False
    low = parse_version(announcement.min_version) if announcement.min_version else None
    high = parse_version(announcement.max_version) if announcement.max_version else None
    if low is not None and client_version < low:
        return False
    if high is not None and client_version > high:
        return False
    return True


@app.route('/client_announcements/', methods=['GET'])
def client_announcements():
    '''Public. The announcements a client of ?version= should show now, oldest first.'''
    client_version = parse_version(request.args.get('version'))
    now = int(time.time())

    rows = ClientAnnouncement.query.filter(
        ClientAnnouncement.active == True,
        or_(ClientAnnouncement.starts_at == None, ClientAnnouncement.starts_at <= now),
        or_(ClientAnnouncement.expires_at == None, ClientAnnouncement.expires_at > now),
    ).order_by(ClientAnnouncement.id).all()

    announcements = [a.to_client_dict() for a in rows if applies_to_version(a, client_version)]
    return jsonify({'announcements': announcements}), 200


def _read_fields(data, announcement):
    '''Copy the editable fields present in data onto announcement, validating each.'''
    if 'title' in data:
        title = data['title']
        if not isinstance(title, str) or not title.strip() or len(title) > cMAX_TITLE_LENGTH:
            abort(400, description=f'title must be 1-{cMAX_TITLE_LENGTH} characters')
        announcement.title = title.strip()

    if 'body' in data:
        body = data['body']
        if not isinstance(body, str) or not body.strip() or len(body) > cMAX_BODY_LENGTH:
            abort(400, description=f'body must be 1-{cMAX_BODY_LENGTH} characters')
        announcement.body = body

    for field in ('min_version', 'max_version'):
        if field in data:
            value = data[field]
            if value in (None, ''):
                setattr(announcement, field, None)
            elif (isinstance(value, str) and len(value) <= cMAX_VERSION_LENGTH
                  and parse_version(value) is not None):
                setattr(announcement, field, value.strip())
            else:
                abort(400, description=f'{field} must be a version like "2.3.0", or null')

    for field in ('starts_at', 'expires_at'):
        if field in data:
            value = data[field]
            if value is None:
                setattr(announcement, field, None)
            elif isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                setattr(announcement, field, value)
            else:
                abort(400, description=f'{field} must be unix seconds, or null')

    if 'action' in data:
        if data['action'] in (None, ''):
            announcement.action = None
        elif data['action'] in cACTIONS:
            announcement.action = data['action']
        else:
            abort(400, description=f'action must be one of {", ".join(cACTIONS)}, or null')

    if 'active' in data:
        if not isinstance(data['active'], bool):
            abort(400, description='active must be true or false')
        announcement.active = data['active']

    low = parse_version(announcement.min_version) if announcement.min_version else None
    high = parse_version(announcement.max_version) if announcement.max_version else None
    if low is not None and high is not None and low > high:
        abort(400, description='min_version is newer than max_version')
    if (announcement.starts_at is not None and announcement.expires_at is not None
            and announcement.starts_at >= announcement.expires_at):
        abort(400, description='starts_at must be before expires_at')


@app.route('/client_announcements/create', methods=['POST'])
@jwt_required(optional=True)
@api_key_check(['Admin'])
def client_announcements_create():
    '''Admin. JSON: title, body (Markdown); optional min_version, max_version, starts_at,
    expires_at, action, active.'''
    data = request.get_json(silent=True) or {}
    if 'title' not in data or 'body' not in data:
        abort(400, description='title and body are required')

    user = get_user(request)
    announcement = ClientAnnouncement('', '', created_by=user.id if user else None)
    _read_fields(data, announcement)

    db.session.add(announcement)
    db.session.commit()
    return jsonify(announcement.to_admin_dict()), 200


@app.route('/client_announcements/update', methods=['POST'])
@jwt_required(optional=True)
@api_key_check(['Admin'])
def client_announcements_update():
    '''Admin. JSON: id, plus any fields to change. Send active: false to take one down.

    Clients that already showed an announcement won't show it again after an edit: create a new
    one for news everyone should see.
    '''
    data = request.get_json(silent=True) or {}
    announcement_id = data.get('id')
    if not isinstance(announcement_id, int) or isinstance(announcement_id, bool):
        abort(400, description='id is required')

    announcement = db.session.get(ClientAnnouncement, announcement_id)
    if announcement is None:
        abort(404, description='No announcement with that id')

    _read_fields(data, announcement)
    db.session.commit()
    return jsonify(announcement.to_admin_dict()), 200


@app.route('/client_announcements/list', methods=['POST'])
@jwt_required(optional=True)
@api_key_check(['Admin'])
def client_announcements_list():
    '''Admin. Every announcement, newest first, including inactive and expired ones.'''
    rows = ClientAnnouncement.query.order_by(ClientAnnouncement.id.desc()).all()
    return jsonify({'announcements': [a.to_admin_dict() for a in rows]}), 200
