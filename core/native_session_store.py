"""Crash-safe, single-writer storage of ORIGINAL native paired session checkpoints.

The stored payload is the exact Adventure+Talemate pair, not a second world
or a reimplementation of either engine. Immutable content-addressed blobs
are written *before* one atomic HEAD pointer. Orphan blobs after a crash
are harmless; an already accepted request is never re-executed.
"""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import tempfile

from core.turns import digest

_ID = re.compile(r"[A-Za-z0-9_-]{1,80}\Z")
_SHA = re.compile(r"[a-f0-9]{64}\Z")


def request_id(value):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError("Invalid request ID")
    return value


def _safe_root(root):
    root=Path(root).absolute()
    if root.is_symlink() or (root.exists() and not root.is_dir()):
        raise ValueError("Private session root must be a real directory")
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    for name in ("commits","pairs","pending"):
        p=root/name
        if p.is_symlink() or (p.exists() and not p.is_dir()):
            raise ValueError("Private session storage path is not a directory")
        p.mkdir(mode=0o700,exist_ok=True)
    return root


@contextmanager
def locked(root):
    """Cross-process exclusive writer; OS lock drops if the process crashes."""
    root=_safe_root(root)
    with (root/".writer.lock").open("a+b") as f:
        f.seek(0)
        if os.name=="nt":
            import msvcrt
            f.write(b"0") if f.tell()==0 and f.seek(0,2)==0 else None
            f.flush()
            f.seek(0)
            try:
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as exc:
                raise RuntimeError("Another native session writer is active") from exc
        else:
            import fcntl
            try:
                fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError as exc:
                raise RuntimeError("Another native session writer is active") from exc
        try:
            yield root
        finally:
            if os.name=="nt":
                f.seek(0)
                msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else:
                fcntl.flock(f.fileno(),fcntl.LOCK_UN)


def _read(path):
    if path.is_symlink():
        raise ValueError("Session files must not be symbolic links")
    return json.loads(path.read_text(encoding="utf-8"))


def _atomic_json(path,obj,*,immutable=False):
    """Fsync content, then rename in directory; never expose partial JSON."""
    if path.is_symlink() or immutable and path.exists():
        if immutable and path.is_file() and _read(path)==obj:
            return
        raise ValueError("Refusing to overwrite an existing immutable session record")
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".staged-",dir=path.parent)
    try:
        try:
            os.fchmod(fd,0o600)
        except (AttributeError,OSError):
            pass
        with os.fdopen(fd,"w",encoding="utf-8") as file:
            json.dump(obj,file,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(",",":"))
            file.flush()
            os.fsync(file.fileno())
        os.replace(tmp,path)
        if os.name!="nt":
            d=os.open(path.parent,os.O_RDONLY)
            try:
                os.fsync(d)
            finally:
                os.close(d)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _hash(value):
    if not isinstance(value,str) or not _SHA.fullmatch(value):
        raise ValueError("Invalid session content hash")
    return value


def _record(root,sha):
    obj=_read(root/"commits"/(_hash(sha)+".json"))
    if (not isinstance(obj,dict)
        or set(obj)!={"schema","scope","revision","request_id","action_hash",
                      "approval_sha256","previous","pair_sha256"}
        or obj["schema"]!=1 or obj["scope"]!="synthetic"
        or digest(obj)!=sha or type(obj["revision"]) is not int
        or not 1<=obj["revision"]<=256
        or not isinstance(obj["previous"],(str,type(None)))
        or not _SHA.fullmatch(obj["action_hash"])
        or not _SHA.fullmatch(obj["approval_sha256"])):
        raise ValueError("Invalid sealed native commit record")
    request_id(obj["request_id"])
    _hash(obj["pair_sha256"])
    if obj["previous"] is not None:
        _hash(obj["previous"])
    return obj


def _pair(root,sha,revision):
    from integrations.adventure_talemate_checkpoint import validate_session
    obj=_read(root/"pairs"/(_hash(sha)+".json"))
    payload=validate_session(obj)
    if obj["sha256"]!=sha or len(payload["turns"])!=revision:
        raise ValueError("Stored original session pair disagrees with commit")
    return obj


def current(root):
    """The ONLY authoritative checkpoint is reachable from validated HEAD."""
    root=_safe_root(root)
    pointer=root/"HEAD.json"
    if not pointer.exists():
        return None
    h=_read(pointer)
    if (not isinstance(h,dict) or set(h)!={"schema","commit","sha256"}
        or h["schema"]!=1
        or digest({"schema":1,"commit":h["commit"]})!=h["sha256"]):
        raise ValueError("Corrupt native session HEAD")
    record=_record(root,h["commit"])
    pair=_pair(root,record["pair_sha256"],record["revision"])
    return {"commit":h["commit"],"record":record,"pair":pair}


def lookup(root,req):
    """Reject retry with altered action; search entire bounded revision history."""
    req=request_id(req)
    head=current(root)
    if head is None:
        return None
    visited=set()
    sha=head["commit"]
    expected=head["record"]["revision"]
    while sha:
        if sha in visited:
            raise ValueError("Cyclic native save history")
        visited.add(sha)
        record=_record(_safe_root(root),sha)
        if record["revision"]!=expected:
            raise ValueError("Missing or reordered native save generation")
        if record["request_id"]==req:
            return {"commit":sha,"record":record}
        expected-=1
        sha=record["previous"]
    if expected!=0:
        raise ValueError("Truncated native save history")
    return None


def pending_path(root,req,kind="candidate"):
    if kind not in ("candidate","approval","pair"):
        raise ValueError("Invalid native pending record type")
    return _safe_root(root)/"pending"/(request_id(req)+"."+kind+".json")


def read_pending(root,req,kind="candidate"):
    p=pending_path(root,req,kind)
    return _read(p) if p.is_file() else None


def write_pending(root,req,kind,data):
    if read_pending(root,req,kind) is not None:
        raise ValueError("Pending native stage already exists")
    _atomic_json(pending_path(root,req,kind),data,immutable=True)


def commit(root,*,req,action_hash,approval,pair,base_commit):
    """One exact original pair becomes visible atomically after full validation.

    Must be called under locked(). Retries with identical request and action
    return the old commit without moving HEAD; changed requests are rejected.
    """
    from integrations.adventure_talemate_checkpoint import validate_session
    root=_safe_root(root)
    req=request_id(req)
    _hash(action_hash)
    head=current(root)
    existing=lookup(root,req)
    if existing is not None:
        if existing["record"]["action_hash"]!=action_hash:
            raise ValueError("Request ID reused with another player action")
        return existing["commit"]
    if (head["commit"] if head else None)!=base_commit:
        raise ValueError("World advanced since this native proposal")
    if (not isinstance(approval,dict) or
        set(approval)!={"packet","sha256"} or
        not isinstance(approval["sha256"],str) or
        digest(approval["packet"])!=approval["sha256"]):
        raise ValueError("Changed native director approval")
    data=validate_session(pair)
    expected=1+(head["record"]["revision"] if head else 0)
    if (len(data["turns"])!=expected or data["turns"][-1]!=approval["packet"]["turn"]
        or data["world"]["sha256"]!=approval["packet"]["world"]
        or (head is not None and
            data["turns"][:-1]!=head["pair"]["packet"]["turns"])):
        raise ValueError("Paired original world/scene does not extend approved revision")
    prev=head["pair"]["packet"]["world"] if head else None
    if approval["packet"]["base"]!=(prev["sha256"] if prev else None) and head is None:
        # First approval has null base. Later approval binds to the *paired*
        # session SHA rather than world SHA; handled just below.
        raise ValueError("Unbound first native turn approval")
    if head and approval["packet"]["base"]!=head["pair"]["sha256"]:
        raise ValueError("Approval did not bind to prior paired state")
    record={"schema":1,"scope":"synthetic","revision":expected,
            "request_id":req,"action_hash":action_hash,
            "approval_sha256":approval["sha256"],
            "previous":base_commit,"pair_sha256":pair["sha256"]}
    sha=digest(record)
    _atomic_json(root/"pairs"/(pair["sha256"]+".json"),pair,immutable=True)
    _atomic_json(root/"commits"/(sha+".json"),record,immutable=True)
    pointer={"schema":1,"commit":sha}
    pointer["sha256"]=digest(pointer)
    _atomic_json(root/"HEAD.json",pointer)
    return sha
