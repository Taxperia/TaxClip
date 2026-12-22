"""Build the TaxClip x64 MSIX with the Windows SDK packager."""

import argparse
import hashlib
from importlib import metadata
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.dom import minidom

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
RELEASE = ROOT / "release"
MANIFEST = ROOT / "installer" / "msix" / "AppxManifest.xml"


def find_makeappx() -> Path:
    from_path = shutil.which("makeappx.exe")
    if from_path:
        return Path(from_path)

    program_files = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    sdk = program_files / "Windows Kits" / "10" / "bin"
    candidates = list(sdk.glob("*/x64/makeappx.exe"))
    if not candidates:
        raise SystemExit("MakeAppx.exe was not found. Install the Windows SDK.")
    return max(candidates, key=lambda path: tuple(map(int, path.parents[1].name.split("."))))


def build_application() -> Path:
    dist = BUILD / "msix-dist"
    subprocess.run(
        [
            sys.executable, "-m", "PyInstaller", "--noconfirm",
            "--distpath", str(dist), "--workpath", str(BUILD / "msix-pyinstaller"),
            str(ROOT / "TaxClip.spec"),
        ],
        cwd=ROOT,
        check=True,
    )
    return dist / "TaxClip"


def validate_application(app_dir: Path) -> None:
    exe_path = app_dir / "TaxClip.exe"
    if not exe_path.is_file() or not (app_dir / "runtime").is_dir():
        raise SystemExit("The app directory must contain TaxClip.exe and the PyInstaller runtime folder.")
    with exe_path.open("rb") as exe:
        exe.seek(60)
        header_offset = struct.unpack("<I", exe.read(4))[0]
        exe.seek(header_offset)
        if exe.read(6) != b"PE\x00\x00\x64\x86":
            raise SystemExit("The MSIX requires a Windows x64 build of TaxClip.exe.")
    if not list((app_dir / "runtime" / "winrt").rglob("*_applicationmodel*.pyd")):
        raise SystemExit("The build is missing the WinRT dependency required by the MSIX startup task.")


def write_manifest(stage: Path, args: argparse.Namespace) -> None:
    with minidom.parse(str(MANIFEST)) as manifest:
        identity = manifest.getElementsByTagName("Identity")[0]
        identity.setAttribute("Version", args.version)
        if args.identity_name:
            identity.setAttribute("Name", args.identity_name)
            identity.setAttribute("Publisher", args.publisher)
            publisher = manifest.getElementsByTagName("PublisherDisplayName")[0]
            publisher.firstChild.data = args.publisher_display_name
        (stage / "AppxManifest.xml").write_bytes(manifest.toxml(encoding="utf-8"))


def write_assets(stage: Path) -> None:
    assets = stage / "StoreAssets"
    assets.mkdir()
    with Image.open(ROOT / "assets" / "icons" / "logo_256.png") as original:
        logo = original.convert("RGBA")
        for filename, size in (
            ("StoreLogo.png", 50),
            ("Square44x44Logo.png", 44),
            ("Square150x150Logo.png", 150),
        ):
            logo.resize((size, size), Image.Resampling.LANCZOS).save(assets / filename)


def copy_qt_licenses(stage: Path) -> None:
    for name in ("PySide6", "PySide6-Addons", "PySide6-Essentials", "shiboken6"):
        distribution = metadata.distribution(name)
        for path in distribution.files or ():
            if "licenses" in path.parts:
                below_licenses = path.parts[path.parts.index("licenses") + 1:]
                target = stage / "Licenses" / name / Path(*below_licenses)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(distribution.locate_file(path), target)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity-name", help="Partner Center Package/Identity/Name")
    parser.add_argument("--publisher", help="Partner Center Package/Identity/Publisher")
    parser.add_argument("--publisher-display-name", help="Partner Center Package/Properties/PublisherDisplayName")
    parser.add_argument("--app-dir", type=Path, help="Reuse a TaxClip build made with the MSIX requirements")
    parser.add_argument("--version", default=f"{(ROOT / 'version.txt').read_text().strip()}.0")
    args = parser.parse_args()
    if any((args.identity_name, args.publisher, args.publisher_display_name)) and not all(
        (args.identity_name, args.publisher, args.publisher_display_name)
    ):
        parser.error("Provide all three Partner Center identity values, or omit them for a development package.")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+\.0", args.version):
        parser.error("The Store package version must have the form MAJOR.MINOR.BUILD.0.")

    makeappx = find_makeappx()
    app_dir = args.app_dir.resolve() if args.app_dir else build_application()
    validate_application(app_dir)
    BUILD.mkdir(exist_ok=True)
    RELEASE.mkdir(exist_ok=True)
    suffix = "" if args.identity_name else "-dev"
    package = RELEASE / f"TaxClip-{args.version}-x64{suffix}.msix"
    with TemporaryDirectory(prefix="msix-stage-", dir=BUILD) as work:
        stage = Path(work) / "package"
        shutil.copytree(app_dir, stage)
        shutil.copy2(ROOT / "LICENSE.md", stage)
        copy_qt_licenses(stage)
        write_manifest(stage, args)
        write_assets(stage)
        result = subprocess.run(
            [str(makeappx), "pack", "/d", str(stage), "/p", str(package), "/o"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
        )
        if result.returncode:
            raise SystemExit(result.stdout)

    with package.open("rb") as artifact:
        digest = hashlib.file_digest(artifact, "sha256").hexdigest()
    package.with_suffix(".msix.sha256").write_text(f"{digest}  {package.name}\n", encoding="ascii")
    print(package)


if __name__ == "__main__":
    main()
