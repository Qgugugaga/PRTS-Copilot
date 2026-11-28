"""Bind independent raw-frame labels before evaluating the online and replay traces."""
import json
import sys
from collections import Counter

from online_probe import CALIBRATION, FINAL, GALLERY, TARGET
from ocr_runtime_guard import ROOT, configure_process, resource_sample
from rapidocr_benchmark import stats


def summarize():
    import cv2
    import numpy as np
    from operator_library import sha
    from replay_sequence import timeline, replay
    from shop_roi import ShopLocator
    meta,rows,acquired=timeline(FINAL)
    paths={key:frame for key,_,frame,_ in rows}
    stamp={key:ns for key,ns,_,_ in rows}
    label_file=FINAL/'final-human-labels.json'
    labels=json.loads(label_file.read_text(encoding='utf-8'))
    if (labels['annotation_source']!='local_human_raw_frames' or labels['capture_epoch']!=meta['capture_epoch']
            or labels['sequence_sha256']!=sha(FINAL/'sequence.csv') or labels['target']!=TARGET
            or labels['target_observation'] not in ('unknown','seen','not_seen')):
        raise ValueError('Human annotation is not bound to this clip')
    marks={key:item['frame'] for key,item in labels['marks'].items()}
    order=[marks[k] for k in ('stable_first','change_first','stable_restored') if k in marks]
    if order!=sorted(set(order)) or any(sha(paths[item['frame']])!=item['sha256'] for item in labels['marks'].values()):
        raise ValueError('Label frame order or SHA mismatch')

    live_path=FINAL/'online-sealed.json'
    live=json.loads(live_path.read_text(encoding='utf-8')) if live_path.exists() else None
    if live is not None and meta['capture_epoch']!=live['capture_epoch']:
        raise ValueError('Online trace provenance does not match the labeled clip')
    model=replay(FINAL,GALLERY,TARGET,140,'cards')
    locator=ShopLocator(cv2.imread(str(CALIBRATION)),'v2')
    centers=np.array([((left+right)/2,(top+bottom)/2) for left,top,right,bottom in locator.ANCHORS])
    geometry_check=[]
    for key in sorted(set(marks.values())|{max(paths)}):
        image=locator._gray(cv2.imread(str(paths[key])))
        h,w=image.shape
        work=cv2.resize(image,(locator.WIDTH,round(h*locator.WIDTH/w)),interpolation=cv2.INTER_AREA)
        hits=[locator._find(work,template,search) for template,search in zip(locator.templates,locator.SEARCH)]
        scale=(np.array(hits[1][1])-np.array(hits[0][1]))/(centers[1]-centers[0])
        geometry_check.append({'frame':key,'anchor_scales':[hit[2] for hit in hits],
                               'geometry_scale':[float(n) for n in scale]})
    start_ns=rows[0][1]
    restore=marks.get('stable_restored')
    phase=[]
    if set(marks)=={'stable_first','change_first','stable_restored'}:
        ranges=[('stable_before',marks['stable_first'],marks['change_first']),
                ('transition',marks['change_first'],marks['stable_restored']),
                ('stable_after',marks['stable_restored'],max(paths)+1)]
        for name,lo,hi in ranges:
            frames=[e for e in model['events'] if lo<=e['frame_id']<hi]
            phase.append({'phase':name,'frames':len(frames),'layouts':sum(e['roi_count']>0 for e in frames),
                          'states':Counter(e['algorithm_state'] for e in frames)})
    jobs=model['jobs']
    first_replay=next((j for j in jobs if restore is not None and j['source_frame']>=restore and j['result']=='committed'
                       and j['ready_ms']<=(rows[-1][1]-start_ns)//1_000_000),None)
    metrics={'experiment':{'test_code':'4f112e46238824d076a29cac05921cd50d06d24c',
                           'replay_watch':'cards','injected_delay_ms':140,'v2':'a30a29a'},
             'capture':{'source_size':meta['content_rect'][2:],'saved_size':rows[0][3],'epoch':meta['capture_epoch'],
                        'acquired':acquired,'saved':len(rows),'saved_rate_over_span_hz':(len(rows)-1)*1e9/(rows[-1][1]-start_ns) if len(rows)>1 else None,
                        'frames_sha256':model['sha256_frames'],'saved_interval_ms':model['saved_interval_ms']},
             'truth':{'marks':marks,'target_observation':labels['target_observation'],'phases':phase,
                      'mark_time_ms':{key:(stamp[frame]-start_ns)/1e6 for key,frame in marks.items()},
                      'target_accuracy':None},
             'replay':{'submitted':len(jobs),'committed':model['committed_results'],'old_discarded':model['old_results_dropped'],
                       'locator_ms':model['roi_and_signature_ms'],
                       'geometry_frames':sum(e['roi_count']>0 for e in model['events']),
                       'locator_reasons':Counter(e['roi_reason'] for e in model['events']),
                       'anchor_ranges':[[min(values),max(values)] for values in zip(*(e['anchor_scores'] for e in model['events']))],
                       'diagnostic_geometry':geometry_check,
                       'first_commit_after_stable_ms':first_replay['ready_ms']-(stamp[restore]-start_ns)//1_000_000 if first_replay else None},
             'online':None,'evidence_sha256':{p.name:sha(p) for p in (label_file,FINAL/'metadata.json',FINAL/'sequence.csv',FINAL/'frames.csv')}}
    if live is None:
        return metrics
    metrics['evidence_sha256'][live_path.name]=sha(live_path)
    observations=[e for e in live['events'] if e['kind']=='observation']
    results=[e for e in live['events'] if e['kind']=='result']
    feedback=[e for e in live['events'] if e['kind']=='feedback']
    for e in observations:
        if e['capture_ns']!=stamp[e['frame']] or not e['capture_ns']<=e['consumed_ns']<=e['decoded_ns']<=e['processed_ns']:
            raise ValueError('Broken observations or cross-clock ordering')
    confirmed=[e for e in feedback if e['value']!='Unknown']
    delay=[(e['publish_ns']-stamp[e['frame']])/1e6 for e in confirmed]
    if any(ms<0 for ms in delay):
        raise ValueError('Invalid frame-to-feedback delay')
    earliest=next((e for e in confirmed if restore is not None and e['frame']>=restore),None)
    change=marks.get('change_first')
    revoked=next((e for e in feedback if change is not None and e['value']=='Unknown' and e['publish_ns']>=stamp[change]
                  and 'reason' not in e),None)
    samples=live['resource_samples']
    metrics['online']={'capture_exit':live['capture_exit'],'native_log':live['native_log'],'command':live['command'],
                       'observed':len(observations),'skipped_newer_frame_policy':len(rows)-len(observations),
                       'submitted':sum(e['kind']=='submission' for e in live['events']),
                       'committed':sum(e['committed'] for e in results),'discarded':sum(not e['committed'] for e in results),
                       'feedback':Counter(e['value'] for e in feedback),
                       'wgc_acquisition_to_feedback_ms':stats(delay) if delay else None,
                       'roi_and_signature_ms':stats([(e['processed_ns']-e['decoded_ns'])/1e6 for e in observations]) if observations else None,
                       'match_ms':stats([(e['match_end_ns']-e['match_start_ns'])/1e6 for e in results]) if results else None,
                       'first_feedback_after_stable_ms':(earliest['publish_ns']-stamp[restore])/1e6 if earliest else None,
                       'first_revoke_after_visible_change_ms':(revoked['publish_ns']-stamp[change])/1e6 if revoked else None,
                       'game_event_to_feedback_ms':None,
                       'reader_cpu_single_logical_percent':100*live['reader_cpu_ns']/live['reader_wall_ns'],
                       'reader_peak_ws_bytes':max(s['peak_working_set_bytes'] for s in samples),
                       'reader_max_private_bytes':max(s['private_bytes'] for s in samples),
                       'min_sampled_system_available_bytes':min(s['system_available_bytes'] for s in samples),
                       'resource_samples':len(samples)}
    return metrics


if __name__=='__main__':
    configure_process()
    resource_sample()
    sys.stdout.reconfigure(encoding='utf-8')
    print(json.dumps(summarize(),ensure_ascii=False,indent=2))
