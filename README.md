# file share

A file-sharing site hosted free on **GitHub Pages**, with the files stored in **Google Drive**. A GitHub Action reads each user's Drive folder, builds one static page with a login, and publishes it on GitHub Pages.

> **How private is it?**
> - Each user's file list is encrypted so that only their password opens it. The page source doesn't show usernames or file names.
> - The files themselves are shared in Drive as "anyone with the link". Someone who gets a file's link (for example, because a user forwards it) can open that file without signing in.
> - Accounts that existed before encryption was added still have their old password hashes in the git history, so a determined person could recover those passwords. Accounts created since then don't have this problem.

---

## Quick reference

### Share files with an existing user

1. In Google Drive, open **`fileShareSite/users/<username>/`**.
2. Drop files in. You can make subfolders and they show up as folders on the site.
3. Wait for the nightly sync (1 AM UTC), or publish right away: GitHub → **Actions** → **Generate Static Site from Google Drive** → **Run workflow**.

### Add a new user

1. In Google Drive, create the folder **`fileShareSite/users/<username>/`** (lowercase works best) and put their files in it.
2. On your computer, in this repo, run the command below. The first time, install the requirements with `pip install -r requirements.txt`. The script asks you to type the password twice, or adds `--generate` to create a strong one and print it.
   ```bash
   python3 scripts/add_user.py <username>
   # random password:        python3 scripts/add_user.py alice --generate
   # optional display name:  python3 scripts/add_user.py alice --name "Alice Smith"
   ```
3. Commit and push. The site rebuilds automatically within a minute or two.
   ```bash
   git add data/users.json && git commit -m "Add <username>" && git push
   ```
4. Send them the link, their username and their password.

The username must match the Drive folder name (case doesn't matter). If they don't match, the Actions log prints a warning that names the mismatch.

### Other user tasks

```bash
python3 scripts/add_user.py alice               # change a password (same command as adding)
python3 scripts/add_user.py --remove alice      # remove a user (then delete their Drive folder if you like)
python3 scripts/add_user.py --list              # see who exists
```

Always commit and push `data/users.json` afterwards.

---

## How it works

```
Google Drive                         GitHub Actions (nightly / on push / manual)         GitHub Pages
fileShareSite/users/alice/...   ──►  gdrive_sync.py   → data/gdrive_files.json    ──►   docs/index.html
fileShareSite/users/bob/...          generate_site.py → docs/index.html                  (your domain)
                                     (+ data/users.json, scripts/template.html)
```

- **`scripts/gdrive_sync.py`** lists every file under `users/<name>/`, including subfolders. Any file that isn't already link-shared gets shared as "anyone with the link can view", so it can be previewed and downloaded.
- **`scripts/generate_site.py`** combines that listing with `data/users.json` and writes `docs/index.html`, using `scripts/template.html` as the page.
- **`scripts/vault.py`** encrypts each user's file list, so the page only opens it for the right password. Each user has a key pair, with the private key locked by their password and stored in `users.json`. The build encrypts each list with the matching public key, so it needs no passwords or secrets.
- **`scripts/template.html`** is the whole front end: the login, grid and list views, search, folders and the viewer. **Edit this file to change how the site looks.** Edits made directly to `docs/index.html` are overwritten on the next sync.

### Site features

- Grid or list view (your choice is remembered), breadcrumbs, and search across all your files (press `/` to jump to the search box).
- A full-screen viewer for images, video, audio, PDFs and Google Docs, Sheets and Slides. It has previous/next buttons, arrow keys and swipe; Esc closes it.
- Downloads:
  - Every file card or row has a download button.
  - A folder's download button gets everything inside it, subfolders included.
  - **Download all** in the toolbar gets everything in the current folder and its subfolders. While you're searching, it gets the search results instead.
  - Several files at once come as one **ZIP that keeps the folder structure**, once the optional API key below is set up. Without it, the files download one after another, and the browser may ask you to allow multiple downloads.
  - Google Docs, Sheets, Slides and Drawings download as PDFs.
- Every folder and file has its own link (for example `…/#/Photos/Summer?file=…`), and the browser's Back button works.
- The layout works on phones.

---

## One-time setup (already done, here for reference)

1. **Drive folder:** `My Drive/fileShareSite/users/`.
2. **Google Cloud:** create a project, enable the **Google Drive API**, create a **Service Account**, and download a **JSON key**.
3. **Share** the `fileShareSite` folder with the service account's `client_email` as **Editor**. Editor access is needed so the sync can share files by link.
4. **GitHub secrets** (Settings → Secrets and variables → Actions):

   | Secret | Value |
   |--------|-------|
   | `GOOGLE_DRIVE_CREDENTIALS` | The full contents of the service account JSON key |
   | `GDRIVE_ROOT_FOLDER_ID` | The ID from the `fileShareSite` folder URL |

5. **GitHub Pages** (Settings → Pages): Deploy from a branch → `main` / `/docs`. The custom domain is in `docs/CNAME`.

### Optional: ZIP downloads

Multi-file downloads come as one ZIP when the site has a Google API key. Without the key they still work, but one file at a time. To set it up:

1. Open the [Google Cloud Console](https://console.cloud.google.com/), in the same project as the service account. Go to **APIs & Services → Credentials → Create credentials → API key**.
2. Edit the key so it can't be used anywhere else:
   - **Application restrictions:** choose Websites, then add `your-domain/*` (the address your site is served at).
   - **API restrictions:** choose Restrict key, then select **Google Drive API**.
3. In GitHub, go to **Settings → Secrets and variables → Actions → Variables** and add a **variable** (not a secret) named `DRIVE_API_KEY` with the key as its value.
4. Run the workflow (Actions → Run workflow).

The key ends up in the page source, which is normal for browser keys. The restrictions above mean it only works from your site, and only for reading files that are already shared.

---

## Running locally

```bash
pip install -r requirements.txt
export GDRIVE_ROOT_FOLDER_ID='your_folder_id'
export GOOGLE_DRIVE_CREDENTIALS="$(cat credentials.json)"   # never commit this file

python3 scripts/gdrive_sync.py > data/gdrive_files.json
python3 scripts/generate_site.py data/gdrive_files.json data/users.json docs/
python3 -m http.server -d docs 8000                         # open http://localhost:8000
```

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| A user logs in but sees no files | Their Drive folder name must match their username. Check the Actions log for a `Warning:` line. |
| New files aren't showing | Run the workflow manually (Actions → Run workflow), or wait for 1 AM UTC. |
| "No 'users' folder inside root folder" | `GDRIVE_ROOT_FOLDER_ID` must be the ID of `fileShareSite`, not of `users`. |
| `WARNING: could not share …` in the log | The service account needs **Editor** access on `fileShareSite`. |
| Previews or thumbnails are blank | The file isn't link-shared yet (see the line above). Very new uploads can take a few minutes for Drive to make thumbnails. |
| Only some files downloaded with "Download all" | Without the API key, files download one at a time. Allow multiple downloads when the browser asks. |
| ZIP fails, or falls back to one-by-one | Check that the API key allows your site's domain and the Google Drive API, then re-run the workflow. |
| A ZIP over 3.5 GB | That's too big for the ZIP format the site uses, so those downloads go one file at a time instead. |

---

## Project structure

```
├── .github/workflows/generate-site.yml   # nightly / on-push / manual build
├── scripts/
│   ├── add_user.py        # add / update / remove / list users
│   ├── vault.py           # encryption of each user's file list
│   ├── gdrive_sync.py     # Drive → JSON listing
│   ├── generate_site.py   # JSON + users → docs/index.html
│   └── template.html      # the site's HTML/CSS/JS
├── data/users.json        # usernames, display names, encrypted keys (no passwords)
├── docs/                  # published site (index.html is generated)
└── requirements.txt
```

## License

MIT
