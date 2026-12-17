#!/usr/bin/env python3
"""
Manage site users in data/users.json.

  python3 scripts/add_user.py alice                  # add/update; asks for password
  python3 scripts/add_user.py alice --generate       # add/update with a random password (printed once)
  python3 scripts/add_user.py alice --name "Alice Smith"
  python3 scripts/add_user.py --remove alice
  python3 scripts/add_user.py --list

The username must match the user's folder name in Drive: fileShareSite/users/<username>
(case doesn't matter). Commit and push data/users.json afterwards.

Needs: pip install -r requirements.txt   (for the "cryptography" package)
"""
import argparse
import getpass
import json
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import vault
except ImportError:
    sys.exit('Missing package. Run: pip install -r requirements.txt')

USERS_FILE = Path(__file__).resolve().parent.parent / 'data' / 'users.json'
MIN_LENGTH = 8
WORDS = ('amber birch cedar delta ember fjord glade harbor indigo juniper kestrel lumen maple '
         'nectar orbit pebble quartz raven sierra tundra umber velvet willow yonder zephyr '
         'canyon meadow lantern compass summit').split()


def load():
    if USERS_FILE.exists():
        return json.loads(USERS_FILE.read_text(encoding='utf-8'))
    return {}


def save(users):
    USERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    USERS_FILE.write_text(json.dumps(users, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def random_password():
    """Easy to type, hard to guess: four words plus a number (~60 bits)."""
    return '-'.join(secrets.choice(WORDS) for _ in range(4)) + '-' + str(secrets.randbelow(900) + 100)


def main():
    p = argparse.ArgumentParser(description='Add, update, remove or list file share users.')
    p.add_argument('username', nargs='?')
    p.add_argument('--generate', action='store_true', help='create a strong random password and print it')
    p.add_argument('--name', help='display name shown on the site (default: Username)')
    p.add_argument('--remove', metavar='USERNAME', help='remove a user')
    p.add_argument('--list', action='store_true', help='list users')
    args = p.parse_args()

    users = load()

    if args.list:
        for name, cfg in sorted(users.items()):
            status = '' if vault.has_credentials(cfg) else '  (needs a password: can’t sign in)'
            print(f"{name:20} {cfg.get('display_name', '')}{status}")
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
    if args.generate:
        password = random_password()
    else:
        password = getpass.getpass(f'New password for {name}: ')
        if password != getpass.getpass('Repeat password: '):
            sys.exit('Passwords do not match')
        if len(password) < MIN_LENGTH:
            sys.exit(f'Use at least {MIN_LENGTH} characters (or --generate for a random one)')

    print('Securing (takes a second)…')
    existed = name in users
    users[name] = {
        'display_name': args.name or users.get(name, {}).get('display_name') or name.capitalize(),
        **vault.new_credentials(password),
    }
    save(users)
    print(f"✓ {'Updated' if existed else 'Added'} '{name}'")
    if args.generate:
        print(f'  Password: {password}   (shown once: send it to them now)')
    print('  Next: git add data/users.json && git commit -m "Update users" && git push')


if __name__ == '__main__':
    main()
