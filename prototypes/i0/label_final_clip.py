"""Local raw-frame review before opening the sealed online trace."""
import argparse
import json
import sys
from pathlib import Path

from ocr_runtime_guard import configure_process, resource_sample
from online_probe import DIRECTED_SLOTS, FINAL, TARGET


def save_labels(folder, rows, epoch, marks, target, counts=None, identities=None):
    from operator_library import sha
    mark_names=('stable_first','change_first','stable_restored')
    if any(mark not in mark_names or not 0<=index<len(rows) for mark,index in marks.items()):
        raise ValueError('Markers must refer to actual saved frames')
    ordered=[marks[key] for key in mark_names if key in marks]
    if ordered!=sorted(set(ordered)):
        raise ValueError('Markers must be in order and distinct')
    if target not in ('unknown','seen','not_seen'):
        raise ValueError('Invalid target observation')
    result={'schema_version':1,'annotation_source':'local_human_raw_frames',
            'capture_epoch':epoch,'sequence_sha256':sha(folder/'sequence.csv'),
            'target':TARGET,'target_observation':target,
            'marks':{k:{'frame':rows[i][0],'sha256':sha(rows[i][2])} for k,i in marks.items()}}
    if counts is not None:
        result['stable_counts']=counts
        result['identity_observations']=identities
    with (folder/'final-human-labels.json').open('x',encoding='utf-8') as out:
        json.dump(result,out,ensure_ascii=False,indent=2)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--sequence',choices=DIRECTED_SLOTS)
    args=parser.parse_args()
    folder=FINAL.parent/args.sequence if args.sequence else FINAL
    configure_process()
    resource_sample()
    import tkinter as tk
    from tkinter import messagebox
    from PIL import Image, ImageTk
    from replay_sequence import timeline

    meta,rows,_=timeline(folder)
    if (folder/'final-human-labels.json').exists():
        raise FileExistsError('Annotation already frozen')
    root=tk.Tk()
    root.title('PRTS I0 原画标注')
    header=tk.Label(root,text='用滑条或左右键查看原画。能确认的首张稳定、变化、恢复分别点按钮标记，不确定可留空。')
    header.pack(padx=8,pady=5)
    preview=tk.Label(root)
    preview.pack()
    info=tk.Label(root)
    info.pack()
    marks={}
    i=tk.IntVar(value=0)
    target=tk.StringVar(value='unknown')
    counts=tk.StringVar()
    identities=tk.StringVar()
    if args.sequence:
        extras=tk.Frame(root)
        extras.pack(pady=3)
        tk.Label(extras,text='刷新前/后卡数，例如 4/4').pack(side='left')
        tk.Entry(extras,width=8,textvariable=counts).pack(side='left')
        tk.Label(extras,text='可选：恢复首帧角色，从左编号，如 2:霜叶,3:蛇屠箱').pack(side='left')
        tk.Entry(extras,width=24,textvariable=identities).pack(side='left')

    def display(*_):
        resource_sample()
        key,stamp,path,_=rows[i.get()]
        with Image.open(path) as image:
            image.thumbnail((850,480))
            preview.image=ImageTk.PhotoImage(image)
        preview.configure(image=preview.image)
        text=' / '.join(f'{k}={rows[v][0]}' for k,v in marks.items())
        info.configure(text=f'帧 {key}，{(stamp-rows[0][1])/1e9:.3f} 秒    {text}')

    bar=tk.Scale(root,from_=0,to=len(rows)-1,orient='horizontal',variable=i,command=display,length=720)
    bar.pack()
    root.bind('<Left>',lambda _:bar.set(max(0,i.get()-1)))
    root.bind('<Right>',lambda _:bar.set(min(len(rows)-1,i.get()+1)))
    actions=tk.Frame(root)
    actions.pack()

    def mark(key):
        marks[key]=i.get()
        display()

    for key,title in [('stable_first','开始稳定'),('change_first','可见变化'),('stable_restored','恢复稳定')]:
        tk.Button(actions,text=title,command=lambda key=key:mark(key)).pack(side='left',padx=4)
    for value,title in [('unknown','霜叶不确认'),('seen','看见霜叶'),('not_seen','未看见霜叶')]:
        tk.Radiobutton(actions,text=title,variable=target,value=value).pack(side='left')

    def save():
        try:
            raw_counts=counts.get().strip().split('/')
            if counts.get().strip() and (len(raw_counts)!=2 or any(piece and (not piece.isdecimal() or not 1<=int(piece)<=15) for piece in raw_counts)):
                raise ValueError('卡数填两项，例如 4/4，未知可留空')
            cardinalities={key:int(value) for key,value in zip(('stable_first','stable_restored'),raw_counts) if value}
            name_slots={}
            for raw in filter(None,identities.get().strip().replace('，',',').split(',')):
                slot,sep,name=raw.strip().replace('：',':').partition(':')
                if not sep or not slot.isdecimal() or not 1<=int(slot)<=15 or not name.strip() or slot in name_slots:
                    raise ValueError('角色填写格式为 2:角色名,3:角色名')
                name_slots[slot]=name.strip()
            save_labels(folder,rows,meta['capture_epoch'],marks,target.get(),cardinalities,name_slots)
        except (OSError,ValueError) as error:
            messagebox.showerror('无法保存',str(error))
        else:
            root.destroy()

    tk.Button(actions,text='保存标注',command=save).pack(side='left',padx=4)
    display()
    root.mainloop()
    return 0 if (folder/'final-human-labels.json').is_file() else 3


if __name__=='__main__':
    sys.exit(main())
