"""Prepare and label whole shop frames without loading identity predictions."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from ocr_runtime_guard import ROOT, configure_process, resource_sample

PRIVATE=ROOT/'private/i0'
SEQUENCES=PRIVATE/'replay-round3'
REVIEW=PRIVATE/'identity-review-0013'
TASK=REVIEW/'task.json'
LABELS=REVIEW/'labels.json'
PICKS=(('seq-04','stable_first','刷新前稳定商店'),
       ('seq-04','stable_restored','刷新后稳定商店'),
       ('seq-05','stable_first','另一段稳定商店'))
KINDS=('不确定','干员','道具')
ORIGINS=('不确定','与图库来源不同对局','与图库来源可能同局')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, data):
    with path.open('x',encoding='utf-8') as stream:
        json.dump(data,stream,ensure_ascii=False,indent=2)


def prepare():
    frames=[]
    for sequence,mark,title in PICKS:
        folder=SEQUENCES/sequence
        old_labels=folder/'final-human-labels.json'
        human=read(old_labels)
        metadata=read(folder/'metadata.json')
        point=human['marks'][mark]
        image=folder/f"frame-{point['frame']}.bmp"
        if (human['annotation_source']!='local_human_raw_frames'
                or sha(folder/'sequence.csv')!=human['sequence_sha256']
                or metadata['capture_epoch']!=human['capture_epoch']
                or sha(image)!=point['sha256']):
            raise ValueError('Historical frame and manual marker do not agree')
        expected=human['stable_counts'][mark]
        if type(expected) is not int or not 1<=expected<=15:
            raise ValueError('Missing human card count')
        frames.append({'sequence':sequence,'mark':mark,'title':title,'frame':point['frame'],'sha256':point['sha256'],
                       'capture_epoch':human['capture_epoch'],'prior_label_sha256':sha(old_labels),
                       'slots':list(range(1,expected+1))})
    REVIEW.mkdir(exist_ok=False)
    write(TASK,{'schema_version':1,'basis':'human stable phase boundaries; all left-to-right slots','frames':frames})


def image_for(sample):
    path=SEQUENCES/sample['sequence']/f"frame-{sample['frame']}.bmp"
    if not path.resolve(strict=True).is_relative_to(SEQUENCES.resolve()) or sha(path)!=sample['sha256']:
        raise ValueError('Preview is not the locked source frame')
    return path


def annotate():
    import tkinter as tk
    from tkinter import ttk, messagebox
    from PIL import Image, ImageTk

    task=read(TASK)
    if LABELS.exists():
        raise FileExistsError('Existing human annotations are immutable')
    root=tk.Tk()
    root.title('PRTS I0 三张原画身份补标')
    ttk.Label(root,text='按每张图从左到右填写全部卡位。可辨认的请选干员或道具并填画面名称；不确定留空。').pack(padx=10,pady=5)
    ttk.Label(root,text='图库原图来自 11 月 26 日和 27 日的两局。仅在能确认时选择与图库来源不同对局。').pack(padx=10,pady=3)
    tabs=ttk.Notebook(root)
    tabs.pack(padx=8,pady=4)
    fields=[]
    origins={seq:tk.StringVar(value=ORIGINS[0]) for seq,_,_ in PICKS}
    for sample in task['frames']:
        tab=ttk.Frame(tabs)
        tabs.add(tab,text=sample['title'])
        resource_sample()
        with Image.open(image_for(sample)) as image:
            image.thumbnail((900,510))
            preview=ImageTk.PhotoImage(image)
        picture=ttk.Label(tab,image=preview)
        picture.image=preview
        picture.pack()
        row=ttk.Frame(tab)
        row.pack(pady=4)
        for slot in sample['slots']:
            column=ttk.Frame(row,padding=4)
            column.pack(side='left')
            kind,name=tk.StringVar(value=KINDS[0]),tk.StringVar()
            ttk.Label(column,text=f'第 {slot} 槽').pack()
            ttk.Combobox(column,textvariable=kind,values=KINDS,state='readonly',width=12).pack()
            ttk.Entry(column,textvariable=name,width=17).pack()
            fields.append((sample,slot,kind,name))
        ttk.Combobox(tab,textvariable=origins[sample['sequence']],values=ORIGINS,state='readonly',width=25).pack(pady=4)

    def save():
        records=[]
        for sample,slot,kind,name in fields:
            selected=kind.get()
            value=name.get().strip()
            if (selected==KINDS[0])==bool(value):
                messagebox.showerror('检查标注',f"{sample['title']}第 {slot} 槽请同时填写类别和名称，或保持不确定且留空。")
                return
            records.append({'sequence':sample['sequence'],'frame':sample['frame'],'sha256':sample['sha256'],
                            'slot':slot,'kind':selected,'name':value or None})
        try:
            write(LABELS,{'schema_version':1,'annotation_source':'local_human_blinded_relabel',
                          'task_sha256':sha(TASK),'utc':datetime.now(timezone.utc).isoformat(),
                          'sessions':{seq:value.get() for seq,value in origins.items()},'slots':records})
        except OSError as error:
            messagebox.showerror('无法保存',str(error))
            return
        root.destroy()

    ttk.Button(root,text='保存三张标注',command=save).pack(pady=7)
    root.mainloop()
    return 0 if LABELS.is_file() else 3


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=('prepare','annotate'))
    args=parser.parse_args()
    configure_process()
    resource_sample()
    if args.action=='prepare':
        prepare()
    else:
        raise SystemExit(annotate())
