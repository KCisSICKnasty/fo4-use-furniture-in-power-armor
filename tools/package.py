"""Release archive for Nexus: release/UseFurnitureInPowerArmor/ (the Data layout) and
release/UseFurnitureInPowerArmor-<version>.zip with the plugin and its archive from build/.

    python build.py
    python tools/package.py 1.0.0
"""
import os
import shutil
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, 'build')
OUT = os.path.join(ROOT, 'release')
NAME = 'UseFurnitureInPowerArmor'
FILES = [NAME + '.esp', NAME + ' - Main.ba2']


def main():
    if len(sys.argv) != 2:
        sys.exit('version? python tools/package.py 1.0.0')
    version = sys.argv[1]
    folder = os.path.join(OUT, NAME)
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(folder):
        shutil.rmtree(folder)
    os.makedirs(folder)
    archive = os.path.join(OUT, '%s-%s.zip' % (NAME, version))
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
        for rel in FILES:
            src = os.path.join(BUILD, rel)
            if not os.path.exists(src):
                sys.exit('no %s: run python build.py first' % src)
            shutil.copy2(src, os.path.join(folder, rel))
            z.write(src, rel)
            print('  %s (%d bytes)' % (rel, os.path.getsize(src)))
    print('%s: %d bytes' % (archive, os.path.getsize(archive)))


if __name__ == '__main__':
    main()
