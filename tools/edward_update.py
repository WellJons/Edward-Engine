"""Download/select a pinned public Edward release; never run its application."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

REPO = 'WellJons/Edward-Engine'
API = 'https://api.github.com/repos/' + REPO
GIT_URL = 'https://github.com/' + REPO + '.git'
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


def fetch(url, limit):
    req = urllib.request.Request(url, headers={'User-Agent': 'Edward-Engine-Updater/0.2', 'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28'})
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


def revision_id(revision):
    if not isinstance(revision,str) or not SHA.fullmatch(revision):
        raise ValueError("Invalid exact revision")
    return revision


def main_revision():
    return revision_id(json.loads(fetch(API+'/commits/main',2*1024*1024)).get("sha",""))


def point(revision,target,*,kind):
    """Atomic pointer only. No app, plugin, environment or DB is touched."""
    pointer=ROOT/"current.json"
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=ROOT,delete=False) as tmp:
        json.dump({"commit":revision,"path":str(target.resolve()),"kind":kind},tmp,ensure_ascii=False)
        tmp.flush();os.fsync(tmp.fileno());name=tmp.name
    try:os.replace(name,pointer)
    finally:Path(name).unlink(missing_ok=True)


def git(*args,cwd=None,timeout=300):
    if not shutil.which("git"):raise RuntimeError("Install Git for native releases")
    env={k:v for k,v in os.environ.items() if not k.upper().startswith("GIT_")}
    env["GIT_TERMINAL_PROMPT"]="0"
    return subprocess.run(["git",*map(str,args)],cwd=cwd,env=env,check=True,
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,text=True,encoding="utf-8").stdout.strip()


def verify_native(target,revision):
    revision_id(revision)
    target=Path(target)
    if target.is_symlink() or not (target/".git").is_dir():
        raise ValueError("Expected standalone native Git clone, not ZIP or linked worktree")
    if git("rev-parse","HEAD",cwd=target)!=revision or git("remote","get-url","origin",cwd=target)!=GIT_URL:
        raise ValueError("Native release revision/origin differs")
    if git("status","--porcelain","--untracked-files=no","--ignore-submodules=all",cwd=target):
        raise ValueError("Tracked native release files differ; leave local edits untouched")
    for path in ("local_web/launch.py","scripts/external_engines.py","external-engines.lock.json",".gitmodules"):
        if not (target/path).is_file() or (target/path).is_symlink():
            raise ValueError("Incomplete native release")
    manifest=json.loads((target/"external-engines.lock.json").read_text(encoding="utf-8"))["engines"]
    if set(manifest)!={"concordia","talemate"}:raise ValueError("Expected both original engines")
    for item in manifest.values():
        sha=revision_id(item["commit"]);path=item["path"]
        if path not in ("vendor/concordia","vendor/talemate") or git("ls-tree","HEAD","--",path,cwd=target).split()[:3]!=["160000","commit",sha]:
            raise ValueError("Pinned native submodule differs")
    return target


def native_target(revision):
    return ROOT/"releases"/(revision_id(revision)+"-native")


def install_native(revision=None):
    """Fetch exact original repository, preserving every legacy ZIP/release.

    Installation of original dependencies remains the existing explicit
    scripts.external_engines setup-local step; no generated source or app
    execution here. A pointer selection is NOT a verified runtime upgrade.
    """
    revision=revision_id(revision) if revision else main_revision()
    target=native_target(revision);target.parent.mkdir(parents=True,exist_ok=True)
    if not target.exists():
        with tempfile.TemporaryDirectory(prefix=".native-stage-",dir=target.parent) as temp:
            stage=Path(temp)/"source";hooks=Path(temp)/"empty-hooks";hooks.mkdir()
            git("clone","--no-checkout","--no-recurse-submodules","--single-branch","--branch","main",GIT_URL,stage)
            git("fetch","--no-tags","origin",revision,cwd=stage)
            git("-c","core.hooksPath="+str(hooks),"checkout","--detach",revision,cwd=stage)
            verify_native(stage,revision)
            stage.rename(target)
    return select_native(revision)


def select_native(revision):
    """Select a previously downloaded native version (also a pointer rollback).

    No checkout reset, deleting releases, or save rollback. Stop the
    application before intentionally launching another selected release.
    Verify its environment and archive compatibility first.
    """
    target=verify_native(native_target(revision),revision)
    point(revision,target,kind="native_git")
    print("Selected:",revision)
    print("Source:",target)
    print("Run explicit setup-local/preflight-local before launch. No application or data changed.")
    return target


def install():
    revision=main_revision()
    releases = ROOT / 'releases'
    releases.mkdir(parents=True, exist_ok=True)
    target = releases / revision
    if not target.exists():
        with tempfile.TemporaryDirectory(prefix='.stage-', dir=releases) as temp:
            staging = Path(temp)
            archive = staging / 'source.zip'
            archive.write_bytes(fetch(API + '/zipball/' + revision, LIMIT))
            extracted = staging / 'source'
            extracted.mkdir()
            unpack(archive, extracted)
            extracted.rename(target)
    if not (target / 'edward_director.py').is_file():
        raise RuntimeError('Existing release is incomplete; inspect manually')
    point(revision,target,kind='legacy_zip')
    print('Downloaded:', revision)
    print('Source:', target)
    print('No application was started or modified. Existing plugin and data are unchanged.')


if __name__ == '__main__':
    try:
        parser=argparse.ArgumentParser(description=__doc__)
        mode=parser.add_mutually_exclusive_group()
        mode.add_argument('--native',action='store_true',help='Download native Git release with pinned gitlinks')
        mode.add_argument('--select-native',metavar='SHA',help='Select existing exact native release; no execution')
        parser.add_argument('--revision',help='Exact native revision, default main')
        args=parser.parse_args()
        if args.revision and not args.native:parser.error('--revision requires --native')
        if args.select_native:select_native(args.select_native)
        elif args.native:install_native(args.revision)
        else:install()
    except Exception as exc:
        # Never print a signed redirect URL, request headers, or credentials.
        print('Update failed:', type(exc).__name__)
        raise SystemExit(1)
