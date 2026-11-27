"""Execute the approved, fixed offline DEP-I0-002 installation, never resolve online."""
import hashlib, json, os, platform, re, subprocess, sys, sysconfig, time, zipfile
from email.parser import Parser
from pathlib import Path
from pip._vendor.packaging.markers import default_environment
from pip._vendor.packaging.requirements import Requirement
from pip._vendor.packaging.specifiers import SpecifierSet
from pip._vendor.packaging.tags import sys_tags
from pip._vendor.packaging.utils import canonicalize_name, parse_wheel_filename

ROOT = Path(__file__).resolve().parents[2]
BASE = Path(r'D:\Program Files\Python3.14.0\python.exe')
VENV = ROOT / '.venv-i0-ocr'
CACHE = ROOT / '.cache/i0-deps/DEP-I0-001'
TEMP = ROOT / '.cache/i0-deps/DEP-I0-002-tmp'
OUT = ROOT / 'reports/I0/install-0001.json'
BUDGET = 1024**3

def disk_bytes():
    return sum(p.stat().st_size for d in (VENV, TEMP, ROOT/'private/i0/ocr-compare-0001')
               if d.exists() for p in d.rglob('*') if p.is_file())

def run():
    if VENV.exists() or OUT.exists():
        raise RuntimeError('Existing environment/report; inspect instead of overwriting')
    result = {'date': '2026-11-27', 'approval': 'DEP-I0-002 APPROVED limited',
              'executable': sys.executable, 'python': platform.python_version(),
              'abi': sysconfig.get_config_var('SOABI'), 'platform': platform.platform(),
              'steps': [], 'status': 'Blocked', 'errors': []}
    def save():
        result['disk_bytes'] = disk_bytes()
        OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    try:
        if Path(sys.executable).resolve() != BASE.resolve() or platform.python_version() != '3.14.0' or platform.machine() != 'AMD64':
            raise RuntimeError('Unapproved interpreter/platform')
        plan = json.loads((ROOT/'reports/I0/dependency-metadata-0002.json').read_text(encoding='utf-8'))['packages']
        lock = ROOT/'reports/I0/download-candidates-0001.txt'
        rows = {}
        for line in lock.read_text(encoding='utf-8').splitlines():
            if not line or line.startswith('#'):
                continue
            match = re.fullmatch(r'([A-Za-z0-9_-]+)==([0-9A-Za-z.]+) --hash=sha256:([a-f0-9]{64})', line)
            if not match or canonicalize_name(match[1]) in rows:
                raise RuntimeError('Unexpected lock syntax, URL, option or duplicate')
            rows[canonicalize_name(match[1])] = (match[2], match[3])
        expected = {canonicalize_name(n):(p['version'],p['sha256']) for n,p in plan.items()}
        if rows != expected or len(rows) != 21:
            raise RuntimeError('Lock differs from approved 21 wheels')
        active = []
        env_marker = default_environment(); env_marker['extra'] = ''
        tags = set(sys_tags()); expanded = 0
        for name, item in plan.items():
            path = CACHE/item['filename']
            with path.open('rb') as f:
                digest = hashlib.file_digest(f,'sha256').hexdigest()
            if digest != item['sha256'] or path.stat().st_size != item['bytes']:
                raise RuntimeError('Wheel changed: '+name)
            if not (parse_wheel_filename(path.name)[3] & tags):
                raise RuntimeError('Wheel ABI/platform mismatch: '+name)
            with zipfile.ZipFile(path) as z:
                expanded += sum(i.file_size for i in z.infolist())
                meta = Parser().parsestr(z.read(next(n for n in z.namelist() if n.endswith('.dist-info/METADATA'))).decode())
                if meta['Version'] != item['version'] or canonicalize_name(meta['Name']) != canonicalize_name(name):
                    raise RuntimeError('Wheel metadata mismatch')
                if meta['Requires-Python'] and platform.python_version() not in SpecifierSet(meta['Requires-Python']):
                    raise RuntimeError('Requires-Python mismatch')
                for raw in meta.get_all('Requires-Dist',[]):
                    req=Requirement(raw)
                    if req.marker and not req.marker.evaluate(env_marker): continue
                    dep=rows.get(canonicalize_name(req.name))
                    if req.url or req.extras or not dep or dep[0] not in req.specifier:
                        raise RuntimeError('Dependency closure mismatch: '+raw)
                    active.append({'package':name,'requirement':raw})
        result.update(preflight='Pass', wheel_count=len(rows), active_requirements=active,
                      lock_sha256=hashlib.sha256(lock.read_bytes()).hexdigest(), expanded_bytes=expanded,
                      free_disk_bytes=__import__('shutil').disk_usage(ROOT).free)
        if expanded*2 + 64*1024**2 > BUDGET or result['free_disk_bytes'] < BUDGET:
            raise RuntimeError('Insufficient budget/free disk for conservative install peak')
        TEMP.mkdir(parents=True, exist_ok=False)
        env=os.environ.copy()
        env.update(TEMP=str(TEMP),TMP=str(TEMP),PIP_CACHE_DIR=str(TEMP/'pip-cache'),
                   PYTHONDONTWRITEBYTECODE='1',PIP_DISABLE_PIP_VERSION_CHECK='1')
        for key in ('PYTHONPATH','PYTHONHOME'): env.pop(key,None)
        commands=[
            [str(BASE),'-I','-B','-m','venv',str(VENV)],
            [str(VENV/'Scripts/python.exe'),'-I','-B','-m','pip','--isolated','--disable-pip-version-check','--require-virtualenv','install','--no-index','--require-hashes','--only-binary=:all:','--no-cache-dir','--no-compile','--no-deps','--find-links',str(CACHE),'-r',str(lock)],
            [str(VENV/'Scripts/python.exe'),'-I','-B','-m','pip','--isolated','--disable-pip-version-check','--require-virtualenv','check'],
            [str(VENV/'Scripts/python.exe'),'-I','-B','-m','pip','--isolated','--disable-pip-version-check','--require-virtualenv','list','--format=json']]
        for i,cmd in enumerate(commands):
            log=ROOT/f'reports/I0/install-step-{i+1:02d}.log'
            with log.open('xb') as f:
                child=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,env=env,cwd=ROOT)
                peak=0
                while child.poll() is None:
                    peak=max(peak,disk_bytes())
                    if peak>BUDGET:
                        child.kill(); child.wait(); raise RuntimeError('1GiB disk budget exceeded')
                    time.sleep(.25)
            result['steps'].append({'command':cmd,'log':log.relative_to(ROOT).as_posix(),
                                    'exit_code':child.returncode,'observed_peak_bytes':peak})
            save()
            if result['disk_bytes'] > BUDGET:
                raise RuntimeError('1GiB disk budget exceeded')
            if child.returncode: raise RuntimeError('Offline step failed; no fallback installation')
            if i==0:
                cfg=(VENV/'pyvenv.cfg').read_text()
                if 'include-system-site-packages = false' not in cfg: raise RuntimeError('Venv inherits globals')
                result['pyvenv_cfg']=cfg
        result['status']='Pass'
        print('DEP-I0-002 offline installation: Pass')
    except Exception as exc:
        result['errors'].append(str(exc)); raise
    finally:
        save()

if __name__=='__main__': run()
