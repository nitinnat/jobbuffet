"""Puts everything the server needs in desktop/dist/server: a relocatable Python with the packages, the code laid out as in
the checkout, and the built web app (run `npm run build` in web/ first)."""
import hashlib
import platform
import shutil
import subprocess
import sys
import tarfile
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen

code = Path(__file__).resolve().parent.parent
server = code / 'desktop' / 'dist' / 'server'
release = 'https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.12.16%2B20261215-{}-install_only_stripped.tar.gz'
builds = {
    ('Darwin', 'arm64'): ('aarch64-apple-darwin', '608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255'),
    ('Darwin', 'x86_64'): ('x86_64-apple-darwin', 'c6383b7e07bfda82bde259e716b1a66b57e794601bc883c4a60a14d5685fa995'),
    ('Windows', 'AMD64'): ('x86_64-pc-windows-msvc', '51ce1061f62891598a63d3adefd55d4e6381ac82f2d2dbc7fe352511789831da'),
    ('Linux', 'x86_64'): ('x86_64-unknown-linux-gnu', '482ab7e324d42b0701f9ae88a8a86e9591b84a9a89d69e91d760796474609aad'),
    ('Linux', 'aarch64'): ('aarch64-unknown-linux-gnu', '377068f63325422b75679c9c1b3f9a73d5630ea545b289cfe4bc6b969dfd1c20'),
}
unused = ('test', 'idlelib', 'tkinter', 'turtledemo', 'ensurepip', 'lib2to3', 'site-packages/pip', 'site-packages/pip-*')
# apart from each other because Windows ignores case: there lib/thread* would also be Lib/threading.py
unused_windows = ('include', 'libs', 'tcl', 'Scripts', 'DLLs/_tkinter.pyd', 'DLLs/tcl*', 'DLLs/tk*')
unused_unix = ('include', 'share', 'bin/[!p]*', 'bin/p[!y]*', 'bin/py[!t]*', 'bin/python', 'bin/python3', 'bin/*-config', 'lib/tcl*', 'lib/tk*',
               'lib/itcl*', 'lib/thread*', 'lib/libtcl*', 'lib/libtk*', 'lib/libpython*', 'lib/pkgconfig')


def fetch(target, digest):
    with urlopen(release.format(target)) as response:
        archive = response.read()
    if hashlib.sha256(archive).hexdigest() != digest:
        raise SystemExit(f'[build] the Python for {target} did not match its pinned checksum')
    with tarfile.open(fileobj=BytesIO(archive)) as files:
        files.extractall(server, filter='tar')


def drop(root, patterns):
    for pattern in patterns:
        for path in root.glob(pattern):
            shutil.rmtree(path) if path.is_dir() else path.unlink()


def main():
    shutil.rmtree(server, ignore_errors=True)
    server.mkdir(parents=True)
    fetch(*builds[platform.system(), platform.machine()])
    root, windows = server / 'python', sys.platform == 'win32'
    python, library = (root / 'python.exe', root / 'Lib') if windows else (root / 'bin' / 'python3.12', root / 'lib' / 'python3.12')
    subprocess.run([python, '-m', 'pip', 'install', '--no-cache-dir', '--no-compile', '-r', code / 'backend' / 'requirements.txt'], check=True)
    drop(library, unused)
    drop(root, unused_windows if windows else unused_unix)
    for name in ('backend', 'defaults', 'licenses'):
        shutil.copytree(code / name, server / name, ignore=shutil.ignore_patterns('__pycache__'))
    for name in ('LICENSE', 'NOTICE', 'THIRD_PARTY_NOTICES.md'):
        shutil.copy2(code / name, server)
    shutil.copytree(code / 'web' / 'dist', server / 'web')
    # compiled here and never checked again: an installed app must not write into its own, signed, folder
    subprocess.run([python, '-m', 'compileall', '-q', '--invalidation-mode', 'unchecked-hash', library, server / 'backend'], check=True)
    print('[build]', server, f'{sum(path.stat().st_size for path in server.rglob("*") if path.is_file()) / 1e6:.0f} MB')


main()
