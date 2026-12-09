"""Download a pinned revision of the private Edward-Engine repo; never run it."""
from __future__ import annotations

import getpass
import json
import os
import re
import shutil
import stat
import tempfile
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

REPO = 'WellJons/Edward-Engine'
API = 'https://api.github.com/repos/' + REPO
ROOT = Path(os.environ.get('EDWARD_ROOT', r'C:\EdwardDirector'))
LIMIT = 64 * 1024 * 1024
SHA = re.compile(r'[0-9a-f]{40}\Z')


class GitHubRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlparse(newurl)
        if url.scheme != 'https' or url.hostname not in {'api.github.com', 'codeload.github.com'} or url.username or url.password or url.port not in (None, 443):
            raise RuntimeError('Unexpected GitHub redirect; refused')
        redirect = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirect:
            redirect.remove_header('Authorization')
        return redirect


def fetch(url, token, limit):
    req = urllib.request.Request(url, headers={'User-Agent': 'Edward-Engine-Updater/0.1', 'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28'})
    req.add_unredirected_header('Authorization', 'Bearer ' + token)
    with urllib.request.build_opener(GitHubRedirect()).open(req, timeout=60) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Download exceeds size limit')
    return data


def unpack(archive, destination):
    with zipfile.ZipFile(archive) as z:
        members = z.infolist()
        if len(members) > 10000 or sum(m.file_size for m in members) > 4 * LIMIT:
            raise ValueError('Archive too large')
        roots = set()
        paths = set()
        for m in members:
            raw = m.filename
            p = PurePosixPath(raw)
            if not p.parts or p.is_absolute() or '\\' in raw or ':' in raw or '..' in p.parts or any(x.endswith((' ', '.')) for x in p.parts):
                raise ValueError('Unsafe archive path')
            if stat.S_ISLNK(m.external_attr >> 16):
                raise ValueError('Archive symlink refused')
            roots.add(p.parts[0])
            if len(p.parts) == 1:
                if not m.is_dir():
                    raise ValueError('Expected directory root')
                continue
            relative = Path(*p.parts[1:])
            key = str(relative).casefold()
            if key in paths:
                raise ValueError('Duplicate archive entry')
            paths.add(key)
            out = destination / relative
            if m.is_dir():
                out.mkdir(parents=True, exist_ok=True)
            else:
                out.parent.mkdir(parents=True, exist_ok=True)
                with z.open(m) as src, out.open('xb') as dst:
                    shutil.copyfileobj(src, dst)
        if len(roots) != 1:
            raise ValueError('Expected one archive root')
    if not (destination / 'edward_director.py').is_file():
        raise ValueError('Missing director')


def install(token):
    meta = json.loads(fetch(API + '/commits/main', token, 2 * 1024 * 1024))
    revision = meta.get('sha', '')
    if not isinstance(revision, str) or not SHA.fullmatch(revision):
        raise ValueError('Invalid revision')
    releases = ROOT / 'releases'
    releases.mkdir(parents=True, exist_ok=True)
    target = releases / revision
    if not target.exists():
        with tempfile.TemporaryDirectory(prefix='.stage-', dir=releases) as temp:
            staging = Path(temp)
            archive = staging / 'source.zip'
            archive.write_bytes(fetch(API + '/zipball/' + revision, token, LIMIT))
            extracted = staging / 'source'
            extracted.mkdir()
            unpack(archive, extracted)
            extracted.rename(target)
    if not (target / 'edward_director.py').is_file():
        raise RuntimeError('Existing release is incomplete; inspect manually')
    pointer = ROOT / 'current.json'
    # Old versions remain intact. This pointer is not executed by the updater.
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=ROOT, delete=False) as tmp:
        json.dump({'commit': revision, 'path': str(target)}, tmp, ensure_ascii=False)
        name = tmp.name
    try:
        os.replace(name, pointer)
    finally:
        Path(name).unlink(missing_ok=True)
    print('Downloaded:', revision)
    print('Source:', target)
    print('No application was started or modified. Existing plugin and data are unchanged.')


if __name__ == '__main__':
    try:
        token = getpass.getpass('GitHub fine-grained read-only token: ').strip()
        if not token:
            raise ValueError('Token required')
        install(token)
    except Exception as exc:
        # Never print a signed redirect URL, request headers, or credentials.
        print('Update failed:', type(exc).__name__)
        raise SystemExit(1)
