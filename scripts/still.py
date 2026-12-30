# -*- coding: utf-8 -*-
"""
Preview key moments without rendering the whole clip. 不渲染整片，先出关键时刻预览拼图。

  python3 still.py <render_script.py> <out.jpg> 0.6,1.8,3.2

The script must expose frame(t). Grid of 5 per row; red number = output second.
"""
import importlib.util
import sys

import cv2
import numpy as np

spec = importlib.util.spec_from_file_location('r', sys.argv[1])
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)

ims = []
for t in map(float, sys.argv[3].split(',')):
    im = r.frame(t)[:, :, :3].copy()
    cv2.putText(im, f'{t:.2f}', (20, 1890), 0, 2, (0, 0, 255), 4)
    ims.append(cv2.resize(im, (432, 768), interpolation=cv2.INTER_AREA))
rows = [np.hstack(ims[i:i + 5] + [np.zeros_like(ims[0])] * (5 - len(ims[i:i + 5]))) for i in range(0, len(ims), 5)]
cv2.imwrite(sys.argv[2], np.vstack(rows))
print('wrote', sys.argv[2])
