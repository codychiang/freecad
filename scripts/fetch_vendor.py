"""下載 three.js 到 static/vendor，讓程式可完全離線執行。"""
import io
import tarfile
import urllib.request
from pathlib import Path

VERSION = "0.188.0"
OUT = Path(__file__).resolve().parent.parent / "static" / "vendor" / "three"
FILES = {
    "package/build/three.module.js": "three.module.js",
    "package/build/three.core.js": "three.core.js",
    "package/examples/jsm/controls/OrbitControls.js": "OrbitControls.js",
    "package/examples/jsm/controls/TransformControls.js": "TransformControls.js",
    "package/examples/jsm/environments/RoomEnvironment.js": "RoomEnvironment.js",
    "package/examples/jsm/lines/LineSegments2.js": "lines/LineSegments2.js",
    "package/examples/jsm/lines/LineSegmentsGeometry.js": "lines/LineSegmentsGeometry.js",
    "package/examples/jsm/lines/LineMaterial.js": "lines/LineMaterial.js",
    "package/LICENSE": "LICENSE",
}


def main():
    if all((OUT / f).exists() for f in FILES.values()):
        return
    url = f"https://registry.npmjs.org/three/-/three-{VERSION}.tgz"
    data = urllib.request.urlopen(url, timeout=120).read()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for src, dst in FILES.items():
            path = OUT / dst
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(tar.extractfile(src).read())


if __name__ == "__main__":
    main()
