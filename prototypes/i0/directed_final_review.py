"""Score frozen V3 and the sealed live trace only after independent manual labeling."""
import argparse
import json
import sys
from collections import Counter

from online_probe import FINAL, DIRECTED_SLOTS, GALLERY, TARGET
from ocr_runtime_guard import configure_process, resource_sample
from rapidocr_benchmark import stats


def review(slot):
    import cv2
    from operator_library import Gallery, load_gallery, operator_key, sha
    from replay_sequence import replay, timeline
    from vision_methods import crop, portrait

    folder=FINAL.parent/slot
    meta,rows,acquired=timeline(folder)
    source={key:(ns,path) for key,ns,path,_ in rows}
    labels_path=folder/'final-human-labels.json'
    labels=json.loads(labels_path.read_text(encoding='utf-8'))
    if (labels.get('schema_version')!=1 or labels['annotation_source']!='local_human_raw_frames'
            or labels['capture_epoch']!=meta['capture_epoch'] or labels['sequence_sha256']!=sha(folder/'sequence.csv')
            or labels['target']!=TARGET):
        raise ValueError('Human annotations must be bound to the sequence')
    marks={name:item['frame'] for name,item in labels['marks'].items()}
    if any(sha(source[item['frame']][1])!=item['sha256'] for item in labels['marks'].values()):
        raise ValueError('Invalid marked frame hash')
    begin,change,restore=(marks.get(key) for key in ('stable_first','change_first','stable_restored'))
    if all(v is not None for v in (begin,change,restore)) and not begin<change<restore:
        raise ValueError('Invalid human phase order')
    counts=labels.get('stable_counts',{})
    live_path=folder/'online-sealed.json'
    live=json.loads(live_path.read_text(encoding='utf-8'))
    if live['capture_epoch']!=meta['capture_epoch']:
        raise ValueError('Online trace epoch mismatch')
    replayed=replay(folder,GALLERY,TARGET,140,'cards','v3')
    by_id={e['frame_id']:e for e in replayed['events']}
    entries=live['events']
    obs=[e for e in entries if e['kind']=='observation']
    feedback=[e for e in entries if e['kind']=='feedback']
    result=[e for e in entries if e['kind']=='result']
    phases=[]
    if all(v is not None for v in (begin,change,restore)):
        for name,left,right,expected in (
            ('stable_before',begin,change,counts.get('stable_first')),
            ('transition',change,restore,None),('stable_after',restore,max(source)+1,counts.get('stable_restored'))):
            section=[e for key,e in by_id.items() if left<=key<right]
            phases.append({'phase':name,'frames':len(section),'located':sum(e['roi_count']>0 for e in section),
                           'counts':dict(Counter(e['roi_count'] for e in section)),'human_slot_count':expected,
                           'wrong_count_frames':sum(0<e['roi_count']!=expected for e in section) if expected else None,
                           'wrong_slot_count_delta':sum(abs(e['roi_count']-expected) for e in section if e['roi_count']) if expected else None,
                           'algorithm_states':dict(Counter(e['algorithm_state'] for e in section))})
    elif begin is not None:
        expected=counts.get('stable_first')
        got=by_id[begin]['roi_count']
        phases.append({'phase':'single_annotated_stable_frame','frames':1,'located':int(got>0),
                       'counts':{got:1},'human_slot_count':expected,
                       'wrong_count_frames':int(got!=expected) if got and expected else None,
                       'wrong_slot_count_delta':abs(got-expected) if got and expected else None})
    identities=labels.get('identity_observations',{})
    names=None
    identity_frame=restore if restore is not None else begin
    if identity_frame is not None and identities and by_id[identity_frame]['cards']:
        _,refs=load_gallery(GALLERY)
        gallery=Gallery(refs)
        image=cv2.imread(str(source[identity_frame][1]))
        next_change=next((e['frame'] for e in obs if e['frame']>identity_frame and e['changed']),max(source)+1)
        nearby=next((e for e in result if e['committed'] and identity_frame<=e['frame']<next_change),None)
        names=Counter()
        for slot_id,name in identities.items():
            ref=operator_key(name)
            index=int(slot_id)-1
            cards=by_id[identity_frame]['cards']
            if not 0<=index<len(cards):
                names['unscored_slot']+=1
                continue
            got=gallery.identify(portrait(crop(image,cards[index])))
            names['known_truth' if ref in refs else 'outside_gallery_truth']+=1
            names['known_matched' if got==ref else 'unknown_rejected' if ref not in refs and got is None else
                  'known_rejected' if got is None else 'wrong_identity']+=1
            if nearby is not None and index<len(nearby['slots']):
                online=nearby['slots'][index]
                names['online_known_matched' if online==ref else 'online_unknown_rejected'
                      if ref not in refs and online is None else 'online_not_matched']+=1
    if any(source[e['frame']][0]!=e['capture_ns'] or not e['capture_ns']<=e['consumed_ns']<=e['processed_ns'] for e in obs):
        raise ValueError('Captured and observed clocks do not agree')
    valid=[e for e in feedback if e['value']!='Unknown']
    revoked=next((e for e in feedback if change is not None and e['value']=='Unknown'
                  and e.get('frame',0)>=change and e.get('reason') is None),None)
    regained=next((e for e in valid if restore is not None and e['frame']>=restore
                   and (revoked is None or e['publish_ns']>revoked['publish_ns'])),None)
    before=[e for e in valid if change is not None and e['publish_ns']<source[change][0]]
    mem=live['resource_samples']
    start=rows[0][1]
    return {'capture':{'slot':slot,'epoch':meta['capture_epoch'],'source_size':meta['content_rect'][2:],
                       'saved_size':rows[0][3],'acquired':acquired,'saved':len(rows),'exit':live['capture_exit'],
                       'native':live['native_log'],'saved_ms':stats([(b[1]-a[1])/1e6 for a,b in zip(rows,rows[1:])]),
                       'saved_hz':(len(rows)-1)*1e9/(rows[-1][1]-start) if len(rows)>1 else None},
            'truth':{'marks':marks,'mark_time_ms':{k:(source[v][0]-start)/1e6 for k,v in marks.items()},
                     'phases':phases,'identity_frame':identity_frame,'identity_sample':names,'target_observation':labels['target_observation'],
                     'target_timing':None},
            'online':{'observed':len(obs),'located':sum(e['roi_count']>0 for e in obs),
                      'submitted':sum(e['kind']=='submission' for e in entries),'commits':sum(e['committed'] for e in result),
                      'discarded':sum(not e['committed'] for e in result),'startup_unknown':bool(feedback and feedback[0].get('reason')=='startup'),
                      'feedback_sequence':[{'frame':e.get('frame'),'text':e['value'],'reason':e.get('reason'),
                                            'ms':(e['publish_ns']-start)/1e6} for e in feedback],
                      'valid_before_change':len(before),'revoke_ms_from_change':(revoked['publish_ns']-source[change][0])/1e6 if revoked else None,
                      'first_feedback_after_restore_ms':(regained['publish_ns']-source[restore][0])/1e6 if regained else None,
                      'wgc_to_status_ms':stats([(e['publish_ns']-source[e['frame']][0])/1e6 for e in valid]) if valid else None,
                      'roi_ms':stats([(e['processed_ns']-e['decoded_ns'])/1e6 for e in obs]) if obs else None,
                      'match_ms':stats([(e['match_end_ns']-e['match_start_ns'])/1e6 for e in result]) if result else None,
                      'reader_cpu_one_logical_percent':100*live['reader_cpu_ns']/live['reader_wall_ns'],
                      'reader_peak_ws':max(s['peak_working_set_bytes'] for s in mem),
                      'min_sampled_available_bytes':min(s['system_available_bytes'] for s in mem)},
            'replay_140ms':{'submitted':replayed['submitted_results'],'committed':replayed['committed_results'],
                            'discarded':replayed['old_results_dropped'],'roi':dict(Counter(e['roi_reason'] for e in by_id.values()))},
            'frames_sha256':replayed['sha256_frames'],
            'records_sha256':{name:sha(folder/name) for name in ('sequence.csv','frames.csv','metadata.json',
                                                                 labels_path.name,live_path.name)}}


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('slot', choices=DIRECTED_SLOTS)
    args=parser.parse_args()
    configure_process()
    resource_sample()
    sys.stdout.reconfigure(encoding='utf-8')
    print(json.dumps(review(args.slot),ensure_ascii=False,indent=2))
