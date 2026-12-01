#!/usr/bin/env python3
"""STARFRONT pilot asset auto-release (r4 line).

Takes images dropped into  starfront-world-assets/incoming/pilots/<pilotId>/[<category>/]<file>
(png / jpg / jpeg / webp), and for each one:
  - converts it to WebP (max height 1600 px, quality 90) into releases/r4/assets/pilots/<pilotId>/<assetId>.webp
  - makes two thumbnails: card 300x400 and square 192x192 (releases/r4/assets/thumbs/<pilotId>/)
  - adds or replaces the record in releases/r4/galleries/<pilotId>.json (cdnStatus VERIFIED, sha256)
  - updates galleries/index.json, profiles/index.json and manifest.json counts
  - deletes the incoming file
It also backfills missing thumbnails for every existing image (idempotent).

assetId = file name without extension, lower case, spaces -> "-". Same name again = replace.
Category = the sub-folder name if there is one, else "base".

Exit code 0 always when the run is valid; prints CHANGED=1 or CHANGED=0 on the last line.
"""
import argparse, hashlib, json, os, re, sys
from datetime import date
from PIL import Image

IMG_EXT = {'.png', '.jpg', '.jpeg', '.webp'}
MAX_H = 1600
CARD = (300, 400)
SQUARE = (192, 192)


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def slug(s):
    s = re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')
    return s or 'image'


def load(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def save(path, data):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write('\n')


def crop_to(img, w, h, top_bias):
    W, H = img.size
    r = max(w / W, h / H)
    img = img.resize((max(w, round(W * r)), max(h, round(H * r))), Image.LANCZOS)
    W, H = img.size
    left = (W - w) // 2
    top = int((H - h) * top_bias)
    return img.crop((left, top, left + w, top + h))


def make_thumbs(root, pid, asset_id, src_path):
    img = Image.open(src_path).convert('RGB')
    out = {}
    for kind, (w, h), bias in (('card', CARD, 0.2), ('square', SQUARE, 0.12)):
        rel = f'assets/thumbs/{pid}/{asset_id}-{kind}.webp'
        os.makedirs(os.path.dirname(f'{root}/{rel}'), exist_ok=True)
        crop_to(img, w, h, bias).save(f'{root}/{rel}', 'WEBP', quality=78, method=6)
        out[kind] = {'cdnPath': rel, 'width': w, 'height': h, 'sha256': sha256(f'{root}/{rel}')}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--release-root', default='starfront-world-assets/releases/r4')
    ap.add_argument('--incoming', default='starfront-world-assets/incoming/pilots')
    ap.add_argument('--release-label', default='')
    a = ap.parse_args()
    root = a.release_root
    changed = False
    summary = []

    # 1) new / replaced images
    if os.path.isdir(a.incoming):
        for pid in sorted(os.listdir(a.incoming)):
            pdir = os.path.join(a.incoming, pid)
            if not os.path.isdir(pdir) or pid.startswith('.'):
                continue
            pid = slug(pid)
            gpath = f'{root}/galleries/{pid}.json'
            gal = load(gpath) or {'schemaVersion': 'starfront-r4-gallery-v1', 'pilotId': pid, 'status': 'READY',
                                   'sourceManifest': None, 'sourceRecordCount': 0, 'verifiedImageCount': 0, 'images': []}
            for dirpath, _, files in os.walk(pdir):
                rel_dir = os.path.relpath(dirpath, pdir)
                category = 'base' if rel_dir == '.' else slug(rel_dir.split(os.sep)[0])
                for fn in sorted(files):
                    stem, ext = os.path.splitext(fn)
                    if ext.lower() not in IMG_EXT:
                        continue
                    src = os.path.join(dirpath, fn)
                    asset_id = slug(stem)
                    if not asset_id.startswith(pid + '-'):
                        asset_id = f'{pid}-{asset_id}'
                    rel = f'assets/pilots/{pid}/{asset_id}.webp'
                    os.makedirs(os.path.dirname(f'{root}/{rel}'), exist_ok=True)
                    img = Image.open(src).convert('RGB')
                    if img.height > MAX_H:
                        img = img.resize((round(img.width * MAX_H / img.height), MAX_H), Image.LANCZOS)
                    img.save(f'{root}/{rel}', 'WEBP', quality=90, method=6)
                    digest = sha256(f'{root}/{rel}')
                    rec = next((r for r in gal['images'] if r.get('assetId') == asset_id), None)
                    if rec is None:
                        rec = {'assetId': asset_id, 'order': len(gal['images']) + 1}
                        gal['images'].append(rec)
                        action = 'thêm'
                    else:
                        action = 'thay'
                    rec.update({'filename': f'{asset_id}.webp', 'category': category,
                                'sourceApprovalStatus': 'AUTO_RELEASE_UPLOAD', 'expectedSha256': digest,
                                'width': img.width, 'height': img.height, 'cdnStatus': 'VERIFIED', 'cdnPath': rel,
                                'thumbnails': make_thumbs(root, pid, asset_id, f'{root}/{rel}')})
                    rec.setdefault('batch', None)
                    rec.setdefault('description', None)
                    os.remove(src)
                    changed = True
                    summary.append(f'{action} {pid}/{asset_id} ({category}, {img.width}x{img.height})')
            n = len(gal['images'])
            gal['sourceRecordCount'] = max(gal.get('sourceRecordCount') or 0, n)
            gal['verifiedImageCount'] = sum(1 for r in gal['images'] if r.get('cdnStatus') == 'VERIFIED')
            save(gpath, gal)

    # 2) backfill thumbnails for every existing image
    for g in sorted(os.listdir(f'{root}/galleries')):
        if not g.endswith('.json') or g == 'index.json':
            continue
        gpath = f'{root}/galleries/{g}'
        gal = load(gpath)
        dirty = False
        for rec in gal['images']:
            src = f"{root}/{rec.get('cdnPath', '')}"
            thumbs = rec.get('thumbnails') or {}
            ok = all(k in thumbs and os.path.exists(f"{root}/{thumbs[k]['cdnPath']}") for k in ('card', 'square'))
            if not ok and os.path.exists(src):
                rec['thumbnails'] = make_thumbs(root, gal['pilotId'], rec['assetId'], src)
                dirty = True
                summary.append(f"thumbnail {gal['pilotId']}/{rec['assetId']}")
        if dirty:
            save(gpath, gal)
            changed = True

    # 3) indexes + manifest counts
    gindex = load(f'{root}/galleries/index.json')
    pindex = load(f'{root}/profiles/index.json')
    total = verified = 0
    known = {it['pilotId'] for it in gindex['items']}
    for g in sorted(os.listdir(f'{root}/galleries')):
        if not g.endswith('.json') or g == 'index.json':
            continue
        gal = load(f'{root}/galleries/{g}')
        pid = gal['pilotId']
        cnt = len(gal['images'])
        ver = sum(1 for r in gal['images'] if r.get('cdnStatus') == 'VERIFIED')
        total += cnt
        verified += ver
        if pid not in known:
            gindex['items'].append({'pilotId': pid, 'manifestPath': f'galleries/{pid}.json'})
        for it in gindex['items']:
            if it['pilotId'] == pid:
                it['sourceRecordCount'] = cnt
                it['verifiedImageCount'] = ver
        for it in pindex.get('entries', []):
            if it['pilotId'] == pid:
                it['availableGalleryImageCount'] = ver
    gindex['totalPilots'] = len(gindex['items'])
    gindex['totalSourceRecords'] = total
    gindex['verifiedImageCount'] = verified
    save(f'{root}/galleries/index.json', gindex)
    save(f'{root}/profiles/index.json', pindex)
    man = load(f'{root}/manifest.json')
    man['counts']['sourceGalleryArtworkRecords'] = total
    man['counts']['physicallyVerifiedGalleryArtwork'] = verified
    man['thumbnails'] = {'card': {'width': CARD[0], 'height': CARD[1]}, 'square': {'width': SQUARE[0], 'height': SQUARE[1]},
                         'field': 'images[].thumbnails', 'optional': True}
    if changed and a.release_label:
        man['releaseLabel'] = a.release_label
        man['updatedOn'] = date.today().isoformat()
    save(f'{root}/manifest.json', man)

    step = os.environ.get('GITHUB_STEP_SUMMARY')
    lines = [f'## Pilot assets: {len(summary)} thay đổi', ''] + [f'- {s}' for s in summary[:300]]
    lines.append(f'\nTổng ảnh: {total} (đã xác thực {verified})')
    if step:
        with open(step, 'a', encoding='utf-8') as f:
            f.write('\n'.join(lines) + '\n')
    print('\n'.join(lines))
    print(f'CHANGED={1 if changed else 0}')


if __name__ == '__main__':
    sys.exit(main())
