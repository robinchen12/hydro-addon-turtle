#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把截图里黑边（Xvfb 根窗口背景）裁掉，只保留实际窗口区域。

用法：crop_shot.py <shot.png>
"""
import sys
from PIL import Image

path = sys.argv[1] if len(sys.argv) > 1 else 'out.png'

try:
    im = Image.open(path).convert('RGB')
except Exception:
    sys.exit(0)

gray = im.convert('L')
mask = gray.point(lambda v: 255 if v > 8 else 0)
bbox = mask.getbbox()
if bbox:
    pad = 4
    left, top, right, bottom = bbox
    left = max(0, left - pad)
    top = max(0, top - pad)
    right = min(im.width, right + pad)
    bottom = min(im.height, bottom + pad)
    if (left, top, right, bottom) != (0, 0, im.width, im.height):
        im.crop((left, top, right, bottom)).save(path)
