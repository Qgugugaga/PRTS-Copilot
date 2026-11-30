import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { invoke, isTauri } from '@tauri-apps/api/core';
import { Station } from './station';
import './styles.css';

const pages = [
  ['home', '总览', '▦'], ['catalog', '数据图鉴', '◫'], ['profile', '个人配置', '◇'],
  ['runtime', '运行状态', '◉'], ['settings', '设置', '⚙'], ['logs', '诊断与日志', '≡'], ['about', '关于与许可', 'ⓘ'],
] as const;
type Page = typeof pages[number][0];
const coreLabels = {
  STARTING: '启动中', READY: '运行中', DEGRADED: '降级', STOPPING: '停止中',
  STOPPED: '已停止', FAILED: '故障', DISCONNECTED: '未连接',
};
type CoreState = keyof typeof coreLabels;
type Settings = { compact: boolean; revision: number };
type Diagnostic = {
  application_version: string; protocol_version: number; database: string; database_ready: boolean;
  schema_revision: string | null; events: Array<{ time: string; level: string; code: string; request_id: string | null }>;
};

async function coreJson<T>(command: string, input?: Record<string, unknown>): Promise<T> {
  return JSON.parse(await invoke<string>(command, input)) as T;
}

const eventNames: Record<string, string> = {
  postgres_ready: 'PostgreSQL 已就绪',
  postgres_unavailable: 'PostgreSQL 暂不可用',
  postgres_shutdown_unconfirmed: '未能确认数据库正常关闭',
  memory_pressure: '触发可用内存保护',
  memory_recovered: '可用内存恢复',
  settings_saved: '已保存配置',
  settings_revision_conflict: '配置版本冲突',
  log_open_failed: '日志目录不可写',
  log_write_failed: '无法写入日志文件',
};

function Diagnostics({ core }: { core: CoreState }) {
  const [report, setReport] = useState<Diagnostic | null>(null);
  const [notice, setNotice] = useState('');
  const refresh = () => {
    setNotice('正在读取诊断');
    void coreJson<Diagnostic>('read_diagnostics').then(data => {
      setReport(data);
      setNotice('');
    }, () => {
      setReport(null);
      setNotice('当前无法读取 Core 诊断。');
    });
  };
  useEffect(refresh, []);
  return <section className="panel">
    <h2>诊断事件</h2><p>Core {coreLabels[core]}</p>
    <button className="button" type="button" onClick={refresh}>刷新诊断</button>
    {notice && <p role="status">{notice}</p>}
    {report && <>
      <dl><dt>Core 版本</dt><dd>{report.application_version}</dd><dt>协议</dt><dd>{report.protocol_version}</dd>
        <dt>数据库</dt><dd>{report.database} · {report.database_ready ? '就绪' : '未就绪'}</dd>
        <dt>Schema</dt><dd>{report.schema_revision ?? '未知'}</dd></dl>
      {report.events.length === 0 ? <p>当前没有诊断事件。</p> :
        <ul>{report.events.slice().reverse().map((event, index) =>
          <li key={`${event.time}-${index}`}>{new Date(event.time).toLocaleString()} · {eventNames[event.code] ?? event.code}
            {event.request_id && <small> · {event.request_id}</small>}</li>)}</ul>}
    </>}
  </section>;
}

function currentPage(): Page {
  return pages.find(([id]) => id === window.location.hash.slice(1))?.[0] ?? 'home';
}

function Runtime({ core }: { core: CoreState }) {
  const services = [
    ['Core 服务', coreLabels[core], 'Windows 桌面宿主通过受鉴权回环检查健康状态'],
    ['PostgreSQL', core === 'READY' ? '就绪' : '未就绪', '项目本机配置与应用元数据'],
    ['识别服务', '未开放', '将在实时识别增量启用'],
  ];
  return <div className="state-list">{services.map(([name, status, detail]) =>
    <div className="state-row" key={name}><div><strong>{name}</strong><small>{detail}</small></div>
      <span className="status">{status}</span></div>)}</div>;
}

function App() {
  const [page, setPage] = useState<Page>(currentPage);
  const [version, setVersion] = useState('待确认');
  const [core, setCore] = useState<CoreState>(isTauri() ? 'STARTING' : 'DISCONNECTED');
  useEffect(() => {
    if (!isTauri()) return;
    void invoke<string>('app_version').then(setVersion, () => setVersion('读取失败'));
    let active = true;
    let timer: number | undefined;
    async function refresh() {
      try {
        const status = await invoke<CoreState>('core_status');
        if (active) setCore(Object.hasOwn(coreLabels, status) ? status : 'DISCONNECTED');
      } catch {
        if (active) setCore('DISCONNECTED');
      } finally {
        if (active) timer = window.setTimeout(refresh, 1000);
      }
    }
    void refresh();
    return () => { active = false; window.clearTimeout(timer); };
  }, []);
  const select = (id: Page) => { window.location.hash = id; };
  useEffect(() => {
    const change = () => setPage(currentPage());
    window.addEventListener('hashchange', change);
    return () => window.removeEventListener('hashchange', change);
  }, []);
  const [localCompact, setLocalCompact] = useState<boolean | null>(() => {
    const saved = localStorage.getItem('prts-ui-density');
    return saved === null ? null : saved === 'compact';
  });
  const [stored, setStored] = useState<Settings | null>(null);
  const [draft, setDraft] = useState(false);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState('');
  const pending = core === 'READY' && !stored;
  useEffect(() => {
    if (core !== 'READY') return;
    let active = true;
    void coreJson<Settings>('read_settings').then(value => {
      if (active) {
        setStored(value);
        setDraft(value.compact);
      }
    }, () => { if (active) setNotice('无法读取数据库配置。'); });
    return () => { active = false; };
  }, [core]);
  async function save() {
    if (core !== 'READY' || !stored || saving) return;
    setSaving(true);
    setNotice('');
    try {
      const value = await coreJson<Settings>('save_settings', { compact: draft, revision: stored.revision });
      setStored(value);
      setDraft(value.compact);
      setNotice(`已保存，版本 ${value.revision}。`);
    } catch (error) {
      if (error === 'REVISION_CONFLICT') {
        setNotice('配置已被其他请求修改。已尝试载入最新版本，请重新确认。');
        try {
          const current = await coreJson<Settings>('read_settings');
          setStored(current);
          setDraft(current.compact);
        } catch { setStored(null); }
      } else {
        setNotice('保存失败。当前设置未确认写入。');
      }
    } finally {
      setSaving(false);
    }
  }
  const compact = localCompact ?? stored?.compact ?? false;
  const title = pages.find(item => item[0] === page)?.[1];
  return <div className={`workspace ${compact ? 'compact' : ''}`}>
    <aside className="sidebar">
      <div className="brand"><span className="brand-mark">P</span><span>PRTS Copilot<small>桌面工作台</small></span></div>
      <nav aria-label="工作台导航">{pages.map(([id, label, icon]) =>
        <button type="button" key={id} aria-current={id === page ? 'page' : undefined} onClick={() => select(id)}>
          <span aria-hidden="true">{icon}</span>{label}</button>)}</nav>
      <div className="later"><h2>后续模块</h2>{['攻略站', '战略辅助', '作战档案'].map(label => <span key={label}>{label}<small>未开放</small></span>)}</div>
      <div className="sidebar-footer">本机离线</div>
    </aside>
    <div className="body">
      <header className="topbar"><span>工作台 <span className="divider">/</span> {title}</span><span className="status">Core {coreLabels[core]}</span></header>
      <main>
        <div className="page-title"><h1>{page === 'home' ? '运行总览' : title}</h1>
          {page === 'home' && <p>查看本机基础服务与工作台状态。</p>}</div>
        {page === 'home' && <>
          <section className="callout" aria-labelledby="offline-heading">
            <div className="offline-icon" aria-hidden="true">◌</div>
            <div><h2 id="offline-heading">Core {coreLabels[core]}</h2><p>{core === 'READY' ? '本机 PostgreSQL 已就绪。' : '本机持久化暂不可用。'}</p></div>
            <button className="button" onClick={() => select('logs')}>查看诊断 →</button>
          </section>
          <div className="row-head"><h2>本机服务</h2><button className="link-button" onClick={() => select('runtime')}>运行状态 →</button></div>
          <Runtime core={core} />
          <section className="quick-links" aria-label="常用操作">
            <button onClick={() => select('catalog')}><strong>数据图鉴</strong><small>查询赛季条目、来源与关联</small></button>
            <button onClick={() => select('profile')}><strong>个人配置</strong><small>管理干员持有和本机配置档</small></button>
          </section>
        </>}
        <Station page="catalog" active={page === 'catalog'} ready={core === 'READY'} />
        <Station page="profile" active={page === 'profile'} ready={core === 'READY'} />
        {page === 'runtime' && <Runtime core={core} />}
        {page === 'settings' && <section className="panel"><h2>显示偏好</h2>
          <label className="setting"><span><strong>此工作台使用紧凑布局</strong><small>本机显示偏好</small></span>
            <input type="checkbox" checked={compact} onChange={event => {
              const enabled = event.currentTarget.checked;
              localStorage.setItem('prts-ui-density', enabled ? 'compact' : 'comfortable');
              setLocalCompact(enabled);
            }} /></label>
          {localCompact !== null && <button className="link-button" type="button" onClick={() => {
            localStorage.removeItem('prts-ui-density');
            setLocalCompact(null);
          }}>使用已保存的默认布局</button>}
          <h2>默认布局</h2>
          <label className="setting"><span><strong>默认使用紧凑布局</strong><small>{stored ? `数据库版本 ${stored.revision}` : '未读取数据库配置'}</small></span>
            <input type="checkbox" checked={draft} disabled={core !== 'READY' || !stored || saving}
              onChange={event => setDraft(event.currentTarget.checked)} /></label>
          <button className="button" type="button" disabled={core !== 'READY' || !stored || saving || draft === stored.compact}
            onClick={() => { void save(); }}>{saving ? '正在保存' : '保存默认布局'}</button>
          <p role="status">{notice || (pending ? '正在读取数据库配置。' : core !== 'READY' ? '数据库未就绪，暂不可保存。' : '')}</p>
        </section>}
        {page === 'logs' && <Diagnostics core={core} />}
        {page === 'about' && <section className="panel"><h2>PRTS Copilot {version}</h2><p>非官方《明日方舟》卫戍协议辅助工作台。</p>
          <dl><dt>React / ReactDOM 19.2.6</dt><dd>MIT</dd><dt>Tauri JS API 2.12.5</dt><dd>MIT 或 Apache-2.0</dd>
            <dt>Tauri 2.12.7</dt><dd>MIT 或 Apache-2.0</dd>
            <dt>构建工具</dt><dd>TypeScript 6.0.3、Vite 8.3.7、Rolldown 1.2.18</dd></dl></section>}
      </main>
    </div>
  </div>;
}

const root = document.getElementById('root');
if (!root) throw new Error('缺少工作台根节点');
createRoot(root).render(<App />);
