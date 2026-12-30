"""Pair the Wix and public site captures for human review. Requires Pillow."""
import argparse
import json
from pathlib import Path

from PIL import Image

from site_review import DEVICES, REVIEW_IMAGES


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('captures', type=Path)
    cli.add_argument('output', type=Path)
    args = cli.parse_args()
    args.output.mkdir(exist_ok=False)
    times = json.loads((args.captures / 'capture-times.json').read_text())
    reviewed = {}
    for asset in sorted(REVIEW_IMAGES):
        filename = Path(asset).name
        device, section = Path(filename).stem.removeprefix('review-').split('-', 1)
        if device not in DEVICES:
            raise ValueError('Unexpected capture device')
        sample = 'home-en' if section in ('header', 'footer') else section
        suffix = '-footer.jpg' if section == 'footer' else '.jpg'
        pair = []
        capture_times = []
        for site in ('wix', 'main'):
            key = f'{device}-{sample}-{site}'
            with Image.open(args.captures / (key + suffix)) as original:
                w, h = (389, 843) if device == 'mobile' else (1440, 900)
                if original.width < w or original.height < h:
                    raise ValueError(f'Capture is smaller than the intended comparison: {key}')
                pair.append(original.crop((0, 0, w, 100 if section == 'header' else h)).convert('RGB'))
            capture_times.append(times[key])
        w, h = pair[0].size
        result = Image.new('RGB', (w * 2 + 4, h), '#cccccc')
        result.paste(pair[0])
        result.paste(pair[1], (w + 4, 0))
        result.thumbnail((1250, 900))
        result.save(args.output / filename, quality=68, method=6)
        reviewed[f'{device}-{section}'] = max(capture_times)
    (args.output / 'capture-times.json').write_text(json.dumps(reviewed, indent=2) + '\n')


if __name__ == '__main__':
    main()
