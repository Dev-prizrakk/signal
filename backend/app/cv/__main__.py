import argparse
import json
from pathlib import Path
import sys

import cv2

from . import analyze_pair, PairConfig
from .detection import read_image, write_image


from ..pairing import pair_files
from ..pair_reports import write_batch_reports


def _read_pair(ref, cur):
    images = []
    for path in (ref, cur):
        image = read_image(path)
        if image is None:
            raise ValueError(f"Unable to decode image: {path}")
        images.append(image)
    return images


def _visualize(ref, result):
    image = result.cur_aligned.copy() if result.cur_aligned is not None else ref.copy()
    colors = {"OK": (72, 179, 56), "WARNING": (38, 199, 255),
              "ALERT": (55, 55, 240), "NOT_FOUND": (160, 160, 160)}
    for light in result.lights:
        x, y, w, h = light.cur_box or light.ref_box
        color = colors[light.status]
        cv2.rectangle(image, (x, y), (x+w, y+h), color, 2)
        label = f"{light.id} {light.status}" + (f" {light.defect}" if light.defect else "")
        cv2.putText(image, label, (x, max(y-5, 14)), cv2.FONT_HERSHEY_SIMPLEX, .46, color, 1, cv2.LINE_AA)
    return image


def _batch(pairs, output, cfg, *, ru=False):
    results = []
    failures = 0
    for name, ref, cur in pairs:
        entry = dict(name=name, ref=str(ref), cur=str(cur))
        try:
            images = _read_pair(ref, cur)
            entry.update(analyze_pair(*images, cfg).to_dict())
        except (OSError, ValueError) as error:
            entry["error"] = str(error)
            failures += 1
        results.append(entry)
    write_batch_reports(output, results, ru=ru)
    print(f"{len(pairs)} pairs, {failures} errors, {output}")
    return int(bool(failures))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare traffic lights in reference and current camera frames")
    parser.add_argument("ref", nargs="?", type=Path)
    parser.add_argument("cur", nargs="?", type=Path)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--viz", type=Path)
    parser.add_argument("--batch", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--ru", action="store_true")
    args = parser.parse_args(argv)
    if args.batch:
        if not args.batch.is_dir() or (not args.dry_run and not args.out) or any((args.ref, args.cur, args.json, args.viz)):
            parser.error("Use --batch <existing folder> --out results.csv")
    elif not args.ref or not args.cur or args.out or args.dry_run or args.ru:
        parser.error("Use ref.jpg cur.jpg [--json out.json] [--viz out.jpg]")
    try:
        if args.batch:
            if args.out and args.out.suffix.lower() != ".csv":
                parser.error("--out must end in .csv")
            pairs = pair_files(args.batch, warn=lambda warning: print(warning, file=sys.stderr))
            if not pairs:
                raise ValueError(f"No reference/current pairs in {args.batch}")
            if args.dry_run:
                for name, ref, cur in pairs:
                    print(f"{name}\t{ref}\t{cur}")
                return 0
            return _batch(pairs, args.out, PairConfig.from_yaml(), ru=args.ru)
        cfg = PairConfig.from_yaml()
        ref, cur = _read_pair(args.ref, args.cur)
        result = analyze_pair(ref, cur, cfg)
        output = json.dumps(result.to_dict(), ensure_ascii=False, indent=2)
        if args.json:
            args.json.write_text(output + "\n", encoding="utf-8")
        else:
            encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
            print(output.encode(encoding, errors="backslashreplace").decode(encoding))
        if args.viz:
            write_image(args.viz, _visualize(ref, result))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
