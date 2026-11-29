import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { invoke, isTauri } from '@tauri-apps/api/core';
import './styles.css';

const pages = [['home', '总览', '▦'], ['runtime', '运行状态', '◉'], ['settings', '设置', '⚙'], ['logs', '诊断与日志', '≡'], ['about', '关于与许可', 'ⓘ']] as const;
type Page = typeof pages[number][0];
const coreLabels = {
  STARTING: '启动中', READY: '运行中', DEGRADED: '降级', STOPPING: '停止中',
  STOPPED: '已停止', FAILED: '故障', DISCONNECTED: '未连接',
};
type CoreState = keyof typeof coreLabels;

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
  const [compact, setCompact] = useState(() => localStorage.getItem('prts-ui-density') === 'compact');
  const title = pages.find(item => item[0] === page)?.[1];
  return <div className={`workspace ${compact ? 'compact' : ''}`}>
    <aside className="sidebar">
      <div className="brand"><span className="brand-mark">P</span><span>PRTS Copilot<small>桌面工作台</small></span></div>
      <nav aria-label="工作台导航">{pages.map(([id, label, icon]) =>
        <button type="button" key={id} aria-current={id === page ? 'page' : undefined} onClick={() => select(id)}>
          <span aria-hidden="true">{icon}</span>{label}</button>)}</nav>
      <div className="later"><h2>后续模块</h2>{['数据站', '攻略站', '战略辅助', '作战档案'].map(label => <span key={label}>{label}<small>未开放</small></span>)}</div>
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
            <button onClick={() => select('settings')}><strong>工作台设置</strong><small>管理本地显示偏好</small></button>
            <button onClick={() => select('about')}><strong>关于与许可</strong><small>查看版本与第三方声明</small></button>
          </section>
        </>}
        {page === 'runtime' && <Runtime core={core} />}
        {page === 'settings' && <section className="panel"><h2>显示偏好</h2>
          <label className="setting"><span><strong>紧凑布局</strong><small>保存在本机工作台</small></span>
            <input type="checkbox" checked={compact} onChange={event => {
              const enabled = event.currentTarget.checked;
              localStorage.setItem('prts-ui-density', enabled ? 'compact' : 'comfortable');
              setCompact(enabled);
            }} /></label></section>}
        {page === 'logs' && <section className="panel"><h2>诊断事件</h2><p>Core {coreLabels[core]}。服务日志待接入。</p></section>}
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
