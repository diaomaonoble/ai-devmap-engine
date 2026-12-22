"""Pure offline inspection, validation, and versioned dictionary proposals.

No network, credentials, subprocess execution, or production writes live here.
"""
from __future__ import annotations
import copy
import csv
import hashlib
import json
from pathlib import Path

MODEL_NAMES = ('catalog', 'mappings', 'operations', 'rules', 'capabilities', 'evidence', 'state')
SEMANTIC_STATES = {'metadata_only', 'unknown', 'ambiguous', 'evidence_backed', 'dictionary_confirmed'}


def load_bundle(root):
    root = Path(root)
    return {name: json.loads((root / 'model' / (name + '.json')).read_text(encoding='utf-8')) for name in MODEL_NAMES}


def package_path(root, relative):
    """Resolve an evidence path; never follow an escape outside the package."""
    if not isinstance(relative, str) or not relative:
        raise ValueError('Expected a nonempty package-relative path')
    relative = relative.split('#', 1)[0]
    path = Path(relative)
    if path.is_absolute() or ':' in relative.split('/')[0]:
        raise ValueError('Absolute evidence path is not portable: ' + relative)
    root = Path(root).resolve()
    result = (root / path).resolve()
    if not result.is_relative_to(root):
        raise ValueError('Evidence path escapes package: ' + relative)
    return result


def _refs(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == 'evidence_refs' and isinstance(value, list):
                yield from value
            elif key == 'evidence_ref' and isinstance(value, str):
                yield value
            else:
                yield from _refs(value)
    elif isinstance(node, list):
        for value in node:
            yield from _refs(value)


def validate_bundle(bundle, root=None):
    errors, warnings = [], []
    def check(condition, text):
        if not condition:
            errors.append(text)
    def index(rows, label):
        result = {}
        for item in rows:
            ident = item.get('id')
            check(isinstance(ident, str) and bool(ident), label + ': missing id')
            check(ident not in result, label + ': duplicate id ' + str(ident))
            result[ident] = item
        return result
    for name in MODEL_NAMES:
        check(isinstance(bundle.get(name), dict), 'Missing model: ' + name)
    if errors:
        return {'valid': False, 'errors': errors, 'warnings': warnings}
    catalog, mappings = bundle['catalog'], bundle['mappings']
    entities = index(catalog.get('entities', []), 'entity')
    fields = index(catalog.get('fields', []), 'field')
    evidence = index(bundle['evidence'].get('evidence', []), 'evidence')
    tables = index(mappings.get('physical_tables', []), 'physical table')
    index(catalog.get('relations', []), 'relation')
    for entity in entities.values():
        check(entity['id'] == 'entity.' + entity.get('logical_name', ''), 'Entity identifier spelling: ' + entity['id'])
    for field in fields.values():
        fid, eid = field['id'], field.get('entity_id')
        check(eid in entities, 'Field parent absent: ' + fid)
        check(fid == str(eid) + '.' + field.get('logical_name', ''), 'Field identifier spelling: ' + fid)
        sem, tech = field.get('semantic', {}), field.get('technical', {})
        check(sem.get('status') in SEMANTIC_STATES, 'Invalid semantic state: ' + fid)
        check(sem.get('definition') is None or isinstance(sem.get('definition'), str), 'Invalid definition: ' + fid)
        check(isinstance(tech.get('field_type'), str) and bool(tech.get('field_type')), 'Missing technical type: ' + fid)
        if sem.get('status') == 'dictionary_confirmed':
            sources = [evidence.get(r, {}) for r in sem.get('evidence_refs', [])]
            check(any(s.get('kind') == 'supplied_dictionary' and s.get('synthetic') is False for s in sources), 'Dictionary confirmation without real supplied provenance: ' + fid)
    for relation in catalog.get('relations', []):
        check(relation.get('source_field_id') in fields, 'Relation source absent: ' + str(relation.get('id')))
        target = relation.get('target_entity_id')
        if relation.get('target_in_catalog', True):
            check(target in entities, 'Relation target absent: ' + str(target))
        else:
            check(target not in entities, 'In-catalog target marked external: ' + str(target))
    for model in bundle.values():
        for ref in _refs(model):
            check(ref in evidence, 'Dangling evidence: ' + str(ref))
    for name, key in [('operations', 'operations'), ('rules', 'rules')]:
        rows = bundle[name].get(key, [])
        index(rows, name)
        for item in rows:
            for eid in item.get('entity_ids', []):
                check(eid in entities, name + ': missing entity ' + eid)
            for fid in item.get('field_ids', []):
                check(fid in fields, name + ': missing field ' + fid)
    target_fields = {}
    for tid, table in tables.items():
        target_fields[tid] = index(table.get('fields', []), 'target column ' + tid)
        for column in table.get('fields', []):
            link = column.get('link_table')
            if link:
                check(link in tables, 'Target link outside recorded tables: ' + str(link))
    logical = {}
    for item in mappings.get('logical_entities', []):
        eid = item.get('entity_id')
        check(eid in entities, 'Mapping entity absent: ' + str(eid))
        check(eid not in logical, 'Repeated mapping entity: ' + str(eid))
        logical[eid] = set(item.get('physical_table_ids', []))
        for tid in logical[eid]:
            check(tid in tables, 'Mapping table absent: ' + str(tid))
    mapped = set()
    for mapping in mappings.get('fields', []):
        fid = mapping.get('source_field_id')
        check(fid in fields, 'Mapping source absent: ' + str(fid))
        check(fid not in mapped, 'Duplicate source mapping: ' + str(fid)); mapped.add(fid)
        source = fields.get(fid, {})
        check(mapping.get('source_property') == source.get('technical', {}).get('api_property'), 'API property mismatch: ' + str(fid))
        targets = mapping.get('physical_targets', [])
        tids = [x.get('table_id') for x in targets]
        check(len(tids) == len(set(tids)), 'Duplicate physical mapping: ' + str(fid))
        check(set(tids) == logical.get(source.get('entity_id'), set()), 'Incomplete physical coverage: ' + str(fid))
        for target in targets:
            tid = target.get('table_id')
            check(tid in tables, 'Physical mapping table absent: ' + str(tid))
            check(bool(target.get('columns')), 'Empty mapped columns: ' + str(fid))
            for column in target.get('columns', []):
                actual = target_fields.get(tid, {}).get(column.get('field_id'))
                check(actual is not None, 'Mapped column absent: ' + str(column.get('field_id')))
                if actual:
                    check(column.get('name') == actual.get('name') and column.get('type') == actual.get('type'), 'Mapped column metadata mismatch: ' + str(fid))
    selected = {fid for fid, f in fields.items() if f.get('scope', {}).get('migration_selected')}
    check(mapped == selected, 'Selected field coverage differs: missing=' + str(sorted(selected-mapped)) + '; extra=' + str(sorted(mapped-selected)))
    if root is not None:
        for item in evidence.values():
            path = item.get('path')
            if path:
                try:
                    check(package_path(root, path).is_file(), 'Evidence file absent: ' + str(path))
                except ValueError as exc:
                    errors.append(str(exc))
            elif item.get('kind') not in ('supplied_dictionary', 'synthetic_dictionary', 'user_reported', 'unavailable', 'historical_external'):
                warnings.append('Evidence has no local file: ' + item['id'])
        manifest = Path(root) / 'inputs' / 'provenance.json'
        if manifest.exists():
            for item in json.loads(manifest.read_text(encoding='utf-8')).get('files', []):
                try:
                    path = package_path(root, item['path'])
                    check(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == item['sha256'], 'Frozen input changed: ' + item['path'])
                except (OSError, ValueError, KeyError) as exc:
                    errors.append('Input provenance error: ' + str(exc))
        # Cross-check generated structure against independent frozen inputs. Merely
        # resolving references would miss deleted, unreferenced fields or columns.
        metadata_path = Path(root) / 'inputs/legacy/inputs/metadata_snapshot.json'
        if metadata_path.is_file():
            md = json.loads(metadata_path.read_text(encoding='utf-8'))
            expected_entities = {'entity.' + e['logical_name'] for e in md['objects']}
            expected_fields = {'entity.' + e['logical_name'] + '.' + f['logical_name']: f for e in md['objects'] for f in e['fields']}
            check(set(entities) == expected_entities, 'Entity coverage differs from frozen metadata')
            check(set(fields) == set(expected_fields), 'Field coverage differs from frozen metadata')
            expected_relations = set()
            for fid, original in expected_fields.items():
                if fid not in fields: continue
                tech = fields[fid].get('technical', {})
                expected = {'field_type': original['type'], 'api_property': original.get('api_lookup_property') or original['logical_name'],
                            'lookup_targets': original.get('lookup_targets', []), 'options': (original.get('choice') or {}).get('options', []),
                            'source_metadata': original}
                for key, value in expected.items():
                    check(tech.get(key) == value, 'Technical snapshot mismatch ' + fid + ':' + key)
                expected_relations.update(('lookup_target', fid, 'entity.' + target, None) for target in original.get('lookup_targets', []))
            for entity in md['objects']:
                expected_relations.update(('outgoing_navigation', 'entity.' + entity['logical_name'] + '.' + r['ReferencingAttribute'], 'entity.' + r['ReferencedEntity'], r['SchemaName']) for r in entity.get('outgoing_relationships', []))
            actual_relations = {(r.get('kind'), r.get('source_field_id'), r.get('target_entity_id'), r.get('metadata_relationship', {}).get('SchemaName')) for r in catalog.get('relations', [])}
            check(actual_relations == expected_relations, 'Relation coverage differs from frozen metadata')
        partition_path = Path(root) / 'inputs/migration/partition_table_map.json'
        if partition_path.is_file():
            original_tables = json.loads(partition_path.read_text(encoding='utf-8'))['entities']
            check(set(tables) == {t['table_id'] for t in original_tables.values()}, 'Physical table coverage differs from frozen receipt')
            for part, original in original_tables.items():
                actual = tables.get(original['table_id'], {})
                expected_columns = {c['id']: {'id': c['id'], 'name': name, 'type': c['type'], 'link_table': c.get('link_table')} for name, c in original['fields'].items()}
                actual_columns = {c['id']: {k: c.get(k) for k in ('id','name','type','link_table')} for c in actual.get('fields', [])}
                check(actual_columns == expected_columns, 'Physical column coverage/identity differs from frozen receipt: ' + part)
                check(actual.get('name') == original['name'] and actual.get('part') == part, 'Physical table identity differs: ' + part)
        for item in evidence.values():
            if item.get('sha256') and item.get('path'):
                try:
                    path = package_path(root, item['path'])
                    check(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == item['sha256'], 'Evidence hash mismatch: ' + item['id'])
                except (OSError, ValueError) as exc:
                    errors.append('Evidence hash error: ' + str(exc))
    errors = list(dict.fromkeys(errors))
    return {'valid': not errors, 'errors': errors, 'warnings': list(dict.fromkeys(warnings)),
            'counts': {'entities': len(entities), 'fields': len(fields), 'relations': len(catalog.get('relations', [])),
                       'readonly_fields': sum(bool(f.get('scope', {}).get('readonly_runtime')) for f in fields.values()),
                       'migration_fields': len(selected), 'physical_tables': len(tables),
                       'physical_fields': sum(len(t.get('fields', [])) for t in tables.values()),
                       'operations': len(bundle['operations'].get('operations', [])), 'rules': len(bundle['rules'].get('rules', [])),
                       'evidence': len(evidence)}}


def entity_context(bundle, entity):
    eid = entity if entity.startswith('entity.') else 'entity.' + entity
    obj = next((x for x in bundle['catalog']['entities'] if x['id'] == eid), None)
    if obj is None:
        raise ValueError('Unknown exact entity: ' + entity)
    all_fields = [f for f in bundle['catalog']['fields'] if f['entity_id'] == eid]
    selected = [f for f in all_fields if f.get('scope', {}).get('migration_selected') or f.get('scope', {}).get('readonly_runtime')]
    return {'entity': obj, 'structure_usable': True, 'fields': selected or all_fields,
            'all_metadata_field_count': len(all_fields), 'selected_field_count': len(selected),
            'operations': [o for o in bundle['operations']['operations'] if eid in o.get('entity_ids', [])],
            'rules': [r for r in bundle['rules']['rules'] if eid in r.get('entity_ids', [])],
            'physical_tables': [t for t in bundle['mappings']['physical_tables'] if t.get('logical_entity') == obj['logical_name']],
            'unknown_policy': 'Unknown business definitions constrain dependent interpretations, not structural inspection or faithful value preservation.',
            'current_network_or_permissions_verified': False}


def impact_for(bundle, field_ids):
    ids = set(field_ids)
    fields = {f['id']: f for f in bundle['catalog']['fields']}
    unknown = ids-fields.keys()
    if unknown:
        raise ValueError('Unknown exact fields: ' + ', '.join(sorted(unknown)))
    entities = {fields[f]['entity_id'] for f in ids}
    result = {'field_ids': sorted(ids), 'operations': [], 'rules': [], 'physical_tables': [], 'mapping_fields': [], 'entity_level_candidates': []}
    for model, key in [('operations','operations'), ('rules','rules')]:
        for item in bundle[model][key]:
            if ids.intersection(item.get('field_ids', [])):
                result[key].append(item['id'])
            elif entities.intersection(item.get('entity_ids', [])):
                result['entity_level_candidates'].append({'kind': key, 'id': item['id'], 'reason': 'same_entity_requires_review_not_proven_direct_dependency'})
    for mapping in bundle['mappings']['fields']:
        if mapping['source_field_id'] in ids:
            result['mapping_fields'].append(mapping['source_field_id'])
            result['physical_tables'].extend(t['table_id'] for t in mapping['physical_targets'])
    for key in ('operations','rules','physical_tables','mapping_fields'):
        result[key] = sorted(set(result[key]))
    result['requires_semantic_review'] = True
    result['dependency_limit'] = 'Explicit field references plus conservative entity-level review candidates; not automatic proof of every downstream business formula.'
    return result


def read_dictionary(path):
    path = Path(path)
    if path.suffix.lower() == '.json':
        return json.loads(path.read_text(encoding='utf-8-sig'))
    if path.suffix.lower() != '.csv':
        raise ValueError('Dictionary format must be JSON or CSV')
    with path.open(encoding='utf-8-sig', newline='') as handle:
        rows = list(csv.DictReader(handle))
    rows = [r for r in rows if r.get('definition', '').strip()]
    if not rows:
        raise ValueError('Dictionary contains no supplied definitions; blank template is not calibration')
    headers = ('dictionary_id', 'version', 'source_title', 'source_locator', 'provided_by', 'received_at', 'synthetic')
    for row in rows:
        if any(row.get(k, '') != rows[0].get(k, '') for k in headers):
            raise ValueError('CSV dictionary provenance differs between rows')
    first = rows[0]
    if first.get('synthetic') not in ('true','false'):
        raise ValueError('CSV synthetic must explicitly be true or false')
    entries=[]
    for row in rows:
        entry={k: row[k] for k in ('field_id','definition','scope_note','expected_field_type','expected_api_property') if row.get(k, '') != ''}
        for key in ('expected_lookup_targets','expected_options'):
            if row.get(key, ''):
                entry[key]=json.loads(row[key])
        entries.append(entry)
    return {'dictionary_id': first.get('dictionary_id'), 'version': first.get('version'), 'synthetic': first['synthetic']=='true',
            'source': {'title': first.get('source_title'), 'locator': first.get('source_locator'), 'provided_by': first.get('provided_by'), 'received_at': first.get('received_at')}, 'entries': entries}


def calibrate_bundle(bundle, dictionary):
    if not isinstance(dictionary, dict):
        raise ValueError('Dictionary must be an object')
    source = dictionary.get('source')
    if not dictionary.get('dictionary_id') or not dictionary.get('version') or type(dictionary.get('synthetic')) is not bool:
        raise ValueError('Explicit dictionary_id, version and synthetic boolean are required')
    if not isinstance(source, dict) or any(not isinstance(source.get(k), str) or not source[k].strip() for k in ('title','locator','provided_by','received_at')):
        raise ValueError('Dictionary requires source title, locator, provider and received_at')
    entries = dictionary.get('entries')
    if not isinstance(entries, list) or not entries:
        raise ValueError('Dictionary needs nonempty entries')
    seen=set()
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get('field_id'), str):
            raise ValueError('Each entry needs an exact field_id')
        if entry['field_id'] in seen:
            raise ValueError('Duplicate dictionary field_id: '+entry['field_id'])
        seen.add(entry['field_id'])
        if not isinstance(entry.get('definition'), str) or not entry['definition'].strip():
            raise ValueError('Each supplied definition must be nonblank')
        if any(k not in {'field_id','definition','scope_note','expected_field_type','expected_api_property','expected_lookup_targets','expected_options'} for k in entry):
            raise ValueError('Unsupported dictionary entry keys; technical values are comparison-only')
    candidate=copy.deepcopy(bundle)
    fields={f['id']:f for f in candidate['catalog']['fields']}
    digest=hashlib.sha256(json.dumps(dictionary,ensure_ascii=False,sort_keys=True).encode('utf-8')).hexdigest()
    evid='ev.dictionary.'+digest[:16]
    report={'dictionary_id': dictionary['dictionary_id'], 'version': dictionary['version'], 'synthetic': dictionary['synthetic'],
            'dictionary_sha256':digest, 'candidate_changes':0, 'changes':[], 'conflicts':[], 'unmatched':[], 'production_changes':False,
            'activation':'candidate_only_not_active', 'requires_semantic_review':True}
    checks={'expected_field_type':'field_type','expected_api_property':'api_property','expected_lookup_targets':'lookup_targets','expected_options':'options'}
    for entry in entries:
        fid=entry['field_id']
        if fid not in fields:
            report['unmatched'].append({'field_id':fid,'reason':'exact_id_not_found_no_fuzzy_match'});continue
        field=fields[fid]
        discrepancies=[{'property':technical,'observed':field['technical'].get(technical),'dictionary_expected':entry[expected]} for expected,technical in checks.items() if expected in entry and entry[expected]!=field['technical'].get(technical)]
        if discrepancies:
            report['conflicts'].append({'field_id':fid,'technical_discrepancies':discrepancies});continue
        before=copy.deepcopy(field['semantic'])
        field['semantic']={'status':'ambiguous' if dictionary['synthetic'] else 'dictionary_confirmed',
                           'definition':entry['definition'], 'evidence_refs':list(dict.fromkeys(before.get('evidence_refs',[])+[evid])),
                           'calibration_needed':True, 'notes':['Synthetic proposal, not business truth.' if dictionary['synthetic'] else 'Supplied dictionary definition; candidate requires semantic review before activation.'],
                           'scope_note':entry.get('scope_note'), 'calibration_status':'candidate_pending_review', 'previous':before}
        report['changes'].append({'field_id':fid,'before':before,'proposed':copy.deepcopy(field['semantic'])})
    report['candidate_changes']=len(report['changes'])
    report['impact']=impact_for(bundle,[x['field_id'] for x in report['changes']])
    candidate['evidence']['evidence'].append({'id':evid, 'kind':'synthetic_dictionary' if dictionary['synthetic'] else 'supplied_dictionary',
                                             'synthetic':dictionary['synthetic'],'path':None,'observed_at':source['received_at'], 'source':copy.deepcopy(source),
                                             'scope':'exact supplied field definitions only; not technical schema, permissions or production data',
                                             'limitations':'User-supplied provenance is recorded, not independently authenticated; candidate not activated.'})
    candidate['state']['calibration']={'dictionary_sha256':digest,'synthetic':dictionary['synthetic'],'status':'candidate_pending_review','production_changes':False}
    return candidate,report


def recovery_decision(scenario):
    if not isinstance(scenario,dict) or scenario.get('operation') not in ('read','create','update'):
        raise ValueError('Scenario needs operation read/create/update')
    for key in ('attempts','repair_attempts','stable_reads'):
        value=scenario.get(key,0)
        if type(value) is not int or value<0:
            raise ValueError(key+' must be a nonnegative integer')
    decision='reconcile_read_only'
    error=scenario.get('error')
    if error in ('permission','authentication','capacity','schema'):
        decision='stop_nonretryable'
    elif scenario['operation']=='read':
        decision='retry_read' if error in ('transport','server_error','timeout','rate_limit') and scenario.get('attempts',0)<3 else 'stop_read_failure'
    elif scenario.get('repair_attempts',0)>=1:
        decision='stop_second_uncertainty'
    elif not scenario.get('trusted_baseline'):
        decision='require_trusted_baseline'
    elif scenario.get('baseline_matches') is False or scenario.get('observed')=='conflicting':
        decision='stop_conflict'
    elif scenario.get('baseline_matches') is not True or not scenario.get('complete_readback'):
        decision='reconcile_read_only'
    elif scenario.get('observed')=='matched':
        decision='accept_without_replay'
    elif scenario.get('observed')=='missing' and scenario.get('stable_reads',0)>=2 and error=='transport':
        decision='eligible_for_bounded_repair'
    return {'decision':decision,'executes_write':False,'mode':'offline_decision_only',
            'requirements':'Actual adapters must verify trusted pre-write identity/full fields, exact missing IDs or cells, no state regression, current authorization, and bounded readback. This function performs no remote action.'}
