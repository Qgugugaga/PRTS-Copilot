import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { invoke } from '@tauri-apps/api/core';

const kinds = {
  operator: '干员', skill: '技能', module: '模组', weapon: '武器',
  strategy: '策略', map: '地图', enemy: '敌人',
};
type Kind = keyof typeof kinds;
type Version = { version: string; label: string; kind: 'reference' | 'curated' | 'synthetic' };
type Listing = { active: string; versions: Version[]; profiles: { profile_id: string; version: string }[] };
type Entry = { id: string; kind: Kind; name: string; tier: number | null; profession: string | null };
type Source = { title: string; version: string; rights: string; basis: string; url?: string };
type Search = {
  entries: Entry[]; total: number; page_size: number; counts: Record<Kind, number>;
  facets: { tiers: number[]; professions: string[]; bonds: string[]; traits: string[] };
};
type Detail = {
  entry: Entry & { bonds: string[]; traits: string[]; description: string | null; official_id: { namespace: string; value: string } | null };
  source: Source; official_source: Source | null;
  related: Entry[]; related_count: number; page_size: number;
  options: Partial<Record<'skill' | 'module', Entry[]>>;
};
export type Ownership = 'unknown' | 'owned' | 'not_owned';
const ownershipLabels: Record<Ownership, string> = { unknown: '未知', owned: '持有', not_owned: '未持有' };
const versionLabels = { reference: '公告引用索引', curated: '本机导入', synthetic: '合成测试数据' };
type Loadout = { skill_id?: string | null; module_id?: string | null };
type Configuration = { ownership?: Ownership; actual?: Loadout; recommended?: Loadout };
type Profile = {
  schema_version: 1; profile_id: string; catalog_version: string;
  operators: Record<string, Configuration>;
  presets: { name: string; operators: Record<string, Loadout> }[];
};
type SavedProfile = { profile: Profile; revision: number };
type ProfilePayload = Omit<Profile, 'operators'> & { operators: (Configuration & { operator_id: string })[] };
type Counts = Record<'added' | 'changed' | 'removed', { count: number; items: string[] }>;
type Preview = { revision: number; operators: Counts; presets: Counts };

const messages: Record<string, string> = {
  REVISION_CONFLICT: '数据已发生变化。请重新读取并确认。',
  VERSION_CONFLICT: '该版本号已绑定其他内容，请使用新的版本号。',
  PROFILE_VERSION_CONFLICT: '该配置档绑定了另一个数据版本。',
  DATA_NOT_FOUND: '未找到所选数据版本或条目。',
  DATA_TOO_LARGE: '文件超过当前大小上限。',
  INVALID_DATA: '文件结构、版本、来源或引用无效。',
  INVALID_LOADOUT: '干员、技能、模组或持有状态与该数据版本不符。',
  SERVICE_UNAVAILABLE: '本机数据服务暂不可用，请重试。',
  EXPORT_FAILED: '未能写入项目的导出目录。',
};

function message(error: unknown) {
  return (typeof error === 'string' && messages[error]) || '未能完成操作，请核对所选文件或本机数据服务。';
}

const MAX_CATALOG_BYTES = 2 * 1024 * 1024;
const MAX_STATION_ENVELOPE_BYTES = 64;
const MAX_STATION_REQUEST_BYTES = MAX_CATALOG_BYTES + MAX_STATION_ENVELOPE_BYTES;

async function station<T>(action: string, inputs: Record<string, unknown> = {}) {
  const payload = JSON.stringify({ action, ...inputs });
  if (new TextEncoder().encode(payload).length > MAX_STATION_REQUEST_BYTES) throw 'DATA_TOO_LARGE';
  return JSON.parse(await invoke<string>('data_station', { payload })) as T;
}

async function readJson(file: File, maxBytes: number): Promise<unknown> {
  if (file.size > maxBytes) throw 'DATA_TOO_LARGE';
  return JSON.parse((await file.text()).replace(/^\uFEFF/, ''));
}

function encodeProfile(profile: Profile): ProfilePayload {
  return { ...profile, operators: Object.entries(profile.operators).map(([operator_id, row]) => ({ ...row, operator_id })) };
}

function decodeProfile(profile: ProfilePayload): Profile {
  return { ...profile, operators: Object.fromEntries(profile.operators.map(({ operator_id, ...row }) => [operator_id, row])) };
}

function useStation<T>(load: (() => Promise<T>) | null, inputs: readonly unknown[], delay = 0) {
  const [result, setResult] = useState<{ value?: T; error?: string }>({});
  useEffect(() => {
    let live = true;
    setResult({});
    const timer = window.setTimeout(() => {
      load?.().then(value => { if (live) setResult({ value }); },
        error => { if (live) setResult({ error: message(error) }); });
    }, delay);
    return () => { live = false; window.clearTimeout(timer); };
    // Each request depends on the fields its caller supplies.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, inputs);
  return result;
}

function Pager({ page, size, total, onPage }: { page: number; size: number; total: number; onPage: (page: number) => void }) {
  return total <= size ? null : <div className="station-pager">
    <button type="button" onClick={() => onPage(page - 1)} disabled={page === 0}>上一页</button>
    <span>第 {page + 1} / {Math.ceil(total / size)} 页</span>
    <button type="button" onClick={() => onPage(page + 1)} disabled={(page + 1) * size >= total}>下一页</button>
  </div>;
}

function SourceCard({ source }: { source: Source }) {
  return <div className="station-source">
    <strong>{source.title}</strong><small>{source.version}</small><p>{source.basis}</p>
    {source.url && <input aria-label="来源链接（可复制）" readOnly value={source.url} onFocus={event => event.target.select()} />}
  </div>;
}

function EntryDetails({ detail, onLink, relatedPage, setRelatedPage }: {
  detail: Detail; onLink: (entry: Entry) => void; relatedPage: number; setRelatedPage: (page: number) => void;
}) {
  const { entry, source } = detail;
  return <article className="panel detail-panel" aria-label="条目详情">
    <p className="eyebrow">{kinds[entry.kind]}</p>
    <h2>{entry.name}</h2>
    {entry.kind === 'operator' && <dl className="station-facts">
      <div><dt>等阶</dt><dd>{entry.tier ?? '未知'}</dd></div>
      <div><dt>职业</dt><dd>{entry.profession || '未知'}</dd></div>
      <div><dt>盟约</dt><dd>{entry.bonds.join('、') || '未知'}</dd></div>
      <div><dt>特质</dt><dd>{entry.traits.join('、') || '未知'}</dd></div>
    </dl>}
    {entry.description && <p>{entry.description}</p>}
    <dl className="station-facts">
      <div><dt>本地 ID</dt><dd>{entry.id}</dd></div>
      <div><dt>正式 ID</dt><dd>{entry.official_id ? `${entry.official_id.namespace} / ${entry.official_id.value}` : '未知'}</dd></div>
    </dl>
    <h3>资料来源</h3><SourceCard source={source} />
    {detail.official_source && detail.official_source.title !== source.title && <>
      <h3>正式 ID 来源</h3><SourceCard source={detail.official_source} />
    </>}
    <h3>关联条目</h3>
    {detail.related.length ? <ul className="station-relationships">{detail.related.map(item =>
      <li key={item.id}><button type="button" onClick={() => onLink(item)}>{item.name}<small>{kinds[item.kind]}</small></button></li>)}</ul>
      : <p>该版本暂无关联。</p>}
    <Pager page={relatedPage} size={detail.page_size} total={detail.related_count} onPage={setRelatedPage} />
  </article>;
}

function CatalogView({ listing, refresh }: { listing: Listing; refresh: () => void }) {
  const [selectedVersion, setSelectedVersion] = useState('');
  const version = selectedVersion || listing.active;
  const selected = listing.versions.find(item => item.version === version);
  const [kind, setKind] = useState<Kind>('operator');
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState({ tier: '', profession: '', bond: '', trait: '' });
  const [page, setPage] = useState(0);
  const [entry, setEntry] = useState('');
  const [relatedPage, setRelatedPage] = useState(0);
  const [operation, setOperation] = useState('');
  const [notice, setNotice] = useState('');
  const [catalogFile, setCatalogFile] = useState<File | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const search = useStation<Search>(version ? () => station('catalog_search', {
    version, kind, query, page, tier: filter.tier ? Number(filter.tier) : null,
    profession: filter.profession.trim() || null, bond: filter.bond.trim() || null, trait: filter.trait.trim() || null,
  }) : null, [version, kind, query, page, filter], 140);
  const details = useStation<Detail>(entry && version ?
    () => station('catalog_detail', { version, entry_id: entry, page: relatedPage }) : null, [version, entry, relatedPage]);

  function selectEntry(item: Entry) {
    setEntry(item.id);
    setRelatedPage(0);
  }

  function updateFilter(name: keyof typeof filter, value: string) {
    setFilter(current => ({ ...current, [name]: value }));
    setPage(0);
  }

  async function importCatalog() {
    if (!catalogFile || !confirmed || operation) return;
    setOperation('import');
    setNotice('');
    try {
      const catalog = await readJson(catalogFile, MAX_CATALOG_BYTES);
      const result = await station<{ version: string; count: number }>('catalog_import', { catalog });
      setSelectedVersion(result.version);
      setPage(0);
      setEntry('');
      setNotice(`已登记 ${result.count} 条记录，可以浏览新版本或设为活动版本。`);
      setCatalogFile(null);
      setConfirmed(false);
      refresh();
    } catch (error) {
      setNotice(message(error));
    } finally {
      setOperation('');
    }
  }

  async function activate() {
    if (!version || version === listing.active || operation) return;
    setOperation('activate');
    setNotice('');
    try {
      await station('catalog_switch', { version, expected: listing.active });
      setNotice('活动版本已切换，旧版本及已有配置档均可继续读取。');
      refresh();
    } catch (error) {
      setNotice(message(error));
      refresh();
    } finally {
      setOperation('');
    }
  }

  return <div className="station">
    <section className="panel station-toolbar" aria-label="赛季和版本">
      <div><p className="eyebrow">卫戍协议</p><h2>规程 · 序列Ⅰ</h2>
        <p>{selected ? versionLabels[selected.kind] : '尚未导入版本'}{selected?.kind === 'reference' && ' · 覆盖不完整'}</p>
        {selected && <p className="station-count">版本 {selected.version}</p>}</div>
      <label>数据版本<select value={version} disabled={!!operation} onChange={event => {
        setSelectedVersion(event.target.value); setPage(0); setEntry(''); setFilter({ tier: '', profession: '', bond: '', trait: '' });
      }}>{listing.versions.map(item => <option key={item.version} value={item.version}>
        {item.label}{item.version === listing.active ? '（活动）' : ''} · {item.version}</option>)}</select></label>
      <button type="button" className="station-button" disabled={!!operation || !version || version === listing.active}
        onClick={() => void activate()}>设为活动版本</button>
      <details className="station-import">
        <summary>导入赛季 JSON</summary>
        <label>选择数据包<input type="file" accept=".json,application/json" disabled={!!operation} onChange={event => {
          const file = event.currentTarget.files?.[0] ?? null;
          event.currentTarget.value = '';
          setCatalogFile(file);
          setConfirmed(false);
        }} /></label>
        {catalogFile && <p className="station-count" role="status">待导入 {catalogFile.name}</p>}
        <label className="station-check"><input type="checkbox" checked={confirmed} disabled={!!operation}
          onChange={event => setConfirmed(event.target.checked)} />我确认有权将所选数据包导入本机</label>
        <button type="button" className="station-button" disabled={!!operation || !catalogFile || !confirmed}
          onClick={() => void importCatalog()}>验证并导入</button>
      </details>
    </section>
    {notice && <p className="station-notice" role="status">{notice}</p>}
    <div className="station-tabs" aria-label="条目类型">
      {(Object.keys(kinds) as Kind[]).map(type => <button type="button" key={type} aria-pressed={type === kind}
        onClick={() => {
          setKind(type); setPage(0); setEntry(''); setFilter({ tier: '', profession: '', bond: '', trait: '' });
        }}>{kinds[type]} <small>{search.value?.counts[type] ?? ''}</small></button>)}
    </div>
    <div className="station-grid">
      <section className="panel station-results" aria-label="图鉴结果">
        <label>名称或本地 ID<input type="search" maxLength={80} value={query} placeholder="搜索条目"
          onChange={event => { setQuery(event.target.value); setPage(0); }} /></label>
        {kind === 'operator' && <div className="station-filters">
          <label>等阶<select value={filter.tier} onChange={event => updateFilter('tier', event.target.value)}>
            <option value="">全部</option>{Array.from({ length: 9 }, (_, index) =>
              <option key={index + 1}>{index + 1}</option>)}
          </select></label>
          {([
            ['profession', '职业', search.value?.facets.professions], ['bond', '盟约', search.value?.facets.bonds],
            ['trait', '特质', search.value?.facets.traits],
          ] as const).map(([key, label, options]) => <label key={key}>{label}
            <input list={`facet-${key}`} placeholder="全部" maxLength={80} value={filter[key]}
              onChange={event => updateFilter(key, event.target.value)} />
            <datalist id={`facet-${key}`}>{options?.map(value => <option key={value} value={value} />)}</datalist>
          </label>)}
        </div>}
        {search.error && <p role="alert">{search.error}</p>}
        {search.value && <>
          <p className="station-count" role="status">{search.value.total} 条结果</p>
          <ul className="station-entries">
            {search.value.entries.map(item => <li key={item.id}><button type="button" aria-pressed={entry === item.id}
              onClick={() => selectEntry(item)}><span className="entry-icon" aria-hidden="true">{kinds[item.kind].slice(0, 1)}</span>
              <span><strong>{item.name}</strong><small>{item.profession || kinds[item.kind]}{item.tier ? ` · 等阶 ${item.tier}` : ''}</small></span>
            </button></li>)}
          </ul>
          {!search.value.total && <p className="station-empty">{String(query).trim() || Object.values(filter).some(Boolean)
            ? '当前筛选没有匹配条目。' : '该版本暂无此类条目。'}</p>}
          <Pager page={page} size={search.value.page_size} total={search.value.total} onPage={setPage} />
        </>}
      </section>
      {details.value ? <EntryDetails detail={details.value} onLink={selectEntry} relatedPage={relatedPage} setRelatedPage={setRelatedPage} />
        : <section className="panel detail-panel station-empty"><p>{details.error || (entry ? '正在读取条目…' : '选择条目查看详情、来源和关联。')}</p></section>}
    </div>
  </div>;
}

function ExportProfile({ profile }: { profile: Profile }) {
  const [shown, setShown] = useState(false);
  const [pending, setPending] = useState(false);
  const [result, setResult] = useState('');
  const json = JSON.stringify(encodeProfile(profile), null, 2);
  async function download() {
    setPending(true); setResult('');
    try {
      const path = await invoke<string>('export_profile', { profileId: profile.profile_id, catalogVersion: profile.catalog_version });
      setResult(`已保存到项目目录下的 ${path}`);
    } catch (error) {
      setResult(message(error));
    } finally {
      setPending(false);
    }
  }
  return <div className="profile-export">
    <button type="button" className="station-button" onClick={() => setShown(!shown)}>{shown ? '收起 JSON' : '导出 JSON'}</button>
    {shown && <><textarea aria-label="配置档 JSON" rows={5} readOnly value={json} onFocus={event => event.target.select()} />
      <button type="button" className="station-button" disabled={pending} onClick={() => void download()}>保存 JSON 文件</button></>}
    {result && <p role="status">{result}</p>}
  </div>;
}

function OwnershipControl({ value, setValue, label }: { value: Ownership; setValue: (value: Ownership) => void; label: string }) {
  return <label>{label}<select value={value} onChange={event => setValue(event.target.value as Ownership)}>
    {(Object.keys(ownershipLabels) as Ownership[]).map(value => <option key={value} value={value}>{ownershipLabels[value]}</option>)}
  </select></label>;
}

function LoadoutFields({ label, value, disabled, options, change }: {
  label: string; value: Loadout; disabled?: boolean; options: Detail['options']; change: (value: Loadout) => void;
}) {
  return <fieldset className="loadout" disabled={disabled}><legend>{label}</legend>
    {([['skill_id', 'skill'], ['module_id', 'module']] as const).map(([field, type]) =>
      <label key={field}>{kinds[type]}<select value={value[field] ?? ''} onChange={event =>
        change({ ...value, [field]: event.target.value || null })}>
        <option value="">未知 / 未设置</option>
        {options[type]?.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select></label>)}
  </fieldset>;
}

function ChangeCounts({ title, counts }: { title: string; counts: Counts }) {
  return <div><strong>{title}</strong><ul>{([['added', '新增'], ['changed', '修改'], ['removed', '移除']] as const).map(
    ([kind, label]) => <li key={kind}>{label} {counts[kind].count}
      {counts[kind].items.length > 0 && ` · ${counts[kind].items.join('、')}`}
      {counts[kind].count > counts[kind].items.length && '…'}</li>)}</ul></div>;
}

function ProfileEditor({ initial, kind, onSaved, onExit }: {
  initial: SavedProfile; kind?: Version['kind']; onSaved: () => void; onExit: () => void;
}) {
  const [saved, setSaved] = useState(initial);
  const [draft, setDraft] = useState(initial.profile);
  const [selectedEntry, setSelectedEntry] = useState('');
  const [checked, setChecked] = useState<string[]>([]);
  const [batch, setBatch] = useState<Ownership>('unknown');
  const [filter, setFilter] = useState<Ownership | ''>('');
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(0);
  const [presetName, setPresetName] = useState('');
  const [preview, setPreview] = useState<{ profile: Profile; changes: Preview }>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const version = draft.catalog_version;
  const changed = JSON.stringify(draft) !== JSON.stringify(saved.profile);
  const selected = draft.operators[selectedEntry] ?? {};
  const ownership = useMemo(() => filter ? Object.fromEntries(Object.entries(draft.operators)
    .map(([id, row]) => [id, row.ownership ?? 'unknown'])) : null, [draft.operators, filter]);
  const search = useStation<Search>(() => station('catalog_search', { version, kind: 'operator', query, page,
    ownership: filter || null, ownership_by_id: ownership ?? {},
  }), [version, query, page, filter, ownership], 140);
  const detail = useStation<Detail>(selectedEntry ? () => station('catalog_detail', { version, entry_id: selectedEntry }) : null,
    [version, selectedEntry]);
  const entries = search.value?.entries ?? [];

  function changeOperator(id: string, next: Configuration) {
    setDraft(value => ({ ...value, operators: { ...value.operators, [id]: next } }));
  }

  function withOwnership(config: Configuration, ownership: Ownership): Configuration {
    return { ...config, ownership, actual: ownership === 'owned' ? config.actual : {} };
  }

  function applyBatch() {
    const operators = { ...draft.operators };
    for (const id of checked) operators[id] = withOwnership(operators[id] ?? {}, batch);
    setDraft({ ...draft, operators });
    setNotice(`已更新 ${checked.length} 条草稿，保存后生效。`);
    setChecked([]);
  }

  async function save(profile: Profile, revision: number) {
    setBusy(true);
    setNotice('');
    try {
      const result = await station<{ revision: number }>('profile_save', { profile: encodeProfile(profile), revision });
      setSaved({ profile, revision: result.revision });
      setDraft(profile);
      setPreview(undefined);
      setChecked([]);
      setNotice(`已保存 · 修订 ${result.revision}`);
      onSaved();
    } catch (error) {
      setNotice(message(error));
    } finally {
      setBusy(false);
    }
  }

  async function previewFile(file: File) {
    setBusy(true);
    setPreview(undefined);
    setNotice('');
    try {
      const profile = await readJson(file, 256 * 1024) as ProfilePayload;
      if (profile?.profile_id !== draft.profile_id || profile.catalog_version !== version) throw 'PROFILE_VERSION_CONFLICT';
      const changes = await station<Preview>('profile_preview', { profile });
      setPreview({ profile: decodeProfile(profile), changes });
    } catch (error) {
      setNotice(message(error));
    } finally {
      setBusy(false);
    }
  }

  function addPreset() {
    const name = presetName.trim();
    if (!name || draft.presets.length >= 16) return;
    if (draft.presets.some(item => item.name.toLocaleLowerCase() === name.toLocaleLowerCase())) {
      setNotice('已有同名预设。'); return;
    }
    const operators = Object.fromEntries(checked.map(id => [id, draft.operators[id]?.recommended ?? {}]));
    setDraft({ ...draft, presets: [...draft.presets, { name, operators }] });
    setPresetName('');
  }

  const blocked = busy || !!preview;
  return <div className="station">
    <section className="panel station-toolbar" aria-label="配置档操作">
      <div><h2>{draft.profile_id}</h2><p>{version} · {changed ? '有未保存编辑' : `修订 ${saved.revision}`}</p>
        {kind && <p>{versionLabels[kind]}</p>}</div>
      <button type="button" className="station-button" disabled={busy || changed || !!preview} onClick={onExit}>切换配置档</button>
      {changed && <button type="button" className="station-button" disabled={blocked} onClick={() => {
        setDraft(saved.profile); setChecked([]); setNotice('已放弃草稿。');
      }}>放弃草稿</button>}
      <button type="button" className="station-button primary" disabled={!changed || blocked}
        onClick={() => void save(draft, saved.revision)}>保存配置</button>
      <details className="station-import"><summary>导入和导出 JSON</summary>
        <label>导入相同配置档 ID 与数据版本的 JSON<input type="file" accept=".json,application/json" disabled={blocked || changed}
          onChange={event => {
            const file = event.target.files?.[0]; event.target.value = '';
            if (file) void previewFile(file);
          }} /></label>
        <ExportProfile profile={saved.profile} />
      </details>
    </section>
    {notice && <p className="station-notice" role="status">{notice}</p>}
    {preview && <section className="panel station-conflicts" aria-label="导入冲突预览">
      <h2>导入冲突预览</h2>
      <p>确认后替换此配置档，移除项也会生效。基准修订 {preview.changes.revision}。</p>
      <ChangeCounts title="干员" counts={preview.changes.operators} /><ChangeCounts title="预设" counts={preview.changes.presets} />
      <button type="button" className="station-button" disabled={busy} onClick={() => setPreview(undefined)}>取消导入</button>
      <button type="button" className="station-button primary" disabled={busy}
        onClick={() => void save(preview.profile, preview.changes.revision)}>确认导入</button>
    </section>}
    <div className="station-grid">
      <section className="panel station-results" aria-label="个人干员列表">
        <label>名称或本地 ID<input type="search" maxLength={80} value={query}
          onChange={event => { setQuery(event.target.value); setPage(0); }} placeholder="搜索干员" /></label>
        <label>持有状态<select value={filter} onChange={event => {
          setFilter(event.target.value as Ownership | ''); setPage(0);
        }}>
          <option value="">全部</option>{(Object.keys(ownershipLabels) as Ownership[]).map(value =>
            <option key={value} value={value}>{ownershipLabels[value]}</option>)}</select></label>
        {search.error && <p role="alert">{search.error}</p>}
        <ul className="station-entries profile-entries">
          {entries.map(item => <li key={item.id}>
            <input type="checkbox" aria-label={`批选 ${item.name}`} checked={checked.includes(item.id)} disabled={blocked}
              onChange={event => setChecked(previous => event.target.checked ?
                [...previous, item.id] : previous.filter(id => id !== item.id))} />
            <button type="button" aria-pressed={selectedEntry === item.id} onClick={() => setSelectedEntry(item.id)}>
              <strong>{item.name}</strong><small>{ownershipLabels[draft.operators[item.id]?.ownership ?? 'unknown']}</small>
            </button>
          </li>)}
        </ul>
        {!entries.length && search.value && <p className="station-empty">本页没有匹配干员。</p>}
        {search.value && <Pager page={page} size={search.value.page_size} total={search.value.total} onPage={setPage} />}
        <fieldset className="loadout" disabled={!checked.length || blocked}><legend>批量编辑 · {checked.length} 项</legend>
          <OwnershipControl value={batch} setValue={setBatch} label="批量持有状态" />
          <small>设为未知或未持有会清除对应实际配置。</small>
          <button type="button" className="station-button" onClick={applyBatch}>应用到所选</button>
        </fieldset>
      </section>
      <section className="panel detail-panel" aria-label="干员配置">
        {detail.error && <p role="alert">{detail.error}</p>}
        {detail.value?.entry.id === selectedEntry && detail.value ? <>
          <h2>{detail.value.entry.name}</h2>
          <fieldset className="loadout" disabled={blocked}><legend>持有情况</legend>
            <OwnershipControl value={selected.ownership ?? 'unknown'} label="持有状态" setValue={value =>
              changeOperator(selectedEntry, withOwnership(selected, value))} />
            <small>设为未知或未持有会清除实际配置。</small>
          </fieldset>
          <LoadoutFields label="实际配置" value={selected.actual ?? {}} options={detail.value.options}
            disabled={blocked || selected.ownership !== 'owned'} change={value => changeOperator(selectedEntry, { ...selected, actual: value })} />
          <LoadoutFields label="推荐配置" value={selected.recommended ?? {}} options={detail.value.options}
            disabled={blocked} change={value => changeOperator(selectedEntry, { ...selected, recommended: value })} />
        </> : <p className="station-empty">选择干员编辑持有状态、实际配置和推荐配置。</p>}
        <fieldset className="loadout" disabled={blocked}><legend>预设</legend>
          <label>预设名称<input maxLength={80} value={presetName} onChange={event => setPresetName(event.target.value)} /></label>
          <button type="button" className="station-button" disabled={!checked.length || !presetName.trim() || draft.presets.length >= 16}
            onClick={addPreset}>保存所选干员的推荐配置为预设</button>
          {draft.presets.map(preset => <div key={preset.name} className="preset-line">
            <strong>{preset.name} <small>· {Object.keys(preset.operators).length} 名</small></strong>
            <button type="button" className="link-button" onClick={() => {
              const operators = { ...draft.operators };
              for (const [id, recommended] of Object.entries(preset.operators)) {
                operators[id] = { ...operators[id], recommended };
              }
              setDraft({ ...draft, operators });
            }}>应用推荐</button>
            <button type="button" className="link-button" onClick={() => setDraft({
              ...draft, presets: draft.presets.filter(item => item.name !== preset.name),
            })}>移除预设</button>
          </div>)}
        </fieldset>
      </section>
    </div>
  </div>;
}

function ProfileView({ listing, refresh }: { listing: Listing; refresh: () => void }) {
  const [id, setId] = useState('local-default');
  const [version, setVersion] = useState('');
  const [opened, setOpened] = useState<SavedProfile>();
  const [waiting, setWaiting] = useState(false);
  const [error, setError] = useState('');
  const existing = listing.profiles.find(item => item.profile_id === id);
  const chosenVersion = existing?.version ?? (version || listing.active);
  async function openProfile() {
    setWaiting(true); setError('');
    try {
      const result = await station<{ profile: ProfilePayload; revision: number }>('profile_read',
        { profile_id: id, catalog_version: chosenVersion });
      setOpened({ ...result, profile: decodeProfile(result.profile) });
    } catch (failure) {
      setError(message(failure));
    } finally {
      setWaiting(false);
    }
  }
  if (opened) return <ProfileEditor initial={opened} onExit={() => setOpened(undefined)} onSaved={refresh}
    kind={listing.versions.find(item => item.version === opened.profile.catalog_version)?.kind} />;
  return <section className="panel station profile-picker" aria-label="选择配置档">
    <h2>选择配置档</h2>
    <p>新配置档绑定所选数据版本，可同时保留不同版本的配置。</p>
    <label>配置档 ID<input maxLength={64} list="profile-names" value={id} onChange={event => setId(event.target.value)} />
      <datalist id="profile-names">{listing.profiles.map(item => <option key={item.profile_id} value={item.profile_id} />)}</datalist>
    </label>
    <label>绑定数据版本<select value={chosenVersion} disabled={!!existing || waiting}
      onChange={event => setVersion(event.target.value)}>{listing.versions.map(item =>
        <option value={item.version} key={item.version}>{item.label} · {item.version} · {versionLabels[item.kind]}</option>)}</select></label>
    <button type="button" className="station-button primary" onClick={() => void openProfile()}
      disabled={waiting || !/^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$/.test(id) || !chosenVersion}>打开配置档</button>
    {error && <p role="alert">{error}</p>}
  </section>;
}

export function Station({ page, active, ready }: { page: 'catalog' | 'profile'; active: boolean; ready: boolean }) {
  const [listing, setListing] = useState<Listing>();
  const [failure, setFailure] = useState('');
  const [reload, setReload] = useState(0);
  const refresh = () => setReload(value => value + 1);
  useEffect(() => {
    if (!ready || !active) return;
    let live = true;
    station<Listing>('catalog_list').then(result => {
      if (live) { setListing(result); setFailure(''); }
    }, error => { if (live) setFailure(message(error)); });
    return () => { live = false; };
  }, [ready, active, reload]);
  let content: ReactNode;
  if (listing) content = page === 'catalog' ? <CatalogView listing={listing} refresh={refresh} />
    : <ProfileView listing={listing} refresh={refresh} />;
  return <div hidden={!active}>
    {!ready && <section className="panel"><p role="status">本机数据服务尚未就绪。</p></section>}
    {ready && failure && <p role="alert">{failure} <button className="link-button" onClick={refresh}>重试</button></p>}
    {ready && !listing && !failure && <p role="status">正在读取赛季版本…</p>}
    <div hidden={!ready}>{content}</div>
  </div>;
}
