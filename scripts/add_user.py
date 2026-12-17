#!/usr/bin/env python3
"""
Manage site users in data/users.json (standard library only, no installs needed).

  python scripts/add_user.py alice                    # add/update; asks for password
  python scripts/add_user.py alice s3cret             # add/update with password
  python scripts/add_user.py alice s3cret --name "Alice Smith"
  python scripts/add_user.py --remove alice
  python scripts/add_user.py --list

The username must match the user's folder name in Drive: fileShareSite/users/<username>
(case doesn't matter). Commit and push data/users.json afterwards.
"""
import argparse
import getpass
import hashlib
import json
import sys
from pathlib import Path

USERS_FILE = Path(__file__).resolve().parent.parent / 'data' / 'users.json'


def load():
    if USERS_FILE.exists():
        return json.loads(USERS_FILE.read_text(encoding='utf-8'))
    return {}


def save(users):
    USERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    USERS_FILE.write_text(json.dumps(users, indent=2) + '\n', encoding='utf-8')


def main():
    p = argparse.ArgumentParser(description='Add, update, remove or list file share users.')
    p.add_argument('username', nargs='?')
    p.add_argument('password', nargs='?', help='omit to be prompted (keeps it out of shell history)')
    p.add_argument('--name', help='display name shown on the site (default: Username)')
    p.add_argument('--remove', metavar='USERNAME', help='remove a user')
    p.add_argument('--list', action='store_true', help='list users')
    args = p.parse_args()

    users = load()

    if args.list:
        for name, cfg in sorted(users.items()):
            print(f"{name:20} {cfg.get('display_name', '')}")
        return

    if args.remove:
        name = args.remove.strip().lower()
        if users.pop(name, None) is None:
            sys.exit(f"No user '{name}'")
        save(users)
        print(f"✓ Removed '{name}'. Also delete users/{name} in Drive if you no longer need it.")
        return

    if not args.username:
        p.print_help()
        sys.exit(1)

    name = args.username.strip().lower()
    password = args.password
    if password is None:
        password = getpass.getpass(f'Password for {name}: ')
        if password != getpass.getpass('Repeat password: '):
            sys.exit('Passwords do not match')
    if not password:
        sys.exit('Password cannot be empty')

    existed = name in users
    users[name] = {
        'password_hash': hashlib.sha256(password.encode()).hexdigest(),
        'display_name': args.name or users.get(name, {}).get('display_name') or name.capitalize(),
    }
    save(users)
    print(f"✓ {'Updated' if existed else 'Added'} '{name}'")
    print('  Next: git add data/users.json && git commit -m "Update users" && git push')


if __name__ == '__main__':
    main()
