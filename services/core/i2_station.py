"""Queries and transactions for the I2 data station."""
from pathlib import Path

from sqlalchemy import text

from i2_models import (KIND_VALUES, Catalog, CatalogDetail, CatalogImport, CatalogList, CatalogSearch,
                       CatalogSwitch, Entry, Profile, ProfilePreview, ProfileRead, ProfileSave)

PAGE_SIZE = 24


class StationError(Exception):
    def __init__(self, code, message, status=422):
        super().__init__(code)
        self.code, self.message, self.status = code, message, status


def current_version(conn, lock=False):
    suffix = ' FOR UPDATE' if lock else ''
    return conn.execute(text('SELECT version FROM prts.catalog_state WHERE singleton' + suffix)).scalar_one()


def write_version(conn, catalog: Catalog):
    active = current_version(conn, lock=True)
    result = conn.execute(text(
        'INSERT INTO prts.catalog_version (version, label, kind, packet) '
        'VALUES (:version, :label, :kind, CAST(:packet AS jsonb)) ON CONFLICT DO NOTHING'),
        {'version': catalog.version, 'label': catalog.label, 'kind': catalog.kind,
         'packet': catalog.model_dump_json(exclude_defaults=True)})
    if result.rowcount == 0:
        if get_catalog(conn, catalog.version) != catalog:
            raise StationError('version_conflict', '相同版本号已绑定其他内容', 409)
    elif conn.execute(text('SELECT count(*) FROM prts.catalog_version')).scalar_one() > 100:
        raise StationError('version_limit', '版本库已达到本机容量上限')
    if active is None:
        conn.execute(text('UPDATE prts.catalog_state SET version=:version WHERE singleton'),
                     {'version': catalog.version})
    return {'version': catalog.version, 'count': len(catalog.entries), 'active': active or catalog.version}


def ensure_reference(conn):
    if current_version(conn) is None:
        source = Path(__file__).with_name('i2_reference.json')
        write_version(conn, Catalog.model_validate_json(source.read_bytes()))


def get_catalog(conn, version):
    packet = conn.execute(text('SELECT packet FROM prts.catalog_version WHERE version=:version'),
                          {'version': version}).scalar_one_or_none()
    if packet is None:
        raise StationError('catalog_unknown', '数据版本不存在', 404)
    return Catalog.model_validate(packet)


def list_versions(conn):
    versions = conn.execute(text(
        'SELECT version,label,kind FROM prts.catalog_version ORDER BY version')).mappings()
    profiles = conn.execute(text(
        'SELECT profile_id,version FROM prts.personal_profile ORDER BY profile_id')).mappings()
    return {'active': current_version(conn), 'versions': list(map(dict, versions)), 'profiles': list(map(dict, profiles))}


def entry_preview(entry: Entry):
    return {'id': entry.id, 'kind': entry.kind, 'name': entry.name, 'tier': entry.tier,
            'profession': entry.profession}


def search(catalog, request):
    counts = dict.fromkeys(KIND_VALUES, 0)
    for entry in catalog.entries:
        counts[entry.kind] += 1
    matching_kind = [entry for entry in catalog.entries if entry.kind == request.kind]
    facet = {'tiers': sorted({e.tier for e in matching_kind if e.tier is not None}),
             'professions': sorted({e.profession for e in matching_kind if e.profession})[:32],
             'bonds': sorted({bond for e in matching_kind for bond in e.bonds})[:32],
             'traits': sorted({trait for e in matching_kind for trait in e.traits})[:32]}
    query = request.query.strip().casefold()
    matches = [entry for entry in matching_kind if
               (not query or query in entry.name.casefold() or query in entry.id.casefold())
               and (request.tier is None or request.tier == entry.tier)
               and (request.profession is None or request.profession == entry.profession)
               and (request.bond is None or request.bond in entry.bonds)
               and (request.trait is None or request.trait in entry.traits)
               and (request.ownership is None or request.ownership == request.ownership_by_id.get(entry.id, 'unknown'))]
    matches.sort(key=lambda entry: (entry.name.casefold(), entry.id))
    start = request.page * PAGE_SIZE
    return {'entries': [entry_preview(e) for e in matches[start:start + PAGE_SIZE]],
            'total': len(matches), 'page_size': PAGE_SIZE, 'counts': counts, 'facets': facet}


def detail(catalog, request):
    entries = {entry.id: entry for entry in catalog.entries}
    entry = entries.get(request.entry_id)
    if entry is None:
        raise StationError('entry_unknown', '该版本中找不到此条目', 404)
    sources = {source.id: source for source in catalog.sources}
    links = set(entry.links)
    links.update(other.id for other in catalog.entries if entry.id in other.links)
    related = [entries[key] for key in sorted(links, key=lambda key: (entries[key].kind, entries[key].name, key))]
    start = request.page * PAGE_SIZE
    return {'entry': entry.model_dump(), 'source': sources[entry.source_id].model_dump(),
            'official_source': sources[entry.official_id.source_id].model_dump() if entry.official_id else None,
            'related': [entry_preview(other) for other in related[start:start + PAGE_SIZE]],
            'related_count': len(related), 'page_size': PAGE_SIZE,
            'options': {kind: [entry_preview(entries[key]) for key in entry.links if entries[key].kind == kind]
                        for kind in ('skill', 'module')} if entry.kind == 'operator' else {}}


def verify_profile(profile: Profile, catalog: Catalog):
    entries = {entry.id: entry for entry in catalog.entries}

    def validate_loadout(operator_id, loadout):
        operator = entries.get(operator_id)
        if operator is None or operator.kind != 'operator':
            raise StationError('operator_unknown', '配置中有条目不是该版本中的干员')
        for kind, option in (('skill', loadout.skill_id), ('module', loadout.module_id)):
            if option is not None and (option not in operator.links or entries[option].kind != kind):
                raise StationError('invalid_loadout', '技能或模组不属于所选干员')

    for settings in profile.operators:
        validate_loadout(settings.operator_id, settings.actual)
        validate_loadout(settings.operator_id, settings.recommended)
        if settings.ownership != 'owned' and any(settings.actual.model_dump().values()):
            raise StationError('invalid_actual', '仅持有的干员可以记录实际配置')
    for preset in profile.presets:
        for operator_id, loadout in preset.operators.items():
            validate_loadout(operator_id, loadout)


def read_profile(conn, profile_id, version):
    row = conn.execute(text(
        'SELECT packet,revision FROM prts.personal_profile WHERE profile_id=:id'), {'id': profile_id}).first()
    if row:
        profile = Profile.model_validate(row.packet)
        if profile.catalog_version != version:
            raise StationError('profile_version_conflict', '配置档绑定了不同的数据版本', 409)
        return profile, row.revision
    get_catalog(conn, version)
    return Profile(schema_version=1, profile_id=profile_id, catalog_version=version, operators=[], presets=[]), 0


def diff_profile(current, incoming):
    keys = sorted(current.keys() | incoming.keys())
    grouped = {'added': [], 'changed': [], 'removed': []}
    for key in keys:
        if key not in current:
            grouped['added'].append(key)
        elif key not in incoming:
            grouped['removed'].append(key)
        elif current[key] != incoming[key]:
            grouped['changed'].append(key)
    return {name: {'count': len(items), 'items': items[:24]} for name, items in grouped.items()}


def save_profile(conn, request, profile):
    packet = profile.model_dump_json(exclude_defaults=True)
    params = {'id': profile.profile_id, 'version': profile.catalog_version,
              'revision': request.revision, 'packet': packet}
    if request.revision == 0:
        # Bound new profiles even when multiple windows race to create one.
        conn.execute(text('SELECT pg_advisory_xact_lock(1472785402)'))
        if conn.execute(text('SELECT count(*) FROM prts.personal_profile')).scalar_one() >= 80:
            raise StationError('profile_limit', '本机配置档数量达到上限')
        result = conn.execute(text(
            'INSERT INTO prts.personal_profile (profile_id,version,revision,packet) '
            'VALUES (:id,:version,1,CAST(:packet AS jsonb)) ON CONFLICT DO NOTHING RETURNING revision'), params)
    else:
        result = conn.execute(text(
            'UPDATE prts.personal_profile SET packet=CAST(:packet AS jsonb),revision=revision+1 '
            'WHERE profile_id=:id AND version=:version AND revision=:revision RETURNING revision'), params)
    revision = result.scalar_one_or_none()
    if revision is None:
        raise StationError('revision_conflict', '配置档已变化，请重新读取后操作', 409)
    return {'revision': revision}


def execute(conn, request):
    if isinstance(request, CatalogList):
        return list_versions(conn)
    if isinstance(request, CatalogImport):
        return write_version(conn, request.catalog)
    if isinstance(request, CatalogSwitch):
        if current_version(conn, lock=True) != request.expected:
            raise StationError('revision_conflict', '当前活动版本已变化，请重新读取', 409)
        get_catalog(conn, request.version)
        conn.execute(text('UPDATE prts.catalog_state SET version=:version WHERE singleton'),
                     {'version': request.version})
        return {'active': request.version}
    if isinstance(request, (CatalogSearch, CatalogDetail)):
        catalog = get_catalog(conn, request.version)
        return search(catalog, request) if isinstance(request, CatalogSearch) else detail(catalog, request)
    if isinstance(request, ProfileRead):
        profile, revision = read_profile(conn, request.profile_id, request.catalog_version)
        return {'profile': profile.model_dump(exclude_defaults=True), 'revision': revision}
    if isinstance(request, (ProfilePreview, ProfileSave)):
        incoming = request.profile
        catalog = get_catalog(conn, incoming.catalog_version)
        verify_profile(incoming, catalog)
        if isinstance(request, ProfileSave):
            return save_profile(conn, request, incoming)
        current, revision = read_profile(conn, incoming.profile_id, incoming.catalog_version)
        return {'revision': revision,
                'operators': diff_profile({row.operator_id: row for row in current.operators},
                                          {row.operator_id: row for row in incoming.operators}),
                'presets': diff_profile({p.name: p for p in current.presets}, {p.name: p for p in incoming.presets})}
    raise TypeError('Unsupported data-station operation')
