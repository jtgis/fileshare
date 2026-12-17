#!/usr/bin/env python3
"""
List every user's files in Google Drive and print them as JSON on stdout.

Drive layout:  <root folder>/users/<username>/...  (subfolders allowed)

Env vars:
  GOOGLE_DRIVE_CREDENTIALS  service account JSON key (contents, not a path)
  GDRIVE_ROOT_FOLDER_ID     ID of the root folder (the one containing "users")

Files that are not already link-shared are made "anyone with the link can
view" so the site can preview and download them. This needs the service
account to be an Editor on the folder.
"""
import json
import os
import sys

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

FOLDER_MIME = 'application/vnd.google-apps.folder'
PUBLIC_PERMISSION_IDS = {'anyoneWithLink', 'anyone'}
LIST_FIELDS = 'nextPageToken, files(id, name, mimeType, size, permissionIds)'

# Google Workspace files: no binary size, previewed/exported differently
GOOGLE_NATIVE_TYPES = {
    'application/vnd.google-apps.document': 'gdoc',
    'application/vnd.google-apps.spreadsheet': 'gsheet',
    'application/vnd.google-apps.presentation': 'gslides',
    'application/vnd.google-apps.form': 'gform',
    'application/vnd.google-apps.drawing': 'gdrawing',
}

EXTENSION_CATEGORIES = {
    'video': {'mp4', 'webm', 'm4v', 'avi', 'mov', 'mkv', 'wmv', '3gp'},
    'audio': {'mp3', 'wav', 'ogg', 'oga', 'flac', 'm4a', 'aac', 'wma', 'opus'},
    'image': {'jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'svg', 'heic', 'heif', 'tif', 'tiff'},
    'pdf': {'pdf'},
}


def log(msg):
    print(msg, file=sys.stderr)


def get_drive_service():
    raw = os.environ.get('GOOGLE_DRIVE_CREDENTIALS')
    if not raw:
        raise ValueError('GOOGLE_DRIVE_CREDENTIALS environment variable not set')
    creds = Credentials.from_service_account_info(
        json.loads(raw),
        # Full drive scope: needed to share files by link (read-only can't).
        scopes=['https://www.googleapis.com/auth/drive'],
    )
    return build('drive', 'v3', credentials=creds, cache_discovery=False)


def list_children(service, folder_id):
    """All non-trashed items directly inside a folder (handles paging)."""
    items, page_token = [], None
    while True:
        resp = service.files().list(
            q=f"'{folder_id}' in parents and trashed=false",
            fields=LIST_FIELDS,
            pageSize=1000,
            pageToken=page_token,
            supportsAllDrives=True,
            includeItemsFromAllDrives=True,
        ).execute()
        items.extend(resp.get('files', []))
        page_token = resp.get('nextPageToken')
        if not page_token:
            return items


def find_child_folder(service, parent_id, name):
    for item in list_children(service, parent_id):
        if item['mimeType'] == FOLDER_MIME and item['name'] == name:
            return item['id']
    return None


def get_category(name, mime_type):
    if mime_type in GOOGLE_NATIVE_TYPES:
        return GOOGLE_NATIVE_TYPES[mime_type]
    ext = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
    for category, exts in EXTENSION_CATEGORIES.items():
        if ext in exts:
            return category
    # Fall back to the MIME type for files without a useful extension
    for category in ('video', 'audio', 'image'):
        if mime_type.startswith(category + '/'):
            return category
    return 'other'


def format_bytes(size):
    size = float(size or 0)
    if not size:
        return ''
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if size < 1024:
            return f'{size:.0f} {unit}' if unit == 'B' else f'{size:.1f} {unit}'
        size /= 1024
    return f'{size:.1f} PB'


def ensure_link_shared(service, item):
    """Share by link only if not already shared (saves an API call per file)."""
    if PUBLIC_PERMISSION_IDS & set(item.get('permissionIds', [])):
        return
    try:
        service.permissions().create(
            fileId=item['id'],
            body={'role': 'reader', 'type': 'anyone'},
            fields='id',
            supportsAllDrives=True,
        ).execute()
        log(f"    shared by link: {item['name']}")
    except Exception as e:  # keep going; the file just won't preview
        log(f"    WARNING: could not share {item['name']}: {e}")


def collect_files(service, folder_id, folder_path=''):
    files = []
    for item in list_children(service, folder_id):
        mime = item.get('mimeType', '')
        if mime == FOLDER_MIME:
            sub = f"{folder_path}/{item['name']}" if folder_path else item['name']
            files.extend(collect_files(service, item['id'], sub))
            continue
        if mime.startswith('application/vnd.google-apps.') and mime not in GOOGLE_NATIVE_TYPES:
            log(f"    skipping unsupported Google type: {item['name']} ({mime})")
            continue
        ensure_link_shared(service, item)
        files.append({
            'id': item['id'],
            'name': item['name'],
            'size': format_bytes(item.get('size')),
            'bytes': int(item.get('size') or 0),
            'category': get_category(item['name'], mime),
            'folder': folder_path,
        })
    return files


def sync(root_folder_id):
    service = get_drive_service()
    users_folder_id = find_child_folder(service, root_folder_id, 'users')
    if not users_folder_id:
        raise ValueError(f"No 'users' folder inside root folder {root_folder_id}")

    data = {}
    for folder in list_children(service, users_folder_id):
        if folder['mimeType'] != FOLDER_MIME:
            continue
        username = folder['name'].strip().lower()
        files = collect_files(service, folder['id'])
        files.sort(key=lambda f: (f['folder'].lower(), f['name'].lower()))
        data[username] = files
        log(f"✓ {username}: {len(files)} files")
    log(f'✓ Sync complete: {len(data)} user folders')
    return data


if __name__ == '__main__':
    root = os.environ.get('GDRIVE_ROOT_FOLDER_ID')
    if not root:
        log('Error: GDRIVE_ROOT_FOLDER_ID environment variable not set')
        sys.exit(1)
    try:
        result = sync(root)
    except Exception as e:
        log(f'Fatal error: {e}')
        sys.exit(1)
    print(json.dumps(result, indent=2, ensure_ascii=False))
