"""tmux 窗口里的分格：读懂布局，算出分匀以后的样子。只算，不碰 tmux。

tmux 自己的 select-layout -E 不够用：这一排要是已经匀了，新版会接着去动外面那一层；旧版把除不尽的几列全给最后一格。
"""

import json
import re

CELL = re.compile(r"(?P<w>\d+)x(?P<h>\d+),(?P<x>\d+),(?P<y>\d+)(?:,(?P<pane>\d+))?(?P<inside>[\[{])?|(?P<end>[\]}])")


def read(layout):
    """布局 → 一棵树，用的是 tmux 3.8 那种 JSON 的写法：t 是 h 左右、v 上下、p 窗格，c 是里面的，I 是窗格编号。

    以前的写法是 `d0b3,119x51,0,0{59x51,0,0,1,59x51,60,0,2}`，花括号是左右，方括号是上下。"""
    if layout.startswith("{"):
        return json.loads(layout)["L"]

    def cell(m):
        if m["end"]:
            return "]}"
        box = ",".join(f'"{k}":{m[k]}' for k in "whxy")
        kind = {"{": '"t":"h","c":[', "[": '"t":"v","c":['}.get(m["inside"])
        return f"{{{box},{kind}" if kind else f'{{{box},"t":"p","I":"%{m["pane"]}"}}'
    return json.loads(CELL.sub(cell, layout.partition(",")[2]))


def write(tree, like):
    """树 → 布局，写法和 like 一样。"""
    if like.startswith("{"):
        return json.dumps({**json.loads(like), "L": tree}, separators=(",", ":"))

    def cell(c):
        box = f"{c['w']}x{c['h']},{c['x']},{c['y']}"
        if c["t"] == "p":
            return f"{box},{c['I'][1:]}"
        return box + "{["[c["t"] == "v"] + ",".join(map(cell, c["c"])) + "}]"[c["t"] == "v"]
    text, check = cell(tree), 0
    for byte in text.encode():  # tmux 的校验和
        check = ((check >> 1) + ((check & 1) << 15) + byte) & 0xFFFF
    return f"{check:04x},{text}"


def inside(cell):
    return [c for c in cell.get("c", ()) if "z" not in c]  # 有 z 的浮在上面，不占地方


def panes(cell):
    return [cell["I"]] if cell["t"] == "p" else [p for c in inside(cell) for p in panes(c)]


def row_of(cell, pane):
    """直接装着这一格的那一排（或一列）；整个窗口就它一格的话是 None。"""
    return next((found for c in inside(cell) if (found := cell if c.get("I") == pane else row_of(c, pane))), None)


def row_with(cell, kind, names):
    """方向是 kind、里面正好是这些窗格的那一排。"""
    if cell["t"] == kind and panes(cell) == names:
        return cell
    return next((found for c in inside(cell) if (found := row_with(c, kind, names))), None)


def spread(cell, kinds):
    """把这一层和里面方向属于 kinds 的都分匀。大小变了，里面的位置跟着挪。"""
    kids = inside(cell)
    if not kids:
        return
    size, at, other, across = ("w", "x", "h", "y") if cell["t"] == "h" else ("h", "y", "w", "x")
    if cell["t"] in kinds:
        each, more = divmod(cell[size] - len(kids) + 1, len(kids))  # 每两格之间有一条线
        for i, kid in enumerate(kids):
            kid[size] = each + (i < more)
    start = cell[at]
    for kid in kids:
        kid[at], kid[across], kid[other] = start, cell[across], cell[other]
        start += kid[size] + 1
        spread(kid, kinds)


def fits(cell):
    return cell["w"] > 0 and cell["h"] > 0 and all(map(fits, inside(cell)))


def even(layout, pick=lambda tree: tree, kinds="hv"):
    """分匀以后的布局。pick 从整棵树里挑出要分的那一层；没什么可分、已经匀了、或者太挤分不开，就是 None。"""
    tree = read(layout)
    if cell := pick(tree):
        spread(cell, kinds)
        if fits(tree) and tree != read(layout):
            return write(tree, layout)
    return None
