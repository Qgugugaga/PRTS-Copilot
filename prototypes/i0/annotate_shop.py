"""Local static screenshot annotation. No game input or network access."""
import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path


def rectangle(start, end, scale, width, height):
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError("Invalid preview scale")
    x0, x1 = sorted((round(start[0] / scale), round(end[0] / scale)))
    y0, y1 = sorted((round(start[1] / scale), round(end[1] / scale)))
    rect = [max(0, min(width, x0)), max(0, min(height, y0)),
            max(0, min(width, x1)), max(0, min(height, y1))]
    validate_rect(rect, width, height)
    return rect


def validate_rect(rect, width, height):
    if len(rect) != 4 or any(type(v) is not int for v in rect):
        raise ValueError("ROI must contain four integer pixel coordinates")
    x0, y0, x1, y1 = rect
    if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
        raise ValueError("ROI is empty or outside image bounds")


def validate_annotation(data):
    if data.get("schema_version") != 1:
        raise ValueError("Unsupported annotation schema")
    width, height = data["image_size"]
    if any(type(v) is not int or v <= 0 for v in (width, height)):
        raise ValueError("Invalid image size")
    validate_rect(data["content_rect"], width, height)
    if not data["cards"]:
        raise ValueError("At least one visible shop card must be annotated")
    if [c["slot"] for c in data["cards"]] != list(range(1, len(data["cards"]) + 1)):
        raise ValueError("Slots must be unique and ordered from one")
    cx0, cy0, cx1, cy1 = data["content_rect"]
    for card in data["cards"]:
        validate_rect(card["rect"], width, height)
        x0, y0, x1, y1 = card["rect"]
        if not (cx0 <= x0 < x1 <= cx1 and cy0 <= y0 < y1 <= cy1):
            raise ValueError("Card must be inside game content rectangle")


NUMERIC_FIELDS = {'funds','round','dispatch_level','recruit_cost','covenant_stacks','refresh_cost'}


def validate_numeric_annotation(data):
    from text_fields import parse_unsigned

    if data.get('schema_version') != 1 or not data['fields']:
        raise ValueError('At least one verified numeric field is required')
    width,height=data['image_size']
    for item in data['fields']:
        validate_rect(item['rect'],width,height)
        if (item['field'] not in NUMERIC_FIELDS or type(item['value']) is not int
                or parse_unsigned(item['visible_text'])!=item['value']):
            raise ValueError('Invalid numeric field label or value')


def main():
    import tkinter as tk
    from tkinter import messagebox, simpledialog
    from PIL import Image, ImageTk

    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument('--numeric',action='store_true',help='Annotate a separate numeric ground-truth file')
    args = parser.parse_args()
    directory = args.directory.resolve()
    image_path = directory / "first.bmp"
    if args.numeric and not directory.is_relative_to(Path(__file__).resolve().parents[2]/'private/i0'):
        parser.error('Numeric labels are only supported under private/i0')
    output_path = directory / ('numeric_annotation.json' if args.numeric else 'annotation.json')
    if output_path.exists():
        raise SystemExit("Annotation already exists; existing annotations are never overwritten")
    meta = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    with Image.open(image_path) as source:
        source.load()
        picture = source.convert("RGB")
    width, height = picture.size
    data = {"schema_version": 1, "image": "first.bmp",
            "image_sha256": hashlib.sha256(image_path.read_bytes()).hexdigest(),
            "image_size": [width, height], "capture_epoch": meta["capture_epoch"],
            "session_id": directory.name, "scene": "shop",
            "scene_source": "user_confirmation", "annotation_source": "local_human",
            "game_version": None, "split": "calibration_candidate",
            "content_rect": None, "cards": []}
    window = tk.Tk()
    window.title("PRTS I0 本地静态标注 — 不控制游戏")
    scale = min(1, (window.winfo_screenwidth() - 100) / width,
                (window.winfo_screenheight() - 220) / height)
    preview = ImageTk.PhotoImage(picture.resize((int(width * scale), int(height * scale))))
    if args.numeric:
        data['fields']=[]
        title="请拖框只圈数字本身。随后填写该数字的含义和画面中真实显示的值；不确定请跳过。"
        start_hint="字段示例：资金、回合、调度等级、招募费、盟约层数、刷新费"
    else:
        title="静态样本：先框出游戏内容区（排除模拟器边框），再从左到右逐张框完整商店卡片。\n卡片名称可留空。图片仅保存在本机。"
        start_hint="第1步：按住左键拖动，框出整个游戏内容区域"
    tk.Label(window,text=title,justify="left").pack()
    status = tk.StringVar(value=start_hint)
    tk.Label(window, textvariable=status).pack()
    canvas = tk.Canvas(window, width=preview.width(), height=preview.height(), highlightthickness=0)
    canvas.pack()
    canvas.create_image(0, 0, anchor="nw", image=preview)
    selections = []
    start = None
    current = None

    def press(event):
        nonlocal start, current
        start = (event.x, event.y)
        current = canvas.create_rectangle(event.x, event.y, event.x, event.y, outline="yellow", width=2)

    def drag(event):
        if start is not None:
            canvas.coords(current, *start, event.x, event.y)

    def release(event):
        nonlocal start, current
        if start is None:
            return
        try:
            rect = rectangle(start, (event.x, event.y), scale, width, height)
            if args.numeric:
                from text_fields import parse_unsigned

                names={'资金':'funds','回合':'round','调度等级':'dispatch_level','招募费':'recruit_cost',
                       '盟约层数':'covenant_stacks','刷新费':'refresh_cost'}
                field=simpledialog.askstring('字段含义','请选择并输入：'+'、'.join(names),parent=window)
                if field is None:
                    canvas.delete(current); return
                if field.strip() not in names:
                    raise ValueError('请填写列出的单个字段含义')
                visible=simpledialog.askstring('数值真值','请填可见数字（不要猜测或加入单位）',parent=window)
                if visible is None:
                    canvas.delete(current); return
                actual=parse_unsigned(visible)
                if actual is None:
                    raise ValueError('请输入明确可见的非负整数')
                data['fields'].append({'field':names[field.strip()],'visible_text':visible.strip(),'value':actual,'rect':rect})
                selections.append(current)
                status.set(f"已标 {len(data['fields'])} 个数字区域，可继续标注或保存退出")
                return
            if data["content_rect"] is None:
                data["content_rect"] = rect
                canvas.itemconfigure(current, outline="cyan")
            else:
                cx0, cy0, cx1, cy1 = data["content_rect"]
                if not (cx0 <= rect[0] < rect[2] <= cx1 and cy0 <= rect[1] < rect[3] <= cy1):
                    raise ValueError("卡片框必须位于游戏内容区域内")
                name = simpledialog.askstring("人工标注卡片", "输入画面显示的卡片名称（干员或其他商品）；不确定请留空：", parent=window)
                if name is None:
                    canvas.delete(current)
                    return
                data["cards"].append({"slot": len(data["cards"]) + 1, "rect": rect,
                    "display_name": name.strip() or None, "operator_id": None,
                    "state": "human_named" if name.strip() else "unknown"})
            selections.append(current)
            status.set(f"已标 {len(data['cards'])} 张卡；继续框下一张，全部完成后点击保存退出")
        except ValueError as error:
            canvas.delete(current)
            messagebox.showerror("框选无效", str(error), parent=window)
        finally:
            start = current = None

    def undo():
        if selections:
            canvas.delete(selections.pop())
            if args.numeric:
                data['fields'].pop()
                status.set(f"已标 {len(data['fields'])} 个数字区域")
                return
            if data["cards"]:
                data["cards"].pop()
            else:
                data["content_rect"] = None
            status.set(f"已标 {len(data['cards'])} 张卡；游戏区域{'已选' if data['content_rect'] else '待选'}")

    def save():
        try:
            if args.numeric:
                validate_numeric_annotation(data)
            else:
                validate_annotation(data)
            data["annotated_at_utc"] = datetime.now(timezone.utc).isoformat()
            with output_path.open("x", encoding="utf-8") as stream:
                json.dump(data, stream, ensure_ascii=False, indent=2)
        except (ValueError, TypeError, OSError) as error:
            messagebox.showerror("未保存", str(error), parent=window)
            return
        window.destroy()

    canvas.bind("<ButtonPress-1>", press)
    canvas.bind("<B1-Motion>", drag)
    canvas.bind("<ButtonRelease-1>", release)
    buttons = tk.Frame(window)
    buttons.pack()
    tk.Button(buttons, text="撤销上一个框", command=undo).pack(side="left", padx=8)
    tk.Button(buttons, text="保存并退出", command=save).pack(side="left", padx=8)
    tk.Button(buttons, text="退出（不保存）", command=window.destroy).pack(side="left", padx=8)
    window.mainloop()


if __name__ == "__main__":
    main()
