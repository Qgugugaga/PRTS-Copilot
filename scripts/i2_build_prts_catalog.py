"""Build an independent local CC BY-NC-SA 4.0 I2 catalog package from cached PRTS S1 pages.

Software source code remains cleanly separated from CC BY-NC-SA 4.0 data outputs
written under data/i2/. No game prose descriptions, audio, or images are copied.
"""
import argparse
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
import sys
from typing import Annotated, Literal
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'services/core'))

from pydantic import Field  # noqa: E402
from i2_models import Catalog, Id, Name, Record, Source  # noqa: E402

ROMAN_TIER = {'Ⅰ': 1, 'Ⅱ': 2, 'Ⅲ': 3, 'Ⅳ': 4, 'Ⅴ': 5, 'Ⅵ': 6}
KIND_PREFIX = {'operator': 'op', 'skill': 'sk', 'module': 'mo',
               'weapon': 'wp', 'strategy': 'st', 'map': 'mp', 'enemy': 'en'}
OPTION_KINDS = {'skill', 'module'}
TRAIT_TAGS = ('持续叠加', '单次叠加', '整备能力', '作战能力', '特异化')
CC_NOTICE = (
    'CC BY-NC-SA 4.0 (https://creativecommons.org/licenses/by-nc-sa/4.0/)；'
    '署名：PRTS Wiki 对应页面贡献者；改编说明：仅提取独立整理的事实名称、等阶、职业、'
    '盟约、分类及关联索引，未复制游戏原文描述、数值全文、音频与图像。'
)
PAGE_URLS = {
    'operators': 'https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B/PRTS%E7%9B%9F%E7%BA%A6%E8%AE%B0%E5%BD%95/%E5%B9%B2%E5%91%98%E6%95%B0%E6%8D%AE%E5%BA%93',
    'equipment': 'https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B/PRTS%E7%9B%9F%E7%BA%A6%E8%AE%B0%E5%BD%95/%E8%A3%85%E5%A4%87%E6%95%B0%E6%8D%AE%E5%BA%93',
    'strategies': 'https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B/PRTS%E7%9B%9F%E7%BA%A6%E8%AE%B0%E5%BD%95/%E7%AD%96%E7%95%A5%E6%8A%A5%E5%91%8A',
    'battlefields': 'https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B/%E6%88%98%E5%9C%BA%E4%B8%80%E8%A7%88',
    'enemies': 'https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B/PRTS%E7%9B%9F%E7%BA%A6%E8%AE%B0%E5%BD%95/%E6%95%8C%E6%96%B9%E8%B5%84%E6%96%99',
    'main': 'https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B',
    'bonds': 'https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B/PRTS%E7%9B%9F%E7%BA%A6%E8%AE%B0%E5%BD%95/%E7%9B%9F%E7%BA%A6%E6%8A%A5%E5%91%8A',
}


def strip_tags(fragment: str) -> str:
    return unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', fragment))).strip()


class IdentityRegistry:
    """CR-I2-001 version-traceable project identity map preserving legacy keys and aliases."""

    def __init__(self, records: list[dict] | None = None):
        self.records: list[dict] = list(records or [])
        self._by_id: dict[str, dict] = {}
        self._by_key: dict[tuple[str, str, str], dict] = {}
        for rec in self.records:
            pid = rec['project_id']
            if pid in self._by_id:
                raise ValueError(f'Duplicate project_id in registry: {pid}')
            self._by_id[pid] = rec
            for alias in [rec['canonical_name'], *rec.get('aliases', [])]:
                key = (rec['kind'], rec['variant'], alias)
                if key in self._by_key and self._by_key[key]['project_id'] != pid:
                    raise ValueError(f'Conflicting registry mapping for {key}')
                self._by_key[key] = rec

    @classmethod
    def load(cls, path: Path) -> 'IdentityRegistry':
        if not path.is_file():
            return cls([])
        data = json.loads(path.read_text(encoding='utf-8'))
        return cls(data.get('records', []))

    def encode(self) -> bytes:
        payload = {
            'schema_version': 1,
            'namespace': 'prts-copilot',
            'records': sorted(self.records, key=lambda r: (r['kind'], r['variant'], r['project_id'])),
        }
        return (json.dumps(payload, ensure_ascii=False, indent=2) + '\n').encode('utf-8')

    def resolve(self, kind: str, name: str, source_id: str, version: str,
                variant: str = 'standard-series-i', legacy_id: str | None = None, *,
                operator_id: Id | None = None, option_code: Id | None = None) -> str:
        if kind in OPTION_KINDS:
            owner = self._by_id.get(operator_id)
            if (owner is None or owner['kind'] != 'operator' or option_code is None
                    or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}', option_code)
                    or legacy_id is not None):
                raise ValueError('Option identity requires an operator and stable option code')
            variant = f'{variant}:{operator_id}:{option_code.lower()}'
            # Keep the IDs already issued in report 0005, independent of translated labels.
            digest = sha256(variant.encode('utf-8')).hexdigest()[:20]
            candidate_id = f'prts-{KIND_PREFIX[kind]}-{digest}'
            bound = self._by_id.get(candidate_id)
            if bound and (bound['kind'], bound['variant']) != (kind, variant):
                raise ValueError('Conflicting option ID')
            alias = self._by_key.get((kind, variant, name))
            if alias and alias['project_id'] != candidate_id:
                raise ValueError('Conflicting option alias')
            legacy_id = candidate_id if bound else None
        elif operator_id is not None or option_code is not None:
            raise ValueError('Option identity fields apply only to skills and modules')

        existing = self._by_key.get((kind, variant, name))
        if existing is None and legacy_id and legacy_id in self._by_id:
            candidate = self._by_id[legacy_id]
            if candidate['kind'] != kind or candidate['variant'] != variant:
                raise ValueError(f'Legacy ID {legacy_id} conflicts on kind/variant')
            existing = candidate
        if existing is not None:
            if name != existing['canonical_name'] and name not in existing.setdefault('aliases', []):
                existing['aliases'].append(name)
            self._by_key[(kind, variant, name)] = existing
            existing['last_version'] = version
            existing['source_id'] = source_id
            return existing['project_id']

        if kind not in OPTION_KINDS:
            # Preserve first-batch deterministic key (standard-series-i hashes bare name).
            seed = name if variant == 'standard-series-i' else f'{variant}:{name}'
            digest = sha256(seed.encode('utf-8')).hexdigest()
            prefix = KIND_PREFIX[kind]
            candidate_id = f'prts-{prefix}-{digest[:10]}'
            suffix = 1
            while candidate_id in self._by_id:
                candidate_id = f'prts-{prefix}-{digest[:10]}-{suffix}'
                suffix += 1
        rec = {
            'project_id': candidate_id,
            'namespace': 'prts-copilot',
            'kind': kind,
            'canonical_name': name,
            'variant': variant,
            'aliases': [],
            'legacy_ids': [legacy_id] if legacy_id else [],
            'official_id': None,
            'source_id': source_id,
            'first_version': version,
            'last_version': version,
        }
        self.records.append(rec)
        self._by_id[candidate_id] = rec
        self._by_key[(kind, variant, name)] = rec
        return candidate_id


def page_meta(html: str, page_key: str) -> dict:
    rev = re.search(r'"wgRevisionId":(\d+)', html)
    lastmod = re.search(r'<li id="footer-info-lastmod">[^0-9]*(\d{4})年(\d{1,2})月(\d{1,2})日[^0-9]*(\d{2}:\d{2})', html)
    rev_id = rev.group(1) if rev else 'unknown'
    date_note = (f'{lastmod.group(1)}-{int(lastmod.group(2)):02d}-{int(lastmod.group(3)):02d} {lastmod.group(4)}'
                 if lastmod else '')
    return {
        'id': f'prts-{page_key}',
        'title': f'PRTS Wiki · {page_key}',
        'version': f'oldid-{rev_id}' + (f' ({date_note})' if date_note else ''),
        'rights': 'licensed',
        'basis': CC_NOTICE,
        'url': PAGE_URLS[page_key],
    }


def parse_operators(html: str, registry: IdentityRegistry | None = None, version: str = 'curated') -> list[dict]:
    registry = registry or IdentityRegistry()
    entries = []
    seen = set()
    for tbl in re.findall(r'<table\b[^>]*>.*?</table>', html, re.S):
        rows = re.findall(r'<tr\b[^>]*>.*?</tr>', tbl, re.S)
        if len(rows) < 3:
            continue
        hdr = strip_tags(rows[0])
        tier = next((val for roman, val in ROMAN_TIER.items() if roman in hdr), None)
        if tier is None:
            raise ValueError(f'Missing explicit tier in operator table header: {hdr!r}')
        for row in rows[2:]:
            tds = re.findall(r'<td\b[^>]*>(.*?)</td>', row, re.S)
            if len(tds) < 3:
                continue
            m_name = re.search(r'<a[^>]+title="([^"]+)"', tds[0])
            m_prof = re.search(r'图标_职业_([^.?/]+)\.png', unquote(tds[0]))
            if not m_name:
                continue
            name = unescape(m_name.group(1)).strip()
            if name in seen:
                continue
            seen.add(name)
            bonds = list(dict.fromkeys(re.findall(r'卫戍协议_盟约_([^.?/]+)\.png', unquote(tds[1]))))[:8]
            trait_raw = strip_tags(tds[2])
            traits = [tag for tag in TRAIT_TAGS if tag in trait_raw][:12]
            entries.append({
                'id': registry.resolve('operator', name, 'prts-operators', version),
                'kind': 'operator',
                'name': name[:80],
                'source_id': 'prts-operators',
                'tier': tier,
                'profession': m_prof.group(1).strip() if m_prof else None,
                'bonds': bonds,
                'traits': traits,
            })
    return entries


def parse_equipment(html: str, registry: IdentityRegistry | None = None, version: str = 'curated') -> list[dict]:
    registry = registry or IdentityRegistry()
    entries = []
    seen = set()
    for tbl in re.findall(r'<table\b[^>]*>.*?</table>', html, re.S):
        rows = re.findall(r'<tr\b[^>]*>.*?</tr>', tbl, re.S)
        if len(rows) < 3:
            continue
        hdr = [strip_tags(c) for c in re.findall(r'<t[hd]\b[^>]*>.*?</t[hd]>', rows[0], re.S)]
        if len(hdr) < 2:
            continue
        tier_label = hdr[0].split()[0]
        name = re.sub(r'\s+不会合并为进阶品质$', '', hdr[1]).strip()
        if not name or name in seen:
            continue
        seen.add(name)
        vals = [strip_tags(c) for c in re.findall(r'<t[hd]\b[^>]*>.*?</t[hd]>', rows[2], re.S)]
        price = vals[0].split()[-1] if vals and vals[0] else '?'
        tier_num = next((str(v) for k, v in ROMAN_TIER.items() if k in tier_label), '?')
        entries.append({
            'id': registry.resolve('weapon', name, 'prts-equipment', version),
            'kind': 'weapon',
            'name': name[:80],
            'source_id': 'prts-equipment',
            'description': f'等阶 {tier_num} · 售价 {price}',
        })
    return entries


def parse_strategies(html: str, op_by_name: dict[str, str],
                     registry: IdentityRegistry | None = None, version: str = 'curated') -> list[dict]:
    registry = registry or IdentityRegistry()
    entries = []
    seen = set()
    for tbl in re.findall(r'<table\b[^>]*>.*?</table>', html, re.S):
        rows = re.findall(r'<tr\b[^>]*>.*?</tr>', tbl, re.S)
        if not rows:
            continue
        head = strip_tags(rows[0])
        match = re.match(r'^(.+?)\s+发起\s+【(.+?)】$', head)
        name = (match.group(2) if match else head).strip()
        initiator = match.group(1).strip() if match else ''
        if not name or name in seen:
            continue
        seen.add(name)
        hp_text = strip_tags(rows[1]) if len(rows) > 1 else ''
        m_hp = re.search(r'初始生命值\s*(\d+)', hp_text)
        links = [op_by_name[initiator]] if initiator in op_by_name else []
        facts = []
        if initiator:
            facts.append(f'发起者：{initiator}')
        if m_hp:
            facts.append(f'初始目标生命：{m_hp.group(1)}')
        entries.append({
            'id': registry.resolve('strategy', name, 'prts-strategies', version),
            'kind': 'strategy',
            'name': name[:80],
            'source_id': 'prts-strategies',
            'description': ' · '.join(facts) if facts else None,
            'links': links,
        })
    return entries


def parse_maps(html: str, registry: IdentityRegistry | None = None, version: str = 'curated') -> list[dict]:
    registry = registry or IdentityRegistry()
    entries = []
    seen = set()
    headings = list(re.finditer(r'<h2\b[^>]*>.*?</h2>', html, re.S))
    for idx, match in enumerate(headings):
        title = strip_tags(match.group(0))
        m_code = re.search(r'(#\d+)', title)
        if not m_code:
            continue
        code = m_code.group(1)
        if code in seen:
            continue
        seen.add(code)
        end = headings[idx + 1].start() if idx + 1 < len(headings) else len(html)
        seg = strip_tags(html[match.end():end])
        modes = [m for m in ('入门协议', '极速模拟', '标准模拟', '险境模拟', '绝境模拟', '终极模拟') if m in seg]
        desc = '适用模式索引：' + '、'.join(modes) if modes else '卫戍协议·规程战场索引'
        map_name = f'战场 {code}'
        entries.append({
            'id': registry.resolve('map', map_name, 'prts-battlefields', version,
                                   legacy_id=f'prts-mp-{sha256(code.encode("utf-8")).hexdigest()[:10]}'),
            'kind': 'map',
            'name': map_name,
            'source_id': 'prts-battlefields',
            'description': desc,
        })
    return entries


def parse_enemies(enemies_html: str, main_html: str,
                  registry: IdentityRegistry | None = None, version: str = 'curated') -> list[dict]:
    registry = registry or IdentityRegistry()
    entries = []
    by_name: dict[str, dict] = {}
    tables = re.findall(r'<table\b[^>]*>.*?</table>', enemies_html, re.S)
    if tables:
        for title in re.findall(r'<a[^>]+href="/w/[^"]+"[^>]+title="([^"]+)"', tables[0]):
            name = unescape(title).strip()
            by_name.setdefault(name, {'source_id': 'prts-enemies', 'tags': set()})['tags'].add('领袖')
    if len(tables) > 2:
        for row in re.findall(r'<tr\b[^>]*>.*?</tr>', tables[2], re.S)[2:]:
            tds = re.findall(r'<td\b[^>]*>(.*?)</td>', row, re.S)
            if len(tds) < 2:
                continue
            group_label = strip_tags(tds[0]).split()[-1]
            for title in re.findall(r'<a[^>]+href="/w/[^"]+"[^>]+title="([^"]+)"', tds[1]):
                name = unescape(title).strip()
                item = by_name.setdefault(name, {'source_id': 'prts-enemies', 'tags': set()})
                item['tags'].add(f'特训-{group_label}')

    e_start = main_html.find('ENEMY LIST')
    e_end = main_html.find('更新记录', e_start)
    if e_start != -1 and e_end != -1:
        block = main_html[e_start:e_end]
        for title, code in re.findall(
            r'<div class="enemyicon">.*?<a[^>]+title="([^"]+)"[^>]*>.*?<div class="enemyicon-index"[^>]*>([^<]*)</div>',
            block,
            re.S,
        ):
            name = unescape(title).strip()
            code = code.strip()
            item = by_name.setdefault(name, {'source_id': 'prts-main', 'tags': set()})
            if code:
                item['tags'].add(code)

    for name in sorted(by_name):
        info = by_name[name]
        tags = '、'.join(sorted(info['tags']))
        entries.append({
            'id': registry.resolve('enemy', name, info['source_id'], version),
            'kind': 'enemy',
            'name': name[:80],
            'source_id': info['source_id'],
            'description': f'规程·序列Ⅰ 敌方索引（{tags}）'[:480] if tags else '规程·序列Ⅰ 敌方索引',
        })
    return entries


def verify_bonds_consistency(bonds_html: str, operators: list[dict]) -> None:
    op_by_bond: dict[str, set[str]] = {}
    for op in operators:
        for bond in op.get('bonds', []):
            op_by_bond.setdefault(bond, set()).add(op['name'])
    for tbl in re.findall(r'<table\b[^>]*>.*?</table>', bonds_html, re.S):
        rows = re.findall(r'<tr\b[^>]*>.*?</tr>', tbl, re.S)
        if len(rows) < 4:
            continue
        bond_name = strip_tags(rows[0]).split()[0]
        listed_ops = {unescape(title).strip() for title in re.findall(r'<a[^>]+title="([^"]+)"', rows[3])}
        if op_by_bond.get(bond_name, set()) != listed_ops:
            raise ValueError(f'Bond mismatch between bonds.html and operators.html for {bond_name}')


class LoadoutFact(Record):
    kind: Literal['skill', 'module']
    operator_id: Id
    code: Id
    name: Name
    source_id: Id
    # Curators provide this only after verifying the option for this season.
    selection_source_id: Id | None = None
    initial_inapplicable_source_id: Id | None = None


class LoadoutSupplement(Record):
    season: Literal['standard-series-i']
    sources: Annotated[list[Source], Field(max_length=64)]
    options: Annotated[list[LoadoutFact], Field(max_length=4000)]


def supplement_loadouts(packet: dict, source: LoadoutSupplement, registry: IdentityRegistry) -> None:
    if source.season != packet['season']:
        raise ValueError('Loadout season does not match the package')
    operators = {entry['id']: entry for entry in packet['entries'] if entry['kind'] == 'operator'}
    known_sources = {item['id']: item for item in packet['sources']}
    for item in source.sources:
        if item.id in known_sources:
            raise ValueError(f'Duplicate source {item.id}')
        known_sources[item.id] = item.model_dump(exclude_defaults=True)
        packet['sources'].append(known_sources[item.id])
    seen = {entry['id'] for entry in packet['entries']}
    for fact in source.options:
        if fact.operator_id not in operators:
            raise ValueError(f'Unknown operator {fact.operator_id}')
        if fact.source_id not in known_sources or (fact.selection_source_id is not None and
                (fact.selection_source_id == fact.source_id or fact.selection_source_id not in known_sources)):
            raise ValueError('Option must have an archive source and separate evidence for any selection')
        if fact.initial_inapplicable_source_id is not None and (fact.kind != 'module' or
                fact.initial_inapplicable_source_id not in known_sources):
            raise ValueError('Initial-state inapplicability requires a sourced module rule')
        oid = registry.resolve(fact.kind, fact.name, fact.source_id, packet['version'],
                               operator_id=fact.operator_id, option_code=fact.code)
        if oid in seen:
            raise ValueError(f'Duplicate option identity {oid}')
        seen.add(oid)
        entry = {'id': oid, 'kind': fact.kind, 'name': fact.name, 'source_id': fact.source_id,
                 'links': [fact.operator_id]}
        # Citation-only rows cannot store descriptions under the existing catalog contract.
        if known_sources[fact.source_id]['rights'] != 'citation':
            scope = f'规程可选依据 {fact.selection_source_id}' if fact.selection_source_id else '规程可选性 Unknown'
            entry['description'] = f'基础档案 {fact.code.upper()}。{scope}。'
            if fact.initial_inapplicable_source_id is not None:
                entry['description'] += f'规程初始状态不适用模组。依据 {fact.initial_inapplicable_source_id}。'
        if fact.selection_source_id is not None:
            operators[fact.operator_id].setdefault('links', []).append(oid)
            registry._by_id[oid]['selection_source_id'] = fact.selection_source_id
        else:
            registry._by_id[oid].pop('selection_source_id', None)
        packet['entries'].append(entry)


def cached_packet(cache_dir: Path, registry: IdentityRegistry, version: str) -> dict:
    page_keys = ('operators', 'equipment', 'strategies', 'battlefields', 'enemies', 'main')
    htmls = {key: (cache_dir / f'{key}.html').read_text(encoding='utf-8') for key in page_keys}
    sources = [page_meta(htmls[key], key) for key in page_keys]


    operators = parse_operators(htmls['operators'], registry, version)
    bonds_file = cache_dir / 'bonds.html'
    if bonds_file.is_file():
        verify_bonds_consistency(bonds_file.read_text(encoding='utf-8'), operators)

    op_by_name = {item['name']: item['id'] for item in operators}
    weapons = parse_equipment(htmls['equipment'], registry, version)
    strategies = parse_strategies(htmls['strategies'], op_by_name, registry, version)
    maps = parse_maps(htmls['battlefields'], registry, version)
    enemies = parse_enemies(htmls['enemies'], htmls['main'], registry, version)

    return {
        'schema_version': 1,
        'season': 'standard-series-i',
        'version': version,
        'label': 'PRTS 规程·序列Ⅰ 独立整理包 (CC BY-NC-SA 4.0)',
        'kind': 'curated',
        'sources': sources,
        'entries': operators + weapons + strategies + maps + enemies,
    }


def build_package(cache_dir: Path, out_dir: Path, version: str, identity_map: Path | None = None, *,
                  base_package: Path | None = None, loadouts: Path | None = None,
                  label: str | None = None) -> tuple[Path, Path, dict]:
    map_path = out_dir / 'identity_map.json'
    registry = IdentityRegistry.load(identity_map or map_path)
    if base_package is None:
        packet = cached_packet(cache_dir, registry, version)
    else:
        base = Catalog.model_validate_json(base_package.read_bytes())
        if base.kind != 'curated' or version == base.version:
            raise ValueError('Supply a curated base package and a new output version')
        if any(entry.kind in OPTION_KINDS for entry in base.entries):
            raise ValueError('Use the base catalog without loadouts to revalidate every option for the new version')
        if any(registry._by_id.get(entry.id, {}).get('kind') != entry.kind for entry in base.entries):
            raise ValueError('The input identity map does not cover the base package')
        packet = base.model_dump(exclude_defaults=True)
        packet['version'] = version
        packet['label'] = 'PRTS 规程·序列Ⅰ 基础档案补充 (CC BY-NC-SA 4.0)'
    if label is not None:
        packet['label'] = label
    if loadouts is not None:
        supplement_loadouts(packet, LoadoutSupplement.model_validate_json(loadouts.read_bytes()), registry)
    catalog = Catalog.model_validate(packet)
    raw_bytes = catalog.model_dump_json(exclude_defaults=True).encode('utf-8')
    pkg_sha = sha256(raw_bytes).hexdigest()
    json_path = out_dir / f'{version}.json'
    counts = dict.fromkeys(KIND_PREFIX, 0)
    for entry in catalog.entries:
        counts[entry.kind] += 1
    sources = packet['sources']
    notice_path = out_dir / 'ATTRIBUTION_CC_BY_NC_SA.md'
    source_rows = '\n'.join(f"| `{s['id']}` | {s['version']} | {s.get('url') or '本机来源'} |" for s in sources)
    notice_text = (
        f'# PRTS 规程·序列Ⅰ 独立本地数据包许可与署名说明\n\n'
        f'- 版本：`{version}`\n'
        f'- JSON SHA256：`{pkg_sha}`\n'
        f'- 适用许可：[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)\n'
        f'- 身份方案：`CR-I2-001` 稳定项目键（`namespace: prts-copilot`，身份映射表：`{map_path.name}`）；未核实的规程选项保持未知。\n'
        f'- 软件源码分离：本数据包独立存放于 `data/i2/`，与 PRTS Copilot 程序源码分离。\n'
        f'- 改编说明：仅从 PRTS Wiki 公开页面提取独立整理的事实名称、等阶、职业、盟约、分类与关联索引；'
        f'未复制游戏原文描述、完整技能文本、音频、图像及第三方开源项目数据库。\n'
        f'- 数据量（字节）：{len(raw_bytes)} B；条目总数：{len(catalog.entries)}（{counts}）\n\n'
        f'| 来源 ID | 页面修订 | 公开链接 |\n|---|---|---|\n{source_rows}\n'
    )
    notice_bytes = notice_text.encode('utf-8')
    artifacts = {json_path: raw_bytes, notice_path: notice_bytes, map_path: registry.encode()}
    for path, payload in artifacts.items():
        if path.exists() and path.read_bytes() != payload:
            raise ValueError(f'Output differs from an existing snapshot: {path}. Use a new directory.')
    out_dir.mkdir(parents=True, exist_ok=True)
    for path, payload in artifacts.items():
        if not path.exists():
            with path.open('xb') as output:
                output.write(payload)
    return json_path, notice_path, {
        'bytes': len(raw_bytes),
        'sha256': pkg_sha,
        'notice_sha256': sha256(notice_bytes).hexdigest(),
        'identity_count': len(registry.records),
        'counts': counts,
        'sources': sources,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cache', type=Path, default=ROOT / 'build/i2/prts_cache')
    parser.add_argument('--out', type=Path, default=ROOT / 'data/i2')
    parser.add_argument('--version', default='prts-s1-cc-20261201')
    parser.add_argument('--identity-map', type=Path, help='Read an existing identity map without overwriting it')
    parser.add_argument('--base-package', type=Path, help='Reuse a curated base package with no skill or module rows')
    parser.add_argument('--loadouts', type=Path, help='Read local curated loadout facts and their evidence')
    parser.add_argument('--label', help='Override the display label for this snapshot')
    args = parser.parse_args()
    json_path, notice_path, summary = build_package(args.cache, args.out, args.version, args.identity_map,
                                                   base_package=args.base_package, loadouts=args.loadouts,
                                                   label=args.label)
    print(json.dumps({'json': str(json_path), 'notice': str(notice_path), **summary}, ensure_ascii=False))


if __name__ == '__main__':
    main()
