"""Build an independent local CC BY-NC-SA 4.0 I2 catalog package from cached PRTS S1 pages.

Software source code remains cleanly separated from CC BY-NC-SA 4.0 data outputs
written under data/i2/. No game prose descriptions, audio, or images are copied.
"""
import argparse
from datetime import UTC, datetime
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'services/core'))

from i2_models import Catalog  # noqa: E402

ROMAN_TIER = {'Ⅰ': 1, 'Ⅱ': 2, 'Ⅲ': 3, 'Ⅳ': 4, 'Ⅴ': 5, 'Ⅵ': 6}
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
}


def stable_id(prefix: str, key: str) -> str:
    return f'prts-{prefix}-{sha256(key.encode("utf-8")).hexdigest()[:10]}'


def strip_tags(fragment: str) -> str:
    return unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', fragment))).strip()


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


def parse_operators(html: str) -> list[dict]:
    entries = []
    seen = set()
    for tier_idx, tbl in enumerate(re.findall(r'<table\b[^>]*>.*?</table>', html, re.S), 1):
        for row in re.findall(r'<tr\b[^>]*>.*?</tr>', tbl, re.S)[2:]:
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
                'id': stable_id('op', name),
                'kind': 'operator',
                'name': name[:80],
                'source_id': 'prts-operators',
                'tier': tier_idx,
                'profession': m_prof.group(1).strip() if m_prof else None,
                'bonds': bonds,
                'traits': traits,
            })
    return entries


def parse_equipment(html: str) -> list[dict]:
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
            'id': stable_id('wp', name),
            'kind': 'weapon',
            'name': name[:80],
            'source_id': 'prts-equipment',
            'description': f'等阶 {tier_num} · 售价 {price}',
        })
    return entries


def parse_strategies(html: str, op_by_name: dict[str, str]) -> list[dict]:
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
            'id': stable_id('st', name),
            'kind': 'strategy',
            'name': name[:80],
            'source_id': 'prts-strategies',
            'description': ' · '.join(facts) if facts else None,
            'links': links,
        })
    return entries


def parse_maps(html: str) -> list[dict]:
    entries = []
    seen = set()
    for match in re.finditer(r'<h2\s+id="(#\d+)">', html):
        code = match.group(1)
        if code in seen:
            continue
        seen.add(code)
        seg = strip_tags(html[match.end():match.end() + 1200])
        modes = [m for m in ('入门协议', '极速模拟', '标准模拟', '险境模拟', '绝境模拟', '终极模拟') if m in seg]
        desc = '适用模式索引：' + '、'.join(modes) if modes else '卫戍协议·规程战场索引'
        entries.append({
            'id': stable_id('mp', code),
            'kind': 'map',
            'name': f'战场 {code}',
            'source_id': 'prts-battlefields',
            'description': desc,
        })
    return entries


def parse_enemies(enemies_html: str, main_html: str) -> list[dict]:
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
            'id': stable_id('en', name),
            'kind': 'enemy',
            'name': name[:80],
            'source_id': info['source_id'],
            'description': f'规程·序列Ⅰ 敌方索引（{tags}）'[:480] if tags else '规程·序列Ⅰ 敌方索引',
        })
    return entries


def build_package(cache_dir: Path, out_dir: Path, version: str) -> tuple[Path, Path, dict]:
    htmls = {key: (cache_dir / f'{key}.html').read_text(encoding='utf-8') for key in PAGE_URLS}
    sources = [page_meta(htmls[key], key) for key in ('operators', 'equipment', 'strategies', 'battlefields', 'enemies', 'main')]

    operators = parse_operators(htmls['operators'])
    op_by_name = {item['name']: item['id'] for item in operators}
    weapons = parse_equipment(htmls['equipment'])
    strategies = parse_strategies(htmls['strategies'], op_by_name)
    maps = parse_maps(htmls['battlefields'])
    enemies = parse_enemies(htmls['enemies'], htmls['main'])

    packet = {
        'schema_version': 1,
        'season': 'standard-series-i',
        'version': version,
        'label': 'PRTS 规程·序列Ⅰ 独立整理包 (CC BY-NC-SA 4.0)',
        'kind': 'curated',
        'sources': sources,
        'entries': operators + weapons + strategies + maps + enemies,
    }
    catalog = Catalog.model_validate(packet)
    compact_json = catalog.model_dump_json(exclude_defaults=True)

    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f'{version}.json'
    json_path.write_text(compact_json, encoding='utf-8')

    counts = {
        'operator': len(operators),
        'weapon': len(weapons),
        'strategy': len(strategies),
        'map': len(maps),
        'enemy': len(enemies),
        'skill': 0,
        'module': 0,
    }
    notice_path = out_dir / 'ATTRIBUTION_CC_BY_NC_SA.md'
    source_rows = '\n'.join(f"| `{s['id']}` | {s['version']} | {s['url']} |" for s in sources)
    notice_text = (
        f'# PRTS 规程·序列Ⅰ 独立本地数据包许可与署名说明\n\n'
        f'- 版本：`{version}`\n'
        f'- 生成时间：{datetime.now(UTC).isoformat()}\n'
        f'- 适用许可：[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)\n'
        f'- 软件源码分离：本数据包独立存放于 `data/i2/`，与 PRTS Copilot 程序源码分离。\n'
        f'- 改编说明：仅从 PRTS Wiki 公开页面提取独立整理的事实名称、等阶、职业、盟约、分类与关联索引；'
        f'未复制游戏原文描述、完整技能文本、音频、图像及第三方开源项目数据库；官方 `official_id` 与干员技能/模组保持未知。\n'
        f'- 数据量（字节）：{len(compact_json.encode("utf-8"))} B；条目总数：{len(catalog.entries)}（{counts}）\n\n'
        f'| 来源 ID | 页面修订 | 公开链接 |\n|---|---|---|\n{source_rows}\n'
    )
    notice_path.write_text(notice_text, encoding='utf-8')
    return json_path, notice_path, {'bytes': len(compact_json.encode('utf-8')), 'counts': counts, 'sources': sources}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cache', type=Path, default=ROOT / 'build/i2/prts_cache')
    parser.add_argument('--out', type=Path, default=ROOT / 'data/i2')
    parser.add_argument('--version', default='prts-s1-cc-20261201')
    args = parser.parse_args()
    json_path, notice_path, summary = build_package(args.cache, args.out, args.version)
    print(json.dumps({'json': str(json_path), 'notice': str(notice_path), **summary}, ensure_ascii=False))


if __name__ == '__main__':
    main()
