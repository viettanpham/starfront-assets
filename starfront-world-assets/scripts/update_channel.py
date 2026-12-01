#!/usr/bin/env python3
"""Point a dream_ace_v2 content channel at a release tag and keep a release history list.

Usage:
  update_channel.py --channel <path to channel json> --tag v4.2-assets-r4.2 --sha <commit sha>
                    [--release-root starfront-world-assets/releases/r4] [--counts-from <manifest.json>] [--note "..."]
  update_channel.py --channel <stable json> --copy-from <preview json> [--tag <tag in preview history>]
"""
import argparse, json, os
from datetime import date

REPO = 'viettanpham/starfront-assets'


def urls(sha, root):
    base = f'https://cdn.jsdelivr.net/gh/{REPO}@{sha}/{root.rstrip("/")}/'
    raw = f'https://raw.githubusercontent.com/{REPO}/{sha}/{root.rstrip("/")}/'
    return {'releaseBaseUrl': base, 'releaseManifestUrl': base + 'manifest.json',
            'rawReleaseBaseUrl': raw, 'rawReleaseManifestUrl': raw + 'manifest.json'}


def load(p, d=None):
    if not os.path.exists(p):
        return d
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def save(p, data):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write('\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--channel', required=True)
    ap.add_argument('--tag')
    ap.add_argument('--sha')
    ap.add_argument('--release-root', default='starfront-world-assets/releases/r4')
    ap.add_argument('--counts-from')
    ap.add_argument('--note', default='')
    ap.add_argument('--copy-from')
    a = ap.parse_args()

    ch = load(a.channel) or {'schemaVersion': 'starfront-content-channel-v2',
                             'channel': os.path.splitext(os.path.basename(a.channel))[0], 'history': []}
    ch.setdefault('history', [])

    if a.copy_from:
        src = load(a.copy_from)
        tag = a.tag or src['releaseTag']
        entry = next((h for h in src.get('history', []) if h['releaseTag'] == tag), None)
        if entry is None:
            raise SystemExit(f'tag {tag} not in {a.copy_from} history')
        for h in src.get('history', []):
            if not any(x['releaseTag'] == h['releaseTag'] for x in ch['history']):
                ch['history'].append(h)
    else:
        counts = (load(a.counts_from) or {}).get('counts', {}) if a.counts_from else {}
        entry = {'releaseTag': a.tag, 'releaseCommitSha': a.sha, 'releaseRoot': a.release_root,
                 'date': date.today().isoformat(), 'note': a.note,
                 'counts': {k: counts.get(k) for k in ('pilots', 'storyChapters', 'physicallyVerifiedGalleryArtwork') if k in counts},
                 **urls(a.sha, a.release_root)}
        ch['history'] = [h for h in ch['history'] if h['releaseTag'] != a.tag] + [entry]

    ch.update({k: entry[k] for k in entry if k not in ('note', 'counts', 'date')})
    ch['updatedAt'] = date.today().isoformat()
    ch['history'].sort(key=lambda h: h.get('date', ''))
    save(a.channel, ch)
    print(f"{a.channel} -> {entry['releaseTag']} ({entry['releaseCommitSha'][:7]})")


if __name__ == '__main__':
    main()
