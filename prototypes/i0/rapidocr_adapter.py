"""Fixed-version I0 adapter. No engine implementation and no remote inputs."""
import ctypes
import hashlib
import json
from pathlib import Path
import time
from ocr_runtime_guard import ROOT, local_file

def build_engine(output_dir, *, dictionary_root=ROOT/'private/i0/ocr-compare-0001'):
    start=time.perf_counter_ns()
    import numpy as np
    import cv2
    import onnxruntime as ort
    import rapidocr
    from omegaconf import flag_override
    imports_ms=(time.perf_counter_ns()-start)/1e6
    start=time.perf_counter_ns()
    cv2.setNumThreads(1)
    if cv2.getNumThreads()!=1: raise RuntimeError('OpenCV thread limit not applied')
    # Exercise native BLAS and OpenCV, not just Python imports.
    a=np.eye(64,dtype=np.float32)
    if not np.array_equal(a@a,a): raise RuntimeError('NumPy native computation failed')
    if cv2.cvtColor(np.zeros((8,8,3),np.uint8),cv2.COLOR_BGR2GRAY).shape!=(8,8):
        raise RuntimeError('OpenCV native computation failed')
    blas=[]
    for dll in (Path(np.__file__).resolve().parent.parent/'numpy.libs').glob('*openblas*.dll'):
        lib=ctypes.CDLL(str(dll))
        for symbol in ('scipy_openblas_get_num_threads64_', 'openblas_get_num_threads64_', 'openblas_get_num_threads'):
            func=getattr(lib,symbol,None)
            if func is not None:
                func.restype=ctypes.c_int
                blas.append({'dll':dll.name,'symbol':symbol,'threads':func()})
                break
    if not blas or any(x['threads']!=1 for x in blas):
        raise RuntimeError('OpenBLAS actual thread limit could not be verified')
    audit=json.loads((ROOT/'reports/I0/wheel-check-0001.json').read_text(encoding='utf-8'))
    venv=ROOT/'.venv-i0-ocr'
    sessions={}; models={}; metadata={}
    for model in audit['bundled_models']:
        path=local_file(venv/'Lib/site-packages'/model['path'],venv)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=model['sha256']:
            raise RuntimeError('Model SHA mismatch')
        task='Rec' if '_rec_' in path.name else 'Det' if '_det_' in path.name else 'Cls'
        options=ort.SessionOptions()
        options.intra_op_num_threads=2; options.inter_op_num_threads=1
        options.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
        options.enable_cpu_mem_arena=False
        options.add_session_config_entry('session.intra_op.allow_spinning','0')
        options.add_session_config_entry('session.inter_op.allow_spinning','0')
        session=ort.InferenceSession(str(path),sess_options=options,providers=['CPUExecutionProvider'])
        session.disable_fallback()
        if session.get_providers()!=['CPUExecutionProvider']: raise RuntimeError('Unexpected provider')
        sessions[task]=session; models[task]=str(path)
        options=session.get_session_options()
        if (options.intra_op_num_threads != 2 or options.inter_op_num_threads != 1
                or options.execution_mode != ort.ExecutionMode.ORT_SEQUENTIAL):
            raise RuntimeError('ORT thread limit verification failed')
        metadata[task]={'sha256':model['sha256'],'providers':session.get_providers(),
                        'intra_op_num_threads':options.intra_op_num_threads,'inter_op_num_threads':options.inter_op_num_threads,
                        'execution_mode':str(options.execution_mode),
                        'intra_spinning':options.get_session_config_entry('session.intra_op.allow_spinning'),
                        'inter_spinning':options.get_session_config_entry('session.inter_op.allow_spinning'),
                        'inputs':[{'name':i.name,'shape':i.shape,'type':i.type} for i in session.get_inputs()]}
    chars=sessions['Rec'].get_modelmeta().custom_metadata_map.get('character')
    if not chars or len(chars.splitlines())<2: raise RuntimeError('Embedded character dictionary missing')
    output_dir=Path(output_dir).resolve(strict=True)
    if not output_dir.is_relative_to(dictionary_root.resolve()):
        raise ValueError('Dictionary output outside experiment directory')
    dictionary=output_dir/'embedded-character-dictionary.txt'
    dictionary.write_text(chars,encoding='utf-8')
    local_file(dictionary,dictionary_root)
    params={f'{k}.model_path':v for k,v in models.items()}
    params.update({'Global.model_root_dir':str(venv/'Lib/site-packages/rapidocr/models'),
                   'Rec.rec_keys_path':str(dictionary),'Global.log_level':'error',
                   'EngineConfig.onnxruntime.intra_op_num_threads':2,
                   'EngineConfig.onnxruntime.inter_op_num_threads':1,
                   'EngineConfig.onnxruntime.use_cuda':False,'EngineConfig.onnxruntime.use_dml':False,
                   'Det.limit_type':'max','Det.limit_side_len':640,'Global.max_side_len':4096})
    engine=rapidocr.RapidOCR(params=params)
    # Upstream OrtInferSession supports an explicit InferenceSession; retain it without modifying package code.
    with flag_override(engine.cfg,'allow_objects',True):
        for task,session in sessions.items(): engine.cfg[task]['session']=session
    engine._load_det_model(); engine._load_cls_model(); engine._load_rec_model()
    for task,component in [('Det',engine.text_det),('Cls',engine.text_cls),('Rec',engine.text_rec)]:
        if component.session.session is not sessions[task]: raise RuntimeError('Unexpected replacement session')
    native_init_ms=(time.perf_counter_ns()-start)/1e6
    return engine, {'imports_ms':imports_ms,'model_and_native_initialization_ms':native_init_ms,
                     'numpy':np.__version__,'opencv':cv2.__version__,'onnxruntime':ort.__version__,
                     'opencv_threads':cv2.getNumThreads(),'openblas':blas,'models':metadata,
                     'dictionary_lines':len(chars.splitlines()),'dictionary_sha256':hashlib.sha256(dictionary.read_bytes()).hexdigest(),
                     'detection_limit_type':'max','detection_limit_side_len':640,'global_max_side_len':4096,
                     'default_text_score':float(engine.text_score),'model_paths':models,'dictionary_path':str(dictionary)}

def serialize_result(result):
    boxes = getattr(result, 'boxes', None)
    return {'texts':list(result.txts or []),'scores':[float(s) for s in (result.scores or [])],
            'boxes':boxes.tolist() if boxes is not None else [],
            'engine_elapse_seconds':result.elapse,'det_cls_rec_seconds':getattr(result, 'elapse_list', [])}
