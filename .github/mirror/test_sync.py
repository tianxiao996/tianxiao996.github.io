"""Exercise simulated upstream commits in isolated local Git repositories."""
from pathlib import Path
import hashlib, subprocess, tempfile
from sync_client import sync

def git(root,*args):
    return subprocess.check_output(['git','-c','core.autocrlf=false','-c','user.name=Mirror test','-c','user.email=mirror@example.invalid',*args],cwd=root).decode().strip()
def commit(root,label):
    git(root,'add','-A');git(root,'commit','--quiet','-m',label);return git(root,'rev-parse','HEAD')
def digest(s):return hashlib.sha256(s.encode()).hexdigest()[:16]
def write(p,s):
    p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(s.encode())

with tempfile.TemporaryDirectory() as tmp:
    live=Path(tmp)/'live';mirror=Path(tmp)/'mirror'
    live.mkdir();mirror.mkdir()
    for p in [live,mirror]:git(p,'init','-q')
    a='// shared\n'+('const preserved = 1;\n'*9)+'// last\n'
    for p in [live,mirror]:
        write(p/'app.js',a);write(p/'index.html','<script src="app.js?v='+digest(a)+'"></script>\n')
        write(p/'polls.html','<head><title>Old poll page</title><script src="poll.js"></script></head>\n');write(p/'removed.css','.old{}\n')
    base=commit(live,'upstream base')
    gated=a.replace('// last','// require mirror login')
    f=mirror/'polls.html';write(f,f.read_text().replace('<script', '<script src="mirror-previews.js"></script><script',1))
    write(mirror/'app.js',gated)
    write(mirror/'index.html','<script src="app.js?v='+digest(gated)+'"></script>\n')
    write(mirror/'.mirror-sync/upstream',base+'\n')
    write(mirror/'mirror-previews.js','mirror login only\n')
    commit(mirror,'initial mirror')
    changed=a.replace('// shared','// upstream fix')
    write(live/'app.js',changed)
    write(live/'index.html','<main>New title</main>\n<script src="app.js?v='+digest(changed)+'"></script>\n')
    write(live/'polls.html',(live/'polls.html').read_text().replace('Old poll page','New poll page'))
    write(live/'info/guide.html','New guide\n')
    (live/'removed.css').unlink()
    write(live/'catalog-fallback/fixture.json','{"sample":true}')
    write(live/'worker.js','// backend')
    newer=commit(live,'site update')
    files=sync(live,mirror,newer)
    assert len(files)==5 and not (mirror/'worker.js').exists() and not (mirror/'catalog-fallback').exists()
    expected=gated.replace('// shared','// upstream fix')
    assert (mirror/'app.js').read_text()==expected and digest(expected) in (mirror/'index.html').read_text()
    assert 'New poll page' in (mirror/'polls.html').read_text() and 'mirror-previews.js' in (mirror/'polls.html').read_text() and (mirror/'info/guide.html').is_file()
    assert not (mirror/'removed.css').exists() and (mirror/'mirror-previews.js').read_text()=='mirror login only\n'
    commit(mirror,'accepted update')
    assert not sync(live,mirror,newer)
    write(live/'catalog-fallback/fixture.json','{"sample":false}')
    snapshot=commit(live,'snapshot only')
    assert not sync(live,mirror,snapshot) and not git(mirror,'status','--porcelain')
    write(live/'app.js',changed.replace('// last','// conflicting upstream change'))
    conflict=commit(live,'conflict')
    try:sync(live,mirror,conflict)
    except ValueError as e:assert 'same content' in str(e)
    else:raise AssertionError('Conflict overwrote mirror-specific code')
    assert not git(mirror,'status','--porcelain')
    print('PASS: two HTML pages, JS three-way merge, added page, deletion, cache URL, data isolation, repeat and conflict.')
