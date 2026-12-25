"""tmux pipe-pane 的另一头：把一个终端的原始输出存成分段文件，供网页重放。

    recorder.py 目录

写满一段换下一段，只留最近几段，所以刷屏的程序也撑不满硬盘。
"""
import os
import sys

SEGMENT, KEEP = 2 * 1024 * 1024, 3


def main(directory):
    # 重启后接着录：旧的几段还在，从下一段写起
    n = max((int(name) for name in os.listdir(directory) if name.isdigit()), default=-1) + 1
    size = 0
    out = None
    while data := os.read(0, 65536):
        if out is None or size > SEGMENT:
            if out is not None:
                os.close(out)
                n, size = n + 1, 0
            out = os.open(f"{directory}/{n:08d}", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            for name in os.listdir(directory):
                if name.isdigit() and int(name) <= n - KEEP:
                    os.unlink(f"{directory}/{name}")
        view = memoryview(data)
        while view:
            view = view[os.write(out, view):]
        size += len(data)


main(sys.argv[1])
