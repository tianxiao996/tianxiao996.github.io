"""Merge upstream web program changes into the mirror source branch, preserving its local edits."""
import argparse
import base64
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tempfile

MARKER = ".mirror-sync/upstream"
VERSION = re.compile(rb"(?<![\w/:.-])([\w./-]+\.(?:js|mjs|css|webmanifest|html|svg|png|webp|woff2?))\?v=([a-f0-9]{8,64})(?![a-z0-9])")
POLL = re.compile(rb"(new URL\('polls\.html',location\.href\);\s*url\.searchParams\.set\('panel','1'\);\s*url\.searchParams\.set\('v',')([a-f0-9]{8,64})(')")
SHA = re.compile(r"[0-9a-f]{40}")
TEXT = {".html",".js",".mjs",".css",".webmanifest",".svg",".txt"}

def git(root, *args):
    return subprocess.check_output(["git","-c","core.autocrlf=false",*args],cwd=root)

def eligible(name):
    p=PurePosixPath(name)
    if any(s.startswith(".") for s in p.parts) or name in ("worker.js","mirror-previews.js"): return False
    if p.suffix.lower() in (".html",".css",".js",".mjs") and p.parts[0] not in ("tools","catalog-fallback"): return True
    return (name in ("site.webmanifest","favicon.ico","third-party-notices.txt")
            or p.parts[:2]==("assets","site-icons") and p.suffix.lower() in (".png",".svg",".ico")
            or p.parts[0] in ("fonts","vendor") and p.suffix.lower() in (".woff",".woff2",".ttf",".txt"))

def tree(root, ref):
    values={}
    for record in git(root,"ls-tree","-rz",ref).split(b"\0"):
        if not record: continue
        meta, path=record.split(b"\t",1)
        name=path.decode()
        if not eligible(name): continue
        if meta.split()[:2] != [b"100644",b"blob"]: raise ValueError("Unsupported file type: "+name)
        values[name]=meta.split()[2].decode()
    return values

def zero_versions(s):
    s=VERSION.sub(lambda m:m[1]+b"?v="+b"0"*len(m[2]),s)
    return POLL.sub(lambda m:m[1]+b"0"*len(m[2])+m[3],s)

def merge(name, base, ours, theirs):
    if ours==base or ours==theirs: return theirs
    if base==theirs: return ours
    if None in (base,ours,theirs) or PurePosixPath(name).suffix not in TEXT: raise ValueError("Conflicting edit: "+name)
    # Generated cache keys are regenerated from the final content after merging.
    with tempfile.TemporaryDirectory() as tmp:
        parts=[Path(tmp)/s for s in ("mirror","base","main")]
        inputs=[zero_versions(b.replace(b"\r\n",b"\n")) for b in (ours,base,theirs)]
        def run(values):
            for path,content in zip(parts,values):path.write_bytes(content)
            return subprocess.run(["git","merge-file","-p",*map(str,parts)],capture_output=True)
        r=run(inputs)
        if r.returncode and name.endswith(".html"):
            # Several real pages put their entire <head> on one line. Tokenize
            # losslessly at markup boundaries, so a title edit and a mirror-only
            # script tag can merge independently without reserializing the DOM.
            def segments(data):
                tokens=re.findall(rb"<[^<>\n]*>|[^<>\n]+|[<>\n]",data)
                assert b"".join(tokens)==data
                return b"".join(base64.b64encode(t)+b"\n" for t in tokens)
            r=run([segments(v) for v in inputs])
            if not r.returncode:
                r.stdout=b"".join(base64.b64decode(line,validate=True) for line in r.stdout.splitlines())
        if r.returncode: raise ValueError("Main and mirror edited the same content: "+name)
        return r.stdout.replace(b"\n",b"\r\n") if b"\r\n" in ours else r.stdout

def safe(root,name):
    p=(root/name).resolve()
    if not p.is_relative_to(root) or p==root:raise ValueError("Unexpected path "+name)
    return p

def refresh_refs(root, names):
    def key(file, tag):
        if not file.is_file():raise ValueError("Missing versioned dependency: "+str(file))
        b=file.read_bytes()
        for source in (b,b.replace(b"\r\n",b"\n")):
            if hashlib.sha256(source).hexdigest().encode().startswith(tag):return tag
        return hashlib.sha256(b).hexdigest().encode()[:len(tag)]
    for _ in range(6):
        changed=False
        for name in names:
            p=safe(root,name)
            if not p.is_file() or p.suffix not in (".html",".js",".mjs",".css"):continue
            data=p.read_bytes()
            def sub(m):
                path=(root if m[1].startswith(b"/") else p.parent)/m[1].decode().lstrip("/")
                if not path.resolve().is_relative_to(root):raise ValueError("Outside source tree")
                return m[1]+b"?v="+key(path,m[2])
            updated=VERSION.sub(sub,data)
            updated=POLL.sub(lambda m:m[1]+key(root/"polls.html",m[2])+m[3],updated)
            if updated!=data:
                p.write_bytes(updated);changed=True
        if not changed:return
    raise ValueError("Cyclic versioned source references")

def sync(upstream,root,latest):
    root=root.resolve()
    if not SHA.fullmatch(latest):raise ValueError("Expected an exact upstream SHA")
    marker=root/MARKER
    previous=marker.read_text().strip()
    if not SHA.fullmatch(previous):raise ValueError("Invalid recorded upstream revision")
    if previous==latest:return []
    old,new=tree(upstream,previous),tree(upstream,latest)
    changes={}
    for name in sorted(old.keys()|new.keys()):
        if old.get(name)==new.get(name):continue
        p=safe(root,name)
        base=git(upstream,"cat-file","blob",old[name]) if name in old else None
        theirs=git(upstream,"cat-file","blob",new[name]) if name in new else None
        ours=p.read_bytes() if p.is_file() else None
        changes[name]=merge(name,base,ours,theirs)
    for name,content in changes.items():
        p=safe(root,name)
        if content is None:
            if p.exists():p.unlink()
        else:
            p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(content)
    if changes:
        refresh_refs(root, sorted(new.keys()|tree(root,"HEAD").keys()))
        marker.write_text(latest+"\n",encoding="ascii",newline="\n")
    # Changes exclusively to live data or its offline snapshot do not warrant a source commit.
    return sorted(changes)

if __name__=="__main__":
    args=argparse.ArgumentParser()
    args.add_argument("upstream",type=Path);args.add_argument("mirror",type=Path);args.add_argument("revision")
    a=args.parse_args()
    print("Upstream source changes:",sync(a.upstream,a.mirror,a.revision),flush=True)
