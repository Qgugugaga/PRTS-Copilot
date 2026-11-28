"""Download only the approved PERF-I0-001 release asset, without executing it."""
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

ROOT=Path(__file__).resolve().parents[2]
URL='https://github.com/GameTechDev/PresentMon/releases/download/v2.3.1/PresentMon-2.3.1-x64.exe'
SIZE=421312
SHA='364e5d98d4d134bd54dd25c22ed2ca2f4883f8bc3ed6502bee0c151e3436d30c'
REF='717c5bf14e80a4a06b70cd16415ae8d40a7ce201'
DEST=ROOT/'.cache/i0-tools/PERF-I0-001/PresentMon-2.3.1-x64.exe'
REPORT=ROOT/'reports/I0/perf-i0-001-download.json'
HOSTS={'github.com','release-assets.githubusercontent.com','objects.githubusercontent.com'}


def check(url):
    parts=urlsplit(url)
    if parts.scheme!='https' or parts.hostname not in HOSTS or parts.username or parts.password:
        raise ValueError('Unapproved asset redirect')
    return parts.hostname


class Restrict(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def run():
    evidence={'approval':'PERF-I0-001 APPROVED_WITH_CONDITIONS','url':URL,'commit':REF,
              'expected_size':SIZE,'expected_sha256':SHA,'executed':False,'status':'Blocked'}
    tmp=DEST.with_suffix('.exe.partial')
    try:
        DEST.parent.mkdir(parents=True,exist_ok=True)
        if not DEST.exists():
            with build_opener(Restrict()).open(URL,timeout=30) as src:
                evidence['download_host']=check(src.url)
                evidence['http_status']=src.status
                count=0
                with tmp.open('xb') as out:
                    while data:=src.read(64*1024):
                        count+=len(data)
                        if count>SIZE:
                            raise ValueError('Official asset exceeded authorized byte count')
                        out.write(data)
        file=DEST if DEST.exists() else tmp
        evidence['actual_size']=file.stat().st_size
        with file.open('rb') as source:
            evidence['actual_sha256']=hashlib.file_digest(source,'sha256').hexdigest()
        if evidence['actual_size']!=SIZE or evidence['actual_sha256']!=SHA:
            raise ValueError('Official asset size or SHA256 mismatch')
        if file==tmp:
            tmp.rename(DEST)
        evidence['status']='Pass'
        evidence['cached_path']=DEST.relative_to(ROOT).as_posix()
    except Exception as exc:
        evidence['error']=type(exc).__name__+': '+str(exc).split('?')[0]
        raise
    finally:
        REPORT.write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('PERF-I0-001 size and SHA256 verified; awaiting trust verification')


if __name__=='__main__':
    run()
