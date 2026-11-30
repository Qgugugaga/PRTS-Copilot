"""Observe the frozen I1 Release, with the owner operating network, scale and window."""
import argparse
from contextlib import closing
import ctypes as c
from ctypes import wintypes as w
from datetime import datetime, timezone
from hashlib import file_digest
import http.client
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
from threading import Event, Thread
import time

from i1_validate_desktop import FORMAL, GIB, ROOT, alive, listeners, memory_available, process_tree
from i1_restore_isolated import BUDGET as B4_BUDGET, full_bytes as b4_bytes

BUILD = ROOT / 'build/i1/desktop-dev'
EXE = BUILD / 'release-target/x86_64-pc-windows-msvc/release/prts-copilot.exe'
EVIDENCE = ROOT / '.cache/i1/release-0006'
LOG = ROOT / 'logs/i1/core.jsonl'
PIDFILE = FORMAL / 'cluster/postmaster.pid'
SYSTEM = Path(os.environ['SystemRoot']) / 'System32'
USER = c.WinDLL('user32', use_last_error=True)
IP_HELPER = c.WinDLL('iphlpapi')
TCP = IP_HELPER.GetExtendedTcpTable
TCP.argtypes = (c.c_void_p, c.POINTER(w.DWORD), w.BOOL, w.ULONG, c.c_int, w.ULONG)
CALLBACK = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
USER.EnumWindows.argtypes = (CALLBACK, w.LPARAM)
USER.GetWindowThreadProcessId.argtypes = (w.HWND, c.POINTER(w.DWORD))
USER.GetDpiForWindow.argtypes = (w.HWND,)
USER.GetWindowRect.argtypes = (w.HWND, c.POINTER(w.RECT))
USER.IsWindowVisible.argtypes = (w.HWND,)
USER.IsZoomed.argtypes = (w.HWND,)


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def project_is_idle():
    if PIDFILE.exists() or any((ROOT / name).exists() for name in (
        '.cache/i1/b4-benchmark-final-01/postgresql/cluster/postmaster.pid',
        '.cache/i1/b4-benchmark-restore-01/cluster/postmaster.pid',
    )):
        raise RuntimeError('A project database is already running. Close its normal window before testing.')
    command = [str(SYSTEM / 'tasklist.exe'), '/FI', 'IMAGENAME eq prts-copilot.exe', '/FO', 'CSV', '/NH']
    running = subprocess.check_output(command, timeout=6, creationflags=subprocess.CREATE_NO_WINDOW)
    if b'prts-copilot.exe' in running.lower():
        raise RuntimeError('A workbench is already running.')
    if memory_available() < 3 * GIB // 2:
        raise RuntimeError('Insufficient available physical memory for startup.')
    if b4_bytes() + 32 * 1024**2 >= B4_BUDGET:
        raise RuntimeError('Insufficient B4 headroom for ordinary startup and shutdown.')


def audit_artifact():
    report = json.loads((BUILD / 'cargo-release-16-exe.json').read_bytes())
    if EXE.resolve(strict=True) != EXE or digest(EXE) != report['sha256'] or report['machine'] != '0x8664':
        raise RuntimeError('The actual Release artifact does not match its build record.')
    policy = ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS', 'WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER',
              'WEBVIEW2_WAIT_FOR_SCRIPT_DEBUGGER')
    if any(os.environ.get(key) for key in policy):
        raise RuntimeError('A WebView2 debug-related environment override is present.')
    return report['sha256']


def window(pid):
    visible = []

    @CALLBACK
    def collect(handle, _):
        owner = w.DWORD()
        USER.GetWindowThreadProcessId(handle, c.byref(owner))
        if owner.value == pid and USER.IsWindowVisible(handle):
            bounds = w.RECT()
            if USER.GetWindowRect(handle, c.byref(bounds)):
                dpi = USER.GetDpiForWindow(handle)
                if dpi and bounds.right - bounds.left > 100 and bounds.bottom - bounds.top > 100:
                    visible.append({'dpi': dpi, 'width': bounds.right - bounds.left,
                                    'height': bounds.bottom - bounds.top, 'maximized': bool(USER.IsZoomed(handle))})
        return True

    if not USER.EnumWindows(collect, 0):
        raise c.WinError(c.get_last_error())
    return sorted(visible, key=lambda item: item['width'] * item['height'], reverse=True)


class Tcp6Row(c.Structure):
    _fields_ = [('local', c.c_ubyte * 16), ('local_scope', w.DWORD), ('port', w.DWORD),
                ('remote', c.c_ubyte * 16), ('remote_scope', w.DWORD), ('remote_port', w.DWORD),
                ('state', w.DWORD), ('pid', w.DWORD)]


class ConnectivityHint(c.Structure):
    _fields_ = [('level', c.c_int), ('cost', c.c_int), ('approaching', c.c_ubyte),
                ('over_limit', c.c_ubyte), ('roaming', c.c_ubyte)]


IP_HELPER.GetNetworkConnectivityHint.argtypes = (c.POINTER(ConnectivityHint),)


def count_owned_ipv6(pids):
    size = w.DWORD()
    TCP(None, c.byref(size), False, 23, 3, 0)
    data = c.create_string_buffer(size.value)
    if TCP(data, c.byref(size), False, 23, 3, 0):
        raise RuntimeError('Could not check the IPv6 listener table.')
    count = w.DWORD.from_buffer(data).value
    return sum(Tcp6Row.from_buffer(data, 4 + index * c.sizeof(Tcp6Row)).pid in pids for index in range(count))


def network_state():
    route = SYSTEM / 'route.exe'
    ipv4 = subprocess.check_output([route, 'print', '-4'], timeout=4, creationflags=subprocess.CREATE_NO_WINDOW)
    ipv6 = subprocess.check_output([route, 'print', '-6'], timeout=4, creationflags=subprocess.CREATE_NO_WINDOW)
    defaults_v4 = len(re.findall(rb'^\s*0\.0\.0\.0[ \t]+0\.0\.0\.0[ \t]+', ipv4, re.M))
    defaults_v6 = len(re.findall(rb'^[ \t]+\d+[ \t]+\d+[ \t]+::/0[ \t]+', ipv6, re.M))
    # Inspect actual network prefixes. Selecting a preferred interface does not establish external reachability.
    routes_v4 = re.findall(rb'^[ \t]+((?:[0-9]{1,3}\.){3}[0-9]{1,3})[ \t]+'
                           rb'((?:[0-9]{1,3}\.){3}[0-9]{1,3})[ \t]+'
                           rb'(?:[0-9]{1,3}\.){3}[0-9]{1,3}[ \t]+', ipv4, re.M)
    routes_v6 = re.findall(rb'^[ \t]+\d+[ \t]+\d+[ \t]+([0-9a-fA-F:]+/\d+)[ \t]+'
                           rb'[0-9a-fA-F]*:[0-9a-fA-F:%]+(?:[ \t\r]|$)', ipv6, re.M)
    prefixes = [ipaddress.IPv4Network((address.decode(), mask.decode()), strict=False) for address, mask in routes_v4]
    prefixes.extend(ipaddress.IPv6Network(value.decode(), strict=False) for value in routes_v6)
    external = [network for network in prefixes if network.is_global and not network.is_multicast]
    hint = ConnectivityHint()
    if IP_HELPER.GetNetworkConnectivityHint(c.byref(hint)):
        raise OSError('The Windows network connectivity hint could not be read.')
    return {'ipv4_defaults': defaults_v4, 'ipv6_defaults': defaults_v6, 'external_route_count': len(external),
            'windows_connectivity': hint.level}


def isolated_from_external(state):
    return (not state['ipv4_defaults'] and not state['ipv6_defaults'] and not state['external_route_count']
            and state['windows_connectivity'] in (1, 2))


def events_from(offset):
    if not LOG.exists():
        return []
    with LOG.open('rb') as stream:
        stream.seek(offset)
        return [item['code'] for line in stream if (item := json.loads(line))]


def write_result(folder, name, value):
    with (folder / name).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False)


def invalid_flags(sha):
    folder = EVIDENCE / 'invalid-flags'
    folder.mkdir()
    results = []
    for index, args in enumerate((('--i1-validation',), ('--i1-validation', '3'),
                                  ('--i1-validation', 'pending'), ('--unsupported-i1',)), start=1):
        project_is_idle()
        initial = LOG.stat().st_size if LOG.exists() else 0
        descendants = False
        has_window = False
        with (folder / f'{index:02}-stderr.log').open('xb') as err:
            app = subprocess.Popen([str(EXE), *args], cwd=ROOT, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=err)
            limit = time.monotonic() + 6
            while app.poll() is None:
                descendants |= any(item['pid'] != app.pid for item in process_tree(app.pid))
                has_window |= bool(window(app.pid))
                if time.monotonic() > limit:
                    raise RuntimeError('Unexpected process remained. Close an unexpected window without changing settings.')
                time.sleep(.02)
        stderr = (folder / f'{index:02}-stderr.log').read_bytes()
        verified = (app.returncode != 0 and not descendants and not has_window and not PIDFILE.exists()
                    and not events_from(initial) and b'invalid workbench arguments' in stderr)
        results.append({'flags': args, 'exit': app.returncode, 'descendant_seen': descendants,
                        'workbench_window_seen': has_window, 'pre_initialization_rejected': verified})
    write_result(folder, 'result.json', {'sha256': sha, 'results': results})
    if not all(row['pre_initialization_rejected'] for row in results):
        raise RuntimeError('A Release argument failed the before-initialization rejection check.')
    print('Release rejected all four invalid invocations before starting the workbench.')


def check_core(core_port):
    results = []
    for headers, expected in (({}, 401), ({'Origin': 'https://fixture.invalid'}, 403),
                               ({'Host': 'fixture.invalid'}, 403)):
        with closing(http.client.HTTPConnection('127.0.0.1', core_port, timeout=2)) as client:
            client.request('GET', '/api/v1/health', headers=headers)
            response = client.getresponse()
            data = json.loads(response.read(4096))
            if (response.status != expected or response.getheader('Cache-Control') != 'no-store'
                    or set(data) != {'code', 'message', 'request_id'}):
                raise RuntimeError('The owned Release Core did not enforce the expected local request boundary.')
            results.append(response.status)
    return results


def observe(app, seen, observed):
    rows = process_tree(app.pid)
    owned = {item['pid'] for item in rows}
    seen.update((item['pid'], item['created']) for item in rows)
    ports = listeners(owned)
    observed.update((item['pid'], item['port']) for item in ports)
    ipv6 = count_owned_ipv6(owned)
    if ipv6 or any(item['address'] != '127.0.0.1' for item in ports):
        raise RuntimeError('An unexpected owned listener is open.')
    return ports, window(app.pid), rows


def debug_command_line_check(pids):
    powershell = SYSTEM / 'WindowsPowerShell/v1.0/powershell.exe'
    ids = ','.join(str(pid) for pid in sorted(pids))
    command = (
        "$ErrorActionPreference='Stop'; "
        f"$ids=@({ids}); "
        "$seen=0; $debug=0; $credential=0; "
        "foreach($idItem in $ids) { "
        "$p=Get-CimInstance Win32_Process -Filter \"ProcessId = $idItem\"; "
        "if($p.CommandLine) { $seen++; "
        "if($p.CommandLine -match '(?i)--(?:remote-debugging|inspect)(?:[-= \\s]|$)') { $debug++ }; "
        "if($p.CommandLine -match '(?i)--(?:token|authorization|password)(?:[= \\s]|$)') { $credential++ } } }; "
        "[pscustomobject]@{observed=$seen; debug_flags=$debug; credential_flags=$credential} | ConvertTo-Json -Compress"
    )
    raw = subprocess.check_output([powershell, '-NoProfile', '-NonInteractive', '-Command', command], timeout=12,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
    measured = json.loads(raw)
    if measured['observed'] < 4 or measured['debug_flags'] or measured['credential_flags']:
        raise RuntimeError('The Release command-line security check did not pass.')
    return measured


def ready_release(app, offset, seen, observed):
    cutoff = time.monotonic() + 36
    while app.poll() is None and time.monotonic() < cutoff:
        ports, windows, rows = observe(app, seen, observed)
        if windows and len(ports) == 2 and PIDFILE.exists() and 'postgres_ready' in events_from(offset):
            fields = PIDFILE.read_text().splitlines()
            pg = [item for item in ports if item['port'] == int(fields[3]) and item['pid'] == int(fields[0])]
            if pg and Path(fields[1]) == FORMAL / 'cluster':
                core = next(item for item in ports if item != pg[0])
                python = any(item['pid'] == core['pid'] and Path(item['path']).name.casefold() == 'python.exe'
                             for item in rows)
                if python:
                    return {'window': windows[0], 'core_negative_http_codes': check_core(core['port']),
                            'owned_ipv4_loopback_count': len(ports), 'owned_ipv6_listeners': 0,
                            'command_line_flags': debug_command_line_check({item['pid'] for item in rows})}
        time.sleep(.2)
    raise RuntimeError('The Release did not reach verified readiness within the bound.')


def checklist(offline):
    print('\n在工作台依次查看「总览」「运行状态」「设置」「诊断与日志」「关于与许可」。')
    print('确认 PostgreSQL 就绪、设置页有数据库版本、刷新诊断能显示结果，关于页版本和许可可见。请勿点击保存。')
    print('最大化后还原，并检查导航可点击、内容无裁切。按 F12 和 Ctrl+Shift+I，确认没有打开开发者工具。')
    if offline:
        print('如果可以，请保存仅包含工作台的必要截图到本机，不用上传。暂时保持离线。')
    return input('全部符合请输入 y。若有异常请输入 n： ').strip().lower() == 'y'


def complete_shutdown(events):
    ordered = ['postgres_ready', 'writes_disabled', 'transactions_drained', 'postgres_stopped', 'core_stopped']
    # A read-only DB health check may finish after request_stop() clears ready.
    # Core can log one spurious memory_recovered there, but cannot reopen writes.
    return events in (ordered, [*ordered[:2], 'memory_recovered', *ordered[2:]])


def monitor(process, stop, seen, observed, samples, problems, expected_offline):
    started = time.monotonic()
    next_route = started
    while not stop.is_set() and process.poll() is None:
        try:
            ports, windows, rows = observe(process, seen, observed)
            free = memory_available()
            own_bytes = sum(item['private_bytes'] or 0 for item in rows)
            now = time.monotonic()
            run = {'elapsed_s': round(now - started, 3), 'available_bytes': free, 'private_bytes': own_bytes,
                   'ports': len(ports), 'windows': windows}
            if now >= next_route:
                run['network'] = network_state()
                run['b4_bytes'] = b4_bytes()
                if isolated_from_external(run['network']) != expected_offline:
                    problems.append('Windows route changed during the active phase')
                if run['b4_bytes'] + 16 * 1024**2 >= B4_BUDGET:
                    problems.append('The B4 storage reserve was reached')
                next_route = now + 3
            samples.append(run)
            if free < GIB or own_bytes > GIB:
                problems.append('A runtime resource protection threshold was reached')
            if now - started > 300:
                problems.append('The current interactive phase exceeded five minutes')
            if problems:
                print('\n测试保护条件触发。请正常关闭工作台，保留证据并恢复原网络与显示设置。', flush=True)
                return
        except (OSError, RuntimeError, subprocess.SubprocessError):
            if process.poll() is None:
                problems.append('Local process, window or routing observation failed')
            return
        stop.wait(.4)


def run_session(folder, expected_offline, baseline_dpi=None, shutdown_only=False):
    before = network_state()
    if isolated_from_external(before) != expected_offline:
        raise RuntimeError('Windows route state does not match this phase.')
    project_is_idle()
    offset = LOG.stat().st_size if LOG.exists() else 0
    seen, observed = set(), set()
    samples, problems = [], []
    stop = Event()
    watcher = None
    with (folder / 'stderr.log').open('xb') as err:
        process = subprocess.Popen([str(EXE)], cwd=ROOT, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=err)
        try:
            result = ready_release(process, offset, seen, observed)
            ready_network = network_state()
            watcher = Thread(target=monitor, args=(process, stop, seen, observed, samples, problems, expected_offline))
            watcher.start()
            print(f"Release 已就绪，实际窗口 DPI {result['window']['dpi']}。", flush=True)
            visual = None if shutdown_only else checklist(expected_offline)
            _, current, _ = observe(process, seen, observed)
            restored_dpi = None
            if expected_offline and not shutdown_only:
                input('请保持离线，将 Windows 显示缩放恢复到原值，再返回这里按 Enter。工作台保持打开。')
                _, restored, _ = observe(process, seen, observed)
                restored_dpi = restored[0]['dpi'] if restored else None
            if shutdown_only:
                print('请点击工作台右上角关闭，并保持离线。等此窗口明确提示可以联网后再恢复网络。', flush=True)
            else:
                input('请点击工作台右上角关闭，再回到此窗口按 Enter。')
            exit_code = process.wait(timeout=35)
        except BaseException:
            if process.poll() is None:
                print('请正常关闭本次 PRTS Copilot 工作台。测试不会强制结束数据库。', flush=True)
            raise
        finally:
            if watcher:
                stop.set()
                watcher.join()
            write_result(folder, 'samples.json', samples)
    for _ in range(25):
        if not alive(seen):
            break
        time.sleep(.1)
    remaining = len([p for p in listeners({key for key, _ in seen}) if (p['pid'], p['port']) in observed])
    events = events_from(offset)
    after = network_state()
    different_dpi = baseline_dpi is None or result['window']['dpi'] != baseline_dpi
    nominal_close = (exit_code == 0 and not remaining and not alive(seen) and not PIDFILE.exists()
                     and complete_shutdown(events))
    result.update(pre_start_network=before, ready_network=ready_network, after_close_network=after,
                  user_visual_checks_confirmed=visual, second_dpi_confirmed=different_dpi,
                  window_after_checks=current[0] if current else None, restored_window_dpi=restored_dpi,
                  normal_close=nominal_close, exit=exit_code, events=events, remaining_ports=remaining,
                  survivors=len(alive(seen)), max_observed=any(item['maximized'] for row in samples for item in row['windows']),
                  observation_problems=problems, utc=timestamp())
    result['pass'] = (nominal_close and different_dpi and (shutdown_only or visual) and not problems
                      and isolated_from_external(ready_network) == expected_offline
                      and isolated_from_external(after) == expected_offline
                      and (not expected_offline or shutdown_only or restored_dpi == baseline_dpi))
    write_result(folder, 'result.json', result)
    return result


def wait_for_offline(folder):
    deadline = time.monotonic() + 360
    with (folder / 'pre-launch-network.jsonl').open('x', encoding='utf-8') as audit:
        while True:
            answer = input('断开外网后按 Enter 重检，输入 q 可退出：').strip().lower()
            if answer == 'q' or time.monotonic() >= deadline:
                raise SystemExit('离线准入未满足，未启动工作台。')
            state = network_state()
            audit.write(json.dumps({'utc': timestamp(), **state}) + '\n')
            audit.flush()
            if isolated_from_external(state):
                return
            print(f"系统仍有外网路由。IPv4 默认路由 {state['ipv4_defaults']}，IPv6 默认路由 "
                  f"{state['ipv6_defaults']}，公网路由 {state['external_route_count']}，"
                  f"Windows 连通级别 {state['windows_connectivity']}。")


def offline_phase(sha, folder, first, resumed):
    print('\n请在 Windows 断开外网，保留系统回环。断开 Wi-Fi、网线及其他上网连接。')
    print(f"在线基线实测 DPI 为 {first['window']['dpi']}。将显示缩放改到另一个实际可用档位。")
    next_number = len(list(folder.glob('offline-retry-*'))) + 1
    offline = folder / (f'offline-retry-{next_number:02}' if resumed else 'offline-other-dpi')
    offline.mkdir()
    try:
        wait_for_offline(offline)
        second = run_session(offline, True, first['window']['dpi'])
    finally:
        input('请恢复网络。如果尚未恢复原 Windows 缩放，现在恢复。完成后按 Enter。')
        reconnect = network_state()
        name = f'restored-network-retry-{next_number:02}.json' if resumed else 'restored-network.json'
        write_result(folder, name, {'network': reconnect, 'reconnected': not isolated_from_external(reconnect),
                                    'utc': timestamp()})
    passed = second['pass'] and not isolated_from_external(reconnect)
    write_result(folder, 'result.json', {'sha256': sha, 'pass': passed, 'original_dpi': first['window']['dpi'],
                                         'second_dpi': second['window']['dpi'], 'utc': timestamp()})
    print('实机记录已保存。请在 Codex 回复「完成」。' if passed else '有未通过项。请在 Codex 回复「已保存，有异常」。')
    if not passed:
        raise SystemExit(1)


def field(sha, batch, resume=False):
    if not re.fullmatch(r'[a-z0-9-]{1,40}', batch):
        raise SystemExit('Invalid evidence label.')
    folder = EVIDENCE / batch
    baseline = folder / 'online-baseline'
    if resume:
        first_run = json.loads((folder / 'run.json').read_bytes())
        first = json.loads((baseline / 'result.json').read_bytes())
        if (first_run['sha256'] != sha or not first['pass'] or (folder / 'result.json').exists()
                or any(folder.glob('offline-*/stderr.log'))):
            raise RuntimeError('The saved online baseline cannot be resumed safely.')
        print('已保留通过的在线基线，只继续此前未启动的离线阶段。')
    else:
        folder.mkdir()
        write_result(folder, 'run.json', {'sha256': sha, 'operator_started_utc': timestamp()})
        print('I1 两阶段实机验收。脚本只启动、观察和读取工作台。网络和显示缩放由你操作。')
        input('确认没有需要保持联网的工作、已记录当前缩放、正式工作台已关闭后，按 Enter 开始在线基线。')
        baseline.mkdir()
        first = run_session(baseline, False)
        if not first['pass']:
            raise SystemExit('在线基线有未通过项。请保留结果联系 Codex。')
    offline_phase(sha, folder, first, resume)


def offline_shutdown(sha, batch):
    folder = EVIDENCE / batch
    full = json.loads((folder / 'result.json').read_bytes())
    attempts = sorted(path for path in folder.glob('offline-*/result.json') if path.parent.name != 'offline-close-only')
    if len(attempts) != 1:
        raise RuntimeError('The previous offline launch record is ambiguous.')
    prior = json.loads(attempts[0].read_bytes())
    if (full['sha256'] != sha or full['pass'] or not prior['user_visual_checks_confirmed']
            or not prior['second_dpi_confirmed'] or not prior['normal_close']
            or prior['restored_window_dpi'] != full['original_dpi']
            or not isolated_from_external(prior['pre_start_network'])
            or not isolated_from_external(prior['ready_network'])
            or prior['observation_problems'] != ['Windows route changed during the active phase']):
        raise RuntimeError('The saved evidence does not justify a shutdown-only retry.')
    offline = folder / 'offline-close-only'
    offline.mkdir()
    try:
        print('只补最后一项：离线启动并离线关闭。显示缩放保持现值，无需重新逐页检查。')
        wait_for_offline(offline)
        result = run_session(offline, True, shutdown_only=True)
        print('离线关闭证据已记录。现在可以恢复联网。' if result['pass'] else '关闭验证已停止。现在可以恢复联网。')
    finally:
        input('请恢复网络，再按 Enter 完成记录。')
        restored = network_state()
        write_result(offline, 'network-restored.json', {'network': restored,
                                                        'reconnected': not isolated_from_external(restored)})
    passed = result['pass'] and not isolated_from_external(restored)
    write_result(folder, 'close-retest-result.json', {'sha256': sha, 'pass': passed, 'utc': timestamp()})
    print('记录已完成。请回复 Codex「完成」。' if passed else '仍有异常。请保留记录并通知 Codex。')
    if not passed:
        raise SystemExit(1)


def evaluate_saved_closure(sha, batch):
    folder = EVIDENCE / batch
    offline = folder / 'offline-close-only'
    run_path = offline / 'result.json'
    samples_path = offline / 'samples.json'
    restoration_path = offline / 'network-restored.json'
    recorded = json.loads((folder / 'close-retest-result.json').read_bytes())
    run = json.loads(run_path.read_bytes())
    restoration = json.loads(restoration_path.read_bytes())
    samples = json.loads(samples_path.read_bytes())
    networks = [item['network'] for item in samples if 'network' in item]
    networks.extend(run[k] for k in ('pre_start_network', 'ready_network', 'after_close_network'))
    passed = (
        recorded['sha256'] == sha and complete_shutdown(run['events'])
        and run['exit'] == 0 and not run['observation_problems'] and not run['remaining_ports'] and not run['survivors']
        and bool(samples) and all(isolated_from_external(item) for item in networks)
        and restoration['reconnected'] and restoration['network']['windows_connectivity'] == 3
        and not PIDFILE.exists()
    )
    result = {'sha256': sha, 'pass': passed, 'original_runner_pass': recorded['pass'],
              'offline_network_observations': len(networks), 'observed_event_order': run['events'],
              'evidence_sha256': {p.name: digest(p) for p in (run_path, samples_path, restoration_path)},
              'assessment': 'Validated ordered shutdown; original raw evidence retained', 'utc': timestamp()}
    write_result(folder, 'close-evaluation.json', result)
    print(json.dumps(result, indent=2))
    if not passed:
        raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('invalid-flags', 'network-observation', 'field', 'resume-offline',
                                         'offline-shutdown', 'evaluate-saved-closure'))
    parser.add_argument('--batch', default='field-01')
    options = parser.parse_args()
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    if options.mode == 'network-observation':
        print(json.dumps(network_state()))
    else:
        sha256 = audit_artifact()
        if options.mode == 'invalid-flags':
            invalid_flags(sha256)
        elif options.mode == 'offline-shutdown':
            offline_shutdown(sha256, options.batch)
        elif options.mode == 'evaluate-saved-closure':
            evaluate_saved_closure(sha256, options.batch)
        else:
            field(sha256, options.batch, options.mode == 'resume-offline')
