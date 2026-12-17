#!/usr/bin/env python3
"""
Build docs/index.html from the Drive file listing and data/users.json.

Usage: python generate_site.py <gdrive_files.json> <users.json> <output_dir>

The page markup, styles and scripts live in scripts/template.html; this script
fills in each user's file list, encrypted so only their password opens it
(see scripts/vault.py).
"""
import json
import os
import re
import sys
from pathlib import Path

import vault

TEMPLATE = Path(__file__).with_name('template.html')
FILE_FIELDS = {'id': '', 'name': '', 'size': '', 'bytes': 0, 'category': 'other', 'folder': ''}
USERS_RE = re.compile(r'var USERS = (\{.*?\});\n')


def load_json(path, label):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        sys.exit(f'Error: {label} file not found: {path}')
    except json.JSONDecodeError as e:
        sys.exit(f'Error: invalid JSON in {path}: {e}')


def to_js(value):
    """JSON that is safe to embed inside a <script> tag."""
    return (json.dumps(value, sort_keys=True, separators=(',', ':'))
            .replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026'))


def previous_entries(index_path):
    """Sealed entries from the last build, reused when nothing changed so the
    page (and the repo) only changes when someone's files or password do."""
    try:
        m = USERS_RE.search(index_path.read_text(encoding='utf-8'))
        return json.loads(m.group(1)) if m else {}
    except (OSError, ValueError):
        return {}


def build(users_data, users_config, previous=None):
    previous = previous or {}
    users = {name.strip().lower(): cfg for name, cfg in users_config.items()}
    drive = {name.strip().lower(): files for name, files in users_data.items()}

    sealed = {}
    for user, cfg in sorted(users.items()):
        if not vault.has_credentials(cfg):
            print(f"Warning: '{user}' can't sign in until a password is set: "
                  f"python3 scripts/add_user.py {user}", file=sys.stderr)
            continue
        files = [{k: f.get(k) or d for k, d in FILE_FIELDS.items()} for f in drive.get(user) or []]
        files.sort(key=lambda f: (f['folder'].lower(), f['name'].lower()))
        payload = {'name': cfg.get('display_name') or user.capitalize(), 'files': files}
        uid = vault.user_id(user)
        old = previous.get(uid)
        sealed[uid] = old if old and old.get('h') == vault.fingerprint(cfg, payload) else vault.seal(cfg, payload)
        if user not in drive:
            print(f"Warning: user '{user}' has no Drive folder (users/{user})", file=sys.stderr)
        print(f'  {user}: {len(files)} files', file=sys.stderr)

    for user in sorted(set(drive) - set(users)):
        print(f"Warning: Drive folder 'users/{user}' has no matching user in users.json "
              f"(run: python3 scripts/add_user.py {user})", file=sys.stderr)

    # Optional Google API key (browser key, restricted to the site's domain).
    # When set, multi-file downloads are bundled into a ZIP.
    api_key = os.environ.get('DRIVE_API_KEY', '').strip()

    html = TEMPLATE.read_text(encoding='utf-8')
    for placeholder, value in (('__USERS__', sealed), ('__DRIVE_API_KEY__', api_key)):
        html = html.replace(placeholder, to_js(value), 1)
    return html


def generate_site(users_data_file, users_config_file, output_dir):
    users_data = load_json(users_data_file, 'Drive listing')
    users_config = load_json(users_config_file, 'users')
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    index = out / 'index.html'
    index.write_text(build(users_data, users_config, previous_entries(index)), encoding='utf-8')
    print(f'✓ Generated {index}', file=sys.stderr)


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit('Usage: python generate_site.py <gdrive_files.json> <users.json> <output_dir>')
    generate_site(*sys.argv[1:])
