import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './styles.css';

const pages = [['home', '总览', '▦'], ['runtime', '运行状态', '◉'], ['settings', '设置', '⚙'], ['logs', '诊断与日志', '≡'], ['about', '关于与许可', 'ⓘ']] as const;
type Page = typeof pages[number][0];
const services = [
  ['Core 服务', '未连接', '等待桌面宿主建立本机连接'],
  ['数据库', '待确认', '连接 Core 后读取实际状态'],
  ['识别服务', '未开放', '将在实时识别增量启用'],
];

function currentPage(): Page {
  return pages.find(([id]) => id === window.location.hash.slice(1))?.[0] ?? 'home';
}

function Runtime() {
  return <div className="state-list">{services.map(([name, status, detail]) =>
    <div className="state-row" key={name}><div><strong>{name}</strong><small>{detail}</small></div>
      <span className="status">{status}</span></div>)}</div>;
}

function App() {
  const [page, setPage] = useState<Page>(currentPage);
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
      <div className="sidebar-footer">本机开发预览</div>
    </aside>
    <div className="body">
      <header className="topbar"><span>工作台 <span className="divider">/</span> {title}</span><span className="status">Core 未连接</span></header>
      <main>
        <div className="page-title"><h1>{page === 'home' ? '运行总览' : title}</h1>
          {page === 'home' && <p>查看本机基础服务与工作台状态。</p>}</div>
        {page === 'home' && <>
          <section className="callout" aria-labelledby="offline-heading">
            <div className="offline-icon" aria-hidden="true">◌</div>
            <div><h2 id="offline-heading">等待连接 Core</h2><p>当前是独立前端预览。服务由 Windows 桌面宿主管理。</p></div>
            <button className="button" onClick={() => select('logs')}>查看诊断 →</button>
          </section>
          <div className="row-head"><h2>本机服务</h2><button className="link-button" onClick={() => select('runtime')}>运行状态 →</button></div>
          <Runtime />
          <section className="quick-links" aria-label="常用操作">
            <button onClick={() => select('settings')}><strong>工作台设置</strong><small>管理本地显示偏好</small></button>
            <button onClick={() => select('about')}><strong>关于与许可</strong><small>查看版本与第三方声明</small></button>
          </section>
        </>}
        {page === 'runtime' && <Runtime />}
        {page === 'settings' && <section className="panel"><h2>显示偏好</h2>
          <label className="setting"><span><strong>紧凑布局</strong><small>仅保存到本地预览窗口</small></span>
            <input type="checkbox" checked={compact} onChange={event => {
              const enabled = event.currentTarget.checked;
              localStorage.setItem('prts-ui-density', enabled ? 'compact' : 'comfortable');
              setCompact(enabled);
            }} /></label></section>}
        {page === 'logs' && <section className="panel"><h2>诊断事件</h2><p>Core 未连接，暂无可读取的服务日志。</p></section>}
        {page === 'about' && <section className="panel"><h2>PRTS Copilot 0.1.0</h2><p>非官方《明日方舟》卫戍协议辅助工作台。</p>
          <dl><dt>React / ReactDOM 19.2.6</dt><dd>MIT</dd><dt>Tauri JS API 2.12.5</dt><dd>MIT 或 Apache-2.0</dd>
            <dt>构建工具</dt><dd>TypeScript 6.0.3、Vite 8.3.7、Rolldown 1.2.18</dd></dl></section>}
      </main>
    </div>
  </div>;
}

const root = document.getElementById('root');
if (!root) throw new Error('缺少工作台根节点');
createRoot(root).render(<App />);
