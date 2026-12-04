#!/usr/bin/python3
"""Secretless, offline, pinned linux/amd64 source build. Never runs on gateway.
Inputs are previously verified public archives and Go's checksum-bearing cache.
This command does not download, install, publish, or modify the stock tofu.
"""
import argparse, gzip, hashlib, io, json, os, pathlib, shutil, struct, subprocess, sys, tarfile, zipfile
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.dont_write_bytecode=True
from verify_modules import verify

def digest(b): return hashlib.sha256(b).hexdigest()
def require(ok, message):
    if not ok: raise SystemExit(message)
def canonical(v): return (json.dumps(v, sort_keys=True, indent=2)+'\n').encode()
def verified_archive(path, expected, message):
    # Retain the SAME immutable bytes we hash, never reopen a mutable pathname.
    data=path.read_bytes()
    require(digest(data)==expected,message)
    return data

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('core-archive','go-archive','module-cache','build-cache','work'):
        p.add_argument('--'+name, required=True, type=pathlib.Path)
    p.add_argument('--test', action='store_true')
    p.add_argument('--verified-go-root',type=pathlib.Path,help='reuse public toolchain only after every pinned archive entry is byte-verified')
    a=p.parse_args(); require(os.getuid()!=0,'refuse privileged build')
    lock=json.loads((HERE/'source-lock.json').read_bytes())
    versions=(HERE/'customers-versions.tf').read_bytes()
    require(digest(versions)==lock['customers_versions_sha256'],'customers source mismatch')
    v=versions.decode();start=v.index('  encryption {')+len('  encryption {');end=v.index('\n  }\n}',start)
    require((v[start:end]+'\n').encode()==(HERE/'internal/c0testnative/encryption.hcl').read_bytes(),'encryption source mismatch')
    require(digest((HERE/'internal/c0testnative/customers-lock.hcl').read_bytes())==lock['customers_lock_sha256'],'reviewed dependency lock mismatch')
    closure=(HERE/'source-files.sha256').read_bytes()
    listed={}
    for line in closure.decode().splitlines():
        h,name=line.split('  ',1)
        require(name not in listed and not name.startswith('/') and '..' not in pathlib.PurePosixPath(name).parts,'invalid closure')
        listed[name]=h
        f=HERE/name
        require(f.is_file() and not f.is_symlink() and digest(f.read_bytes())==h,'source closure mismatch: '+name)
    actual={f.relative_to(HERE).as_posix() for f in HERE.rglob('*') if f.is_file() and f.name!='source-files.sha256' and '__pycache__' not in f.parts}
    require(actual==set(listed),'source closure inventory mismatch')
    core_bytes=verified_archive(a.core_archive,lock['core_archive_sha256'],'Core archive mismatch')
    go_bytes=verified_archive(a.go_archive,lock['go_archive_sha256'],'Go archive mismatch')
    require(not a.work.exists(),'work directory must not exist')
    a.work.mkdir(mode=0o700); work=a.work.resolve(); source=work/'opentofu-1.13.1'
    # Exact pinned archive; data filter also forbids extraction outside scratch.
    with tarfile.open(fileobj=io.BytesIO(core_bytes),mode='r:gz') as t: t.extractall(work,filter='data')
    for name,key in (('go.mod','go_mod_sha256'),('go.sum','go_sum_sha256')):
        require(digest((source/name).read_bytes())==lock[key],name+' mismatch')
    with zipfile.ZipFile(io.BytesIO(go_bytes)) as z:
        for f in z.infolist():
            name=pathlib.PurePosixPath(f.filename)
            require(not name.is_absolute() and '..' not in name.parts,'invalid Go archive path')
        if a.verified_go_root:
            go_root=a.verified_go_root.resolve()
            prefix=lock['go_archive_prefix']+'/'
            expected={f.filename[len(prefix):] for f in z.infolist() if not f.is_dir()}
            entries=list(go_root.rglob('*'))
            require(all(not f.is_symlink() for f in entries),'prepared toolchain symlink refused')
            actual={f.relative_to(go_root).as_posix() for f in entries if not f.is_dir()}
            require(actual==expected,'prepared toolchain inventory mismatch')
            for f in z.infolist():
                require(f.filename.startswith(prefix),'unexpected toolchain prefix')
                if f.is_dir():continue
                path=go_root/f.filename[len(prefix):]
                require(path.is_file() and not path.is_symlink() and path.read_bytes()==z.read(f),'prepared toolchain content mismatch')
                require(path.stat().st_mode&0o777==(f.external_attr>>16)&0o777,'prepared toolchain mode mismatch')
        else:
            z.extractall(work/'go')
            for f in z.infolist():
                if not f.is_dir():(work/'go'/f.filename).chmod((f.external_attr>>16)&0o777)
            go_root=work/'go'/lock['go_archive_prefix']
    go=go_root/'bin/go'
    require(digest(go.read_bytes())==lock['go_binary_sha256'],'Go binary mismatch')
    for part in ('internal/c0testnative','internal/c0testjson','cmd/platform-c0test-inspect'):
        require(not (source/part).exists(),'upstream path collision')
        shutil.copytree(HERE/part,source/part)
    for relative in ('internal/plans/planfile/c0test_wire.go','internal/states/statefile/c0test_bounds.go','internal/states/statefile/c0test_checks.go','internal/states/statefile/c0test_checks_test.go'):
        wire=pathlib.Path(relative)
        require(not (source/wire).exists(),'upstream added path collision')
        shutil.copyfile(HERE/wire,source/wire)
    env={'PATH':'/usr/bin:/bin','HOME':str(work/'home'),'TMPDIR':str(work/'tmp'),'GOTMPDIR':str(work/'tmp'),'GOTOOLCHAIN':'local','GOENV':'off','GOFLAGS':'','GOPATH':str(work/'gopath'),'GOMODCACHE':str(a.module_cache.resolve()),'GOCACHE':str(a.build_cache.resolve()),'GOPROXY':'off','GOSUMDB':'off','GOWORK':'off','CGO_ENABLED':'0','GOOS':'linux','GOARCH':'amd64','GOAMD64':'v1','GOMAXPROCS':'1','GOGC':'15','GOMEMLIMIT':'350MiB','TZ':'UTC','LC_ALL':'C'}
    for d in ('home','tmp','artifact'): (work/d).mkdir(mode=0o700)
    def run(args, **kw):
        return subprocess.run([str(go),*args],cwd=source,env=env,check=True,**kw)
    require(run(['version'],capture_output=True).stdout==b'go version go1.27.4 linux/amd64\n','Go version mismatch')
    dependencies=verify(run(['list','-mod=readonly','-deps','-test','-json','./cmd/platform-c0test-inspect','./internal/c0testnative'],capture_output=True).stdout,(source/'go.sum').read_text(),a.module_cache)
    flags=['-mod=readonly','-trimpath','-buildvcs=false','-p=1']
    ld='-buildid= -X=github.com/opentofu/opentofu/version.dev=no'
    artifact=work/'artifact'; binary=artifact/'platform-c0test-inspect'
    run(['build',*flags,'-ldflags='+ld,'-o',str(binary),'./cmd/platform-c0test-inspect'])
    data=binary.read_bytes()
    require(data[:7]==b'\x7fELF\x02\x01\x01' and struct.unpack_from('<H',data,18)[0]==62,'not ELF64 little-endian amd64')
    # PT_INTERP would create an unbound dynamic-loader/runtime dependency.
    phoff=struct.unpack_from('<Q',data,32)[0]; size,count=struct.unpack_from('<HH',data,54)
    require(not any(struct.unpack_from('<I',data,phoff+i*size)[0]==3 for i in range(count)),'dynamic ELF refused')
    if a.test:
        env['C0TEST_TEST_HELPER']=str(binary)
        run(['test',*flags,'-ldflags='+ld,'-count=1','-v','./internal/c0testjson','./internal/c0testnative','./cmd/platform-c0test-inspect'],stdout=(work/'focused-proof.log').open('wb'),stderr=subprocess.STDOUT)
        run(['test',*flags,'-ldflags='+ld,'-count=1','-v','-run=^TestC0TestRawCheckEnums$','./internal/states/statefile'],stdout=(work/'check-enum-proof.log').open('wb'),stderr=subprocess.STDOUT)
    # go version -m contains precisely the transitively linked module versions
    # and sums. The first line alone contains the machine-local binary path.
    info=run(['version','-m',str(binary)],capture_output=True).stdout.splitlines()[1:]
    (artifact/'modules.txt').write_bytes(b'\n'.join(info)+b'\n')
    schema=HERE/'internal/c0testnative/c0test-host-native.json'
    shutil.copyfile(schema,artifact/schema.name)
    files={f.name:{'sha256':digest(f.read_bytes()),'size':f.stat().st_size,'mode':'0755' if f==binary else '0644'} for f in sorted(artifact.iterdir())}
    manifest={'schema_version':1,'component':'platform-c0test-inspect','api_version':1,'scope':'EFFECTIVE_PATHS_ONLY','platform':lock['platform'],'source_lock':lock,'source_closure_sha256':digest(closure),'build_flags':flags+['-ldflags='+ld],'dependency_content':dependencies,'files':files}
    (artifact/'manifest.json').write_bytes(canonical(manifest))
    (artifact/'SHA256SUMS').write_text(''.join(digest(f.read_bytes())+'  '+f.name+'\n' for f in sorted(artifact.iterdir()) if f.name!='SHA256SUMS'))
    package=work/'platform-c0test-inspect-linux-amd64.tar.gz'
    # Stable order, headers, uid/gid, modes and gzip timestamp, not tar defaults.
    with package.open('wb') as raw, gzip.GzipFile(fileobj=raw,mode='wb',filename='',mtime=0) as gz, tarfile.open(fileobj=gz,mode='w',format=tarfile.USTAR_FORMAT) as t:
        for f in sorted(artifact.iterdir()):
            b=f.read_bytes();h=tarfile.TarInfo(f.name);h.size=len(b);h.mode=0o755 if f==binary else 0o644;h.mtime=0;h.uid=h.gid=0;h.uname=h.gname='root';t.addfile(h,io.BytesIO(b))
    (work/'package.sha256').write_text(digest(package.read_bytes())+'  '+package.name+'\n')
    print('built public-source artifact and binary-byte manifest; no installation or admission')
if __name__=='__main__': main()
