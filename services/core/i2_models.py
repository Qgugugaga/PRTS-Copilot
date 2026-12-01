"""Local I2 file contracts. All IDs are local keys unless explicitly mapped."""
from collections.abc import Iterable
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

Id = Annotated[str, StringConstraints(pattern=r'^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$')]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=480)]
Kind = Literal['operator', 'skill', 'module', 'weapon', 'strategy', 'map', 'enemy']
KIND_VALUES = ('operator', 'skill', 'module', 'weapon', 'strategy', 'map', 'enemy')
MAX_CATALOG_BYTES = 2 * 1024 * 1024
MAX_STATION_ENVELOPE_BYTES = 64
MAX_STATION_REQUEST_BYTES = MAX_CATALOG_BYTES + MAX_STATION_ENVELOPE_BYTES
MAX_PROFILE_BYTES = 40 * 1024
Revision = Annotated[int, Field(ge=0, lt=2**53 - 1)]
Ownership = Literal['unknown', 'owned', 'not_owned']


def require_unique(keys: Iterable[str], subject: str):
    seen = set()
    for key in keys:
        if key in seen:
            raise ValueError(f'Duplicate {subject}')
        seen.add(key)


class Record(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class Source(Record):
    id: Id
    title: Name
    version: Name
    rights: Literal['citation', 'licensed', 'local', 'synthetic']
    basis: Text
    url: Annotated[str, Field(max_length=480)] | None = None

    @field_validator('url')
    @classmethod
    def https_reference(cls, value):
        if value is not None:
            parts = urlsplit(value)
            if (not value.startswith('https://') or not parts.hostname or parts.username is not None
                    or parts.password is not None or any(ch.isspace() for ch in value)):
                raise ValueError('Source URL must be a public HTTPS reference')
        return value

    @model_validator(mode='after')
    def check_reference(self):
        if self.rights == 'citation' and self.url is None:
            raise ValueError('Citation source requires HTTPS URL')
        return self


class OfficialId(Record):
    namespace: Id
    value: Id
    source_id: Id


class Entry(Record):
    id: Id
    kind: Kind
    name: Name
    source_id: Id
    official_id: OfficialId | None = None
    tier: Annotated[int, Field(ge=1, le=9)] | None = None
    profession: Name | None = None
    bonds: Annotated[list[Name], Field(max_length=8)] = Field(default_factory=list)
    traits: Annotated[list[Name], Field(max_length=12)] = Field(default_factory=list)
    description: Text | None = None
    links: Annotated[list[Id], Field(max_length=24)] = Field(default_factory=list)

    @model_validator(mode='after')
    def check_fields(self):
        require_unique(self.links, 'entry link')
        require_unique(self.bonds, 'bond')
        require_unique(self.traits, 'trait')
        if self.kind != 'operator' and (self.tier is not None or self.profession or self.bonds or self.traits):
            raise ValueError('Operator filter fields are only valid for operators')
        return self


class Catalog(Record):
    schema_version: Literal[1]
    season: Literal['standard-series-i']
    version: Id
    label: Name
    kind: Literal['reference', 'curated', 'synthetic']
    sources: Annotated[list[Source], Field(min_length=1, max_length=64)]
    entries: Annotated[list[Entry], Field(min_length=1, max_length=4000)]

    @field_validator('schema_version', mode='before')
    @classmethod
    def integer_version(cls, value):
        if type(value) is not int:
            raise ValueError('Schema version must be an integer')
        return value

    @model_validator(mode='after')
    def check_catalog(self):
        require_unique((s.id for s in self.sources), 'source ID')
        require_unique((e.id for e in self.entries), 'entry ID')
        sources = {s.id: s for s in self.sources}
        entries = {e.id: e for e in self.entries}
        official = set()
        rights = {'reference': {'citation'}, 'curated': {'licensed', 'local', 'citation'},
                  'synthetic': {'synthetic'}}[self.kind]
        if any(s.rights not in rights for s in self.sources):
            raise ValueError('Source rights do not match catalog kind')
        for entry in self.entries:
            if entry.source_id not in sources:
                raise ValueError('Unknown entry source')
            if entry.description is not None and sources[entry.source_id].rights == 'citation':
                raise ValueError('Citation-only entries cannot store source descriptions')
            if entry.id in entry.links or any(link not in entries for link in entry.links):
                raise ValueError('Invalid entry reference')
            mapping = entry.official_id
            if mapping is not None:
                key = (entry.kind, mapping.namespace, mapping.value)
                if mapping.source_id not in sources or key in official or self.kind == 'synthetic':
                    raise ValueError('Invalid official ID mapping')
                official.add(key)
        if len(self.model_dump_json(exclude_defaults=True).encode()) > MAX_CATALOG_BYTES:
            raise ValueError('Catalog exceeds storage limit')
        return self


class Loadout(Record):
    skill_id: Id | None = None
    module_id: Id | None = None


class OperatorConfig(Record):
    operator_id: Id
    ownership: Ownership = 'unknown'
    actual: Loadout = Field(default_factory=Loadout)
    recommended: Loadout = Field(default_factory=Loadout)


class Preset(Record):
    name: Name
    operators: Annotated[dict[Id, Loadout], Field(min_length=1, max_length=400)]


class Profile(Record):
    schema_version: Literal[1]
    profile_id: Id
    catalog_version: Id
    operators: Annotated[list[OperatorConfig], Field(max_length=400)]
    presets: Annotated[list[Preset], Field(max_length=16)]

    @field_validator('schema_version', mode='before')
    @classmethod
    def integer_version(cls, value):
        return Catalog.integer_version(value)

    @model_validator(mode='after')
    def check_size(self):
        require_unique((entry.operator_id for entry in self.operators), 'profile operator ID')
        require_unique((p.name.casefold() for p in self.presets), 'preset name')
        if len(self.model_dump_json(exclude_defaults=True).encode()) > MAX_PROFILE_BYTES:
            raise ValueError('Profile exceeds export limit')
        return self


class CatalogList(Record):
    action: Literal['catalog_list']


class CatalogSearch(Record):
    action: Literal['catalog_search']
    version: Id
    kind: Kind
    query: Annotated[str, Field(max_length=80)] = ''
    page: Annotated[int, Field(ge=0, le=200)] = 0
    tier: Annotated[int, Field(ge=1, le=9)] | None = None
    profession: Name | None = None
    bond: Name | None = None
    trait: Name | None = None
    ownership: Ownership | None = None
    ownership_by_id: Annotated[dict[Id, Ownership], Field(max_length=400)] = Field(default_factory=dict)


class CatalogDetail(Record):
    action: Literal['catalog_detail']
    version: Id
    entry_id: Id
    page: Annotated[int, Field(ge=0, le=200)] = 0


class CatalogImport(Record):
    action: Literal['catalog_import']
    catalog: Catalog


class CatalogSwitch(Record):
    action: Literal['catalog_switch']
    version: Id
    expected: Id | None


class ProfileRead(Record):
    action: Literal['profile_read']
    profile_id: Id
    catalog_version: Id


class ProfilePreview(Record):
    action: Literal['profile_preview']
    profile: Profile


class ProfileSave(Record):
    action: Literal['profile_save']
    profile: Profile
    revision: Revision


Action = Annotated[
    CatalogList | CatalogSearch | CatalogDetail | CatalogImport | CatalogSwitch |
    ProfileRead | ProfilePreview | ProfileSave, Field(discriminator='action')]
