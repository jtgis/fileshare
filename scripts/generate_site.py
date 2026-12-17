#!/usr/bin/env python3
"""
Build docs/index.html from the Drive file listing and data/users.json.

Usage: python generate_site.py <gdrive_files.json> <users.json> <output_dir>

The page markup, styles and scripts live in scripts/template.html; this script
only fills in the user data.
"""
import base64
import json
import os
import sys
from pathlib import Path

TEMPLATE = Path(__file__).with_name('template.html')
FILE_FIELDS = {'id': '', 'name': '', 'size': '', 'bytes': 0, 'category': 'other', 'folder': ''}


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


def encode_files(files, key):
    """XOR the file list with the user's password hash (obfuscation only)."""
    plain = json.dumps(files, separators=(',', ':')).encode('ascii')  # ascii-safe
    key_bytes = key.encode('ascii')
    n = len(key_bytes)
    return base64.b64encode(bytes(b ^ key_bytes[i % n] for i, b in enumerate(plain))).decode('ascii')


def build(users_data, users_config):
    users = {name.strip().lower(): cfg for name, cfg in users_config.items()}
    drive = {name.strip().lower(): files for name, files in users_data.items()}

    hashes, names, encoded = {}, {}, {}
    for user, cfg in sorted(users.items()):
        pw_hash = cfg.get('password_hash', '')
        if not pw_hash:
            print(f"Warning: user '{user}' has no password_hash; skipped", file=sys.stderr)
            continue
        files = [{k: f.get(k) or d for k, d in FILE_FIELDS.items()} for f in drive.get(user) or []]
        files.sort(key=lambda f: (f['folder'].lower(), f['name'].lower()))
        hashes[user] = pw_hash
        names[user] = cfg.get('display_name') or user.capitalize()
        encoded[user] = encode_files(files, pw_hash) if files else ''
        if user not in drive:
            print(f"Warning: user '{user}' has no Drive folder (users/{user})", file=sys.stderr)
        print(f'  {user}: {len(files)} files', file=sys.stderr)

    for user in sorted(set(drive) - set(users)):
        print(f"Warning: Drive folder 'users/{user}' has no matching user in users.json "
              f"(run: python scripts/add_user.py {user} <password>)", file=sys.stderr)

    # Optional Google API key (browser key, restricted to the site's domain).
    # When set, multi-file downloads are bundled into a ZIP.
    api_key = os.environ.get('DRIVE_API_KEY', '').strip()

    html = TEMPLATE.read_text(encoding='utf-8')
    for placeholder, value in (('__USER_HASHES__', hashes),
                               ('__USER_NAMES__', names),
                               ('__USER_FILES__', encoded),
                               ('__DRIVE_API_KEY__', api_key)):
        html = html.replace(placeholder, to_js(value), 1)
    return html


def generate_site(users_data_file, users_config_file, output_dir):
    users_data = load_json(users_data_file, 'Drive listing')
    users_config = load_json(users_config_file, 'users')
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'index.html').write_text(build(users_data, users_config), encoding='utf-8')
    print(f"✓ Generated {out / 'index.html'}", file=sys.stderr)


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit('Usage: python generate_site.py <gdrive_files.json> <users.json> <output_dir>')
    generate_site(*sys.argv[1:])
