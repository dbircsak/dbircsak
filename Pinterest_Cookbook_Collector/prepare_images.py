"""Create consistently sized JPEG copies of selected recipe images."""
import argparse
import hashlib
import json
import warnings
from pathlib import Path
from PIL import Image, ImageOps, UnidentifiedImageError

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}

def prepare(source, target, width, height):
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(source) as opened:
            opened.seek(0)
            image = ImageOps.exif_transpose(opened)
            original_size = image.size
            # Flatten transparent images against white before conversion.
            if image.mode in ("RGBA", "LA") or "transparency" in image.info:
                rgba = image.convert("RGBA")
                background = Image.new("RGB", rgba.size, "white")
                background.paste(rgba, mask=rgba.getchannel("A"))
                image = background
            else:
                image = image.convert("RGB")
            image = ImageOps.fit(image, (width, height), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".tmp")
            image.save(tmp, format="JPEG", quality=90, subsampling=0, dpi=(300, 300), optimize=True)
            tmp.replace(target)
            return original_size

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("cookbook_data/candidate_images"))
    parser.add_argument("--output", type=Path, default=Path("cookbook_data/prepared_images"))
    parser.add_argument("--width", type=int, default=1200)
    parser.add_argument("--height", type=int, default=900)
    args = parser.parse_args()
    if args.width < 1 or args.height < 1: parser.error("Dimensions must be positive")
    if args.input.resolve() == args.output.resolve() or args.output.resolve().is_relative_to(args.input.resolve()):
        parser.error("Output must be separate from the input folder")
    if not args.input.is_dir(): parser.error("Input folder does not exist")
    report = []
    for source in sorted(args.input.rglob("*")):
        if not source.is_file() or source.suffix.lower() not in EXTENSIONS: continue
        relative = source.relative_to(args.input)
        suffix = hashlib.sha256(str(relative).encode("utf8")).hexdigest()[:8]
        target = args.output / relative.parent / (source.stem + "-" + suffix + ".jpg")
        try:
            original = prepare(source, target, args.width, args.height)
            scale = max(args.width / original[0], args.height / original[1])
            report.append({"source": str(relative), "output": str(target.relative_to(args.output)), "original_size": list(original), "output_size": [args.width,args.height], "upscaled": scale > 1})
            print(("UPSCALED " if scale > 1 else "SAVED ") + str(target))
        except (OSError, ValueError, Image.DecompressionBombWarning, Image.DecompressionBombError) as e:
            report.append({"source": str(relative), "error": str(e)})
            print("REVIEW", relative, str(e))
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "image_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Processed {len(report)} image(s). Originals remain in {args.input}.")

if __name__ == "__main__": main()
