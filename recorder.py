"""tmux pipe-pane 的另一头：把一个终端的原始输出存成分段文件，供网页重放。

    recorder.py 目录

写满一段换下一段，只留最近几段，所以刷屏的程序也撑不满硬盘。
"""
import os
import sys

SEGMENT, KEEP = 2 * 1024 * 1024, 3


def main(directory):
    n = size = 0
    out = None
    while data := os.read(0, 65536):
        if out is None or size > SEGMENT:
            if out is not None:
                os.close(out)
                n, size = n + 1, 0
            out = os.open(f"{directory}/{n:08d}", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            if n >= KEEP:
                os.unlink(f"{directory}/{n - KEEP:08d}")
        view = memoryview(data)
        while view:
            view = view[os.write(out, view):]
        size += len(data)


main(sys.argv[1])
