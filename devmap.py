#!/usr/bin/env python3
"""Offline AI DevMap Engine — inspect schemas, impact graphs, and versioned dictionary calibrations without touching live production databases."""
from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path
import shutil
import sys
import tempfile
from devkit.core import (load_bundle, validate_bundle, entity_context, impact_for,
                         read_dictionary, calibrate_bundle, recovery_decision)


def dump(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def select_exact(rows, key, value):
    matches = [item for item in rows if item.get(key) == value]
    if len(matches) != 1:
        raise ValueError('Expected one exact ' + key + ': ' + value)
    return matches[0]


def template(bundle, out):
    out = Path(out)
    if out.exists():
        raise ValueError('Output already exists; refusing overwrite: ' + str(out))
    fields = bundle['catalog']['fields']
    out.parent.mkdir(parents=True, exist_ok=True)
    headers = ['field_id','entity_label','field_label','definition','expected_field_type','expected_api_property',
               'expected_lookup_targets','expected_options','scope_note','dictionary_id','version','source_title','source_locator','provided_by','received_at','synthetic']
    if out.suffix.lower() == '.csv':
        entities={e['id']:e for e in bundle['catalog']['entities']}
        with out.open('x', encoding='utf-8-sig', newline='') as handle:
            writer=csv.DictWriter(handle, fieldnames=headers);writer.writeheader()
            for f in fields:
                writer.writerow({'field_id':f['id'],'entity_label':entities[f['entity_id']].get('label',''),'field_label':f.get('label',''),
                                 'definition':'','expected_field_type':f['technical']['field_type'],'expected_api_property':f['technical'].get('api_property',''),
                                 'expected_lookup_targets':json.dumps(f['technical'].get('lookup_targets',[]),ensure_ascii=False),
                                 'expected_options':json.dumps(f['technical'].get('options',[]),ensure_ascii=False),'synthetic':'false'})
    elif out.suffix.lower() == '.json':
        obj={'dictionary_id':'','version':'','synthetic':False,
             'source':{'title':'','locator':'','provided_by':'','received_at':''},
             'entries':[{'field_id':f['id'],'definition':'','expected_field_type':f['technical']['field_type'],'scope_note':''} for f in fields]}
        with out.open('x', encoding='utf-8') as handle:handle.write(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
    else:
        raise ValueError('Template output must end in .csv or .json')
    return {'written':str(out.resolve()),'fields':len(fields),'definitions_filled':0,'note':'Template only, original programmer dictionary not supplied. Fill exact IDs and provenance; never match by labels.'}


def candidate_package(root, bundle, dictionary, out):
    root, out=Path(root).resolve(), Path(out).resolve()
    if out.exists() or out.is_relative_to(root):
        raise ValueError('Candidate must be a new directory outside the source package')
    initial=validate_bundle(bundle, root)
    if not initial['valid']:
        raise ValueError('Source bundle invalid: '+str(initial['errors']))
    candidate,report=calibrate_bundle(bundle,dictionary)
    out.parent.mkdir(parents=True,exist_ok=True)
    staging=Path(tempfile.mkdtemp(prefix='.'+out.name+'.staging-',dir=out.parent))
    try:
        # Keep source evidence, but invalidate release-level acceptance and rendered views.
        skip={'__pycache__','.git','.venv-build'}
        for source in root.rglob('*'):
            rel=source.relative_to(root)
            if any(part in skip for part in rel.parts) or not source.is_file():continue
            if rel.as_posix() in ('README.md','index.html','RELEASE_ACCEPTANCE.json','MANIFEST.sha256.json','validation/release_acceptance.json'):continue
            target=staging/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
        (staging/'calibration').mkdir(exist_ok=True)
        (staging/'inputs/calibration').mkdir(parents=True,exist_ok=True)
        dictionary_file=staging/'inputs/calibration/dictionary.json'
        dictionary_file.write_text(json.dumps(dictionary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        ev=candidate['evidence']['evidence'][-1];ev['path']='inputs/calibration/dictionary.json'
        for name,value in candidate.items():
            (staging/'model'/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        report['source_package']=str(root)
        report['candidate_package']=str(out)
        report['previous_acceptance_invalidated']=True
        (staging/'calibration/report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        (staging/'README.md').write_text('# 字典校准候选 — 未激活\n\n'+
            ('**本次为合成字典演练，不能当作真实业务定义。**\n\n' if dictionary['synthetic'] else '**来自所提供字典的候选定义，仍需结合业务与影响报告复核。**\n\n')+
            '查看 calibration/report.json 的逐字段变化、技术冲突、未匹配字段及依赖影响。原包与生产数据未修改；已有测试日志是来源版本的历史证据，不证明此候选已通过新一轮验收。\n\n'+
            '本包可用 python devmap.py validate 和 python devmap.py field <精确字段ID> 检查。无自动发布、无自动线上系统写入。\n',encoding='utf-8')
        start=staging/'START_HERE.json'
        entry=json.loads(start.read_text(encoding='utf-8')) if start.exists() else {}
        entry.update({'release_status':'calibration_candidate_not_active','synthetic_calibration':dictionary['synthetic'],'calibration_report':'calibration/report.json','acceptance_invalidated':True})
        start.write_text(json.dumps(entry,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        verified=validate_bundle(candidate,staging)
        if not verified['valid']:
            raise ValueError('Candidate failed structural validation: '+str(verified['errors']))
        (staging/'calibration/structural_validation.json').write_text(json.dumps(verified,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        staging.rename(out)
    except Exception:
        shutil.rmtree(staging)
        raise
    return {'candidate_package':str(out),'candidate_changes':report['candidate_changes'],'conflicts':len(report['conflicts']),
            'unmatched':len(report['unmatched']),'synthetic':dictionary['synthetic'],'active_package_changed':False,
            'report':str(out/'calibration/report.json'),'production_changes':False}


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parent)
    sub=p.add_subparsers(dest='command',required=True)
    q=sub.add_parser('catalog');q.add_argument('--entity')
    q=sub.add_parser('field');q.add_argument('id')
    q=sub.add_parser('mapping');q.add_argument('--entity')
    for name in ('operation','evidence','rule'):
        q=sub.add_parser(name);q.add_argument('id',nargs='?')
    q=sub.add_parser('context');q.add_argument('--entity',required=True)
    sub.add_parser('validate');sub.add_parser('state')
    q=sub.add_parser('search');q.add_argument('query');q.add_argument('--limit',type=int,default=30)
    q=sub.add_parser('impact');q.add_argument('field_ids',nargs='+')
    q=sub.add_parser('dictionary-template');q.add_argument('--out',required=True,type=Path)
    q=sub.add_parser('calibrate');q.add_argument('--dictionary',required=True,type=Path);q.add_argument('--out',required=True,type=Path)
    q=sub.add_parser('recovery');q.add_argument('--scenario',required=True,type=Path)
    return p


def main(argv=None):
    args=parser().parse_args(argv)
    try:
        if args.command=='recovery':
            result=recovery_decision(json.loads(args.scenario.read_text(encoding='utf-8-sig')))
        else:
            b=load_bundle(args.root)
            if args.command=='validate':
                result=validate_bundle(b,args.root);dump(result);return 0 if result['valid'] else 1
            if args.command=='catalog':
                if args.entity:
                    eid=args.entity if args.entity.startswith('entity.') else 'entity.'+args.entity
                    result={'entity':select_exact(b['catalog']['entities'],'id',eid),'fields':[f for f in b['catalog']['fields'] if f['entity_id']==eid]}
                else:
                    result={'entities':b['catalog']['entities'],'field_count':len(b['catalog']['fields']),'scope':b['catalog'].get('scope')}
            elif args.command=='field':
                result={'field':select_exact(b['catalog']['fields'],'id',args.id),'impact':impact_for(b,[args.id])}
            elif args.command=='mapping':
                if args.entity:
                    name=args.entity.removeprefix('entity.')
                    select_exact(b['catalog']['entities'],'logical_name',name)
                    result={'logical_entity':name,'physical_tables':[t for t in b['mappings']['physical_tables'] if t['logical_entity']==name],
                            'fields':[f for f in b['mappings']['fields'] if f['logical_entity']==name]}
                else:result=b['mappings']
            elif args.command in ('operation','evidence','rule'):
                model,key={'operation':('operations','operations'),'evidence':('evidence','evidence'),'rule':('rules','rules')}[args.command]
                rows=b[model][key];result=select_exact(rows,'id',args.id) if args.id else rows
            elif args.command=='context':result=entity_context(b,args.entity)
            elif args.command=='state':result=b['state']
            elif args.command=='search':
                if args.limit<1 or args.limit>500:raise ValueError('limit must be 1..500')
                q=args.query.casefold()
                rows=[{'id':f['id'],'label':f.get('label'),'status':f['semantic']['status']} for f in b['catalog']['fields'] if q in f['id'].casefold() or q in f.get('label','').casefold()]
                result={'matches':rows[:args.limit],'total_matches':len(rows),'has_more':len(rows)>args.limit,'use':'Discovery only; mutations/calibration require exact field_id.'}
            elif args.command=='impact':result=impact_for(b,args.field_ids)
            elif args.command=='dictionary-template':result=template(b,args.out)
            elif args.command=='calibrate':result=candidate_package(args.root,b,read_dictionary(args.dictionary),args.out)
            else:raise ValueError('Unknown command')
        dump(result);return 0
    except (ValueError,OSError,KeyError,TypeError) as exc:
        dump({'error':str(exc),'mode':'offline','production_changes':False});return 2


if __name__=='__main__':
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
