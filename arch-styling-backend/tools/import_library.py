"""Import the client's brow library (05-assets/brow-styles) into the backend.

    python tools/import_library.py "<handoff>/05-assets/brow-styles"

1. Writes app/catalogue/data/library_manifest.csv from the client's
   ARCH_Brow_Library_Manifest_v2.csv (source=client, 252 images x 2 sizes).
2. Copies the WebP files into ARCH_LIBRARY_DIR (default <repo>/library, tracked in git), keeping
   the client's relative paths (v1/<finish>/<tone>/ARCH_..._1254.webp).

The images are used three ways:
- served to the app at /library/<path> when no CDN is configured;
- cropped into screen-29 tiles (whole brow plus a sliver of lid and lash);
- as the real photographed hair for the try-on render on her own face.

Re-run it when the client refreshes images under the same names.
"""
import csv
import os
import shutil
import sys

os.environ.setdefault("ARCH_ENV", "dev")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import config  # noqa: E402

COLUMNS = ["version", "finish", "tone", "style", "intensity", "size", "path", "source"]


def main(src):
    manifest = os.path.join(src, "ARCH_Brow_Library_Manifest_v2.csv")
    if not os.path.exists(manifest):
        sys.exit(f"not found: {manifest}")
    rows, copied, missing = [], 0, []
    dest = config.LIBRARY_DIR
    with open(manifest, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            for size, col in (("1254", "full_1254"), ("512", "thumb_512")):
                path = r[col].strip()
                version = path.split("/", 1)[0]
                rows.append({"version": version, "finish": r["finish"].lower(), "tone": r["tone"].lower(),
                             "style": r["style"].lower(), "intensity": r["intensity"].lower(),
                             "size": size, "path": path, "source": "client"})
                s, d = os.path.join(src, path), dest / path
                if not os.path.exists(s):
                    missing.append(path)
                    continue
                d.parent.mkdir(parents=True, exist_ok=True)
                if not d.exists() or os.path.getsize(d) != os.path.getsize(s) or \
                        os.path.getmtime(d) < os.path.getmtime(s):
                    shutil.copy2(s, d)
                    copied += 1
    config.LIBRARY_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with open(config.LIBRARY_MANIFEST, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    # tile crops and hair textures are rebuilt from the new images
    for cache in ("_tiles", "_textures", "_previews"):
        shutil.rmtree(config.LIBRARY_CACHE_DIR / cache, ignore_errors=True)
    print(f"manifest: {len(rows) // 2} images ({len(rows)} rows) -> {config.LIBRARY_MANIFEST}")
    print(f"copied {copied} files into {dest}; missing {len(missing)}")
    for m in missing[:10]:
        print("  missing", m)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
