"""Local OCR and page segmentation. Source pages are always retained as fallback."""
import csv
import io
import os
import re
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter1d


def require_ocr(language):
    result = subprocess.run(['tesseract', '--list-langs'], check=True, capture_output=True, text=True)
    present = set(result.stdout.splitlines()[1:])
    missing = set(language.split('+')) - present
    if missing:
        raise RuntimeError(f'Chybí jazyk OCR: {", ".join(sorted(missing))}. Nainstalujte tesseract-ocr-ces a tesseract-ocr-eng.')


def recognize(image, language='ces+eng', psm=6):
    with tempfile.TemporaryDirectory(prefix='neon-ocr-') as tmp:
        path = Path(tmp) / 'region.png'; image.save(path)
        env = dict(os.environ, OMP_THREAD_LIMIT='1')
        result = subprocess.run(['tesseract', str(path), 'stdout', '-l', language,
                                 '--psm', str(psm), '-c', 'tessedit_create_tsv=1'], capture_output=True, text=True,
                                check=True, timeout=100, env=env)
    if not result.stdout.startswith('level\tpage_num\t'):
        raise RuntimeError('OCR nevrátilo očekávaný formát TSV.')
    lines = defaultdict(list); confidence = []
    for row in csv.DictReader(io.StringIO(result.stdout), delimiter='\t', quoting=csv.QUOTE_NONE):
        word = row.get('text', '').strip()
        if word and row.get('level') == '5':
            key = tuple(row[k] for k in ['block_num', 'par_num', 'line_num'])
            lines[key].append(word)
            confidence.append(float(row['conf']))
    return '\n'.join(' '.join(words) for words in lines.values()), round(float(np.median(confidence)), 1) if confidence else 0


def runs(mask):
    start = None
    for i, good in enumerate(mask):
        if good and start is None: start = i
        if start is not None and (not good or i == len(mask) - 1):
            end = i if not good else i + 1
            yield start, end
            start = None


def regions(image, max_depth=3):
    """Recursive whitespace cuts; no layout coordinates tied to a particular issue."""
    rgb = np.asarray(image.convert('RGB'))
    h, w = rgb.shape[:2]
    ink = np.min(rgb, axis=2) < 225
    outer = (int(w * .035), int(h * .035), int(w * .965), int(h * .965))

    def split(box, depth):
        x0, y0, x1, y1 = box; width, height = x1-x0, y1-y0
        if depth == max_depth or width < w*.23 or height < h*.15: return [box]
        sub = ink[y0:y1, x0:x1]
        choices = []
        for axis in (0, 1):
            density = gaussian_filter1d(sub.mean(axis=axis), sigma=1)
            extent = width if axis == 0 else height
            minimum = max(9, int((w if axis == 0 else h)*.004))
            for a, b in runs(density < .009):
                mid = (a+b)//2
                if b-a >= minimum and .20*extent < mid < .80*extent:
                    # Prefer a full-height column gutter to reading across unrelated ads.
                    score = (b-a)/extent * (1.3 if axis == 0 else 1)
                    choices.append((score, axis, mid))
        if not choices: return [box]
        _, axis, mid = max(choices)
        if axis == 0:
            a, b = (x0,y0,x0+mid,y1), (x0+mid,y0,x1,y1)
        else:
            a, b = (x0,y0,x1,y0+mid), (x0,y0+mid,x1,y1)
        return split(a,depth+1)+split(b,depth+1)
    return split(outer, 0)


def ocr_page(page, language, image_path, thumb_path):
    pix = page.get_pixmap(dpi=200, alpha=False)
    image = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
    image.save(image_path, format='WEBP', quality=86)
    thumb = image.copy(); thumb.thumbnail((320, 460)); thumb.save(thumb_path, format='WEBP', quality=78)
    # Whole-page search remains available even if segmentation fails.
    text, quality = recognize(image, language, 3)
    boxes = regions(image)
    return image, text, quality, boxes

