"""Portable Windows build. Pass the location of Zig 0.14.1 as the first argument."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
zig = str(Path(sys.argv[1]).resolve()) if len(sys.argv) > 1 else 'zig'
arch = sys.argv[2] if len(sys.argv)>2 else 'x64'
triple, machine = {'x64': ('x86_64', 0x8664), 'arm64': ('aarch64', 0xaa64)}[arch]
os.chdir(root)
b = root/'build'
b.mkdir(exist_ok=True)
os.environ['ZIG_GLOBAL_CACHE_DIR'] = str(b/'zig-cache')
os.environ['ZIG_LOCAL_CACHE_DIR'] = str(b/'local-cache')
def run(*args):
    print(*args, flush=True)
    subprocess.run(args,check=True)
for line in Path("PACKS.sha256").read_text().splitlines():
    h, f = line.split()
    if hashlib.sha256(Path(f).read_bytes()).hexdigest() != h:
        raise ValueError('Unexpected runtime pack: '+f)
run(sys.executable, 'src/pack.py')
out = b if arch=='x64' else b/'arm64'
out.mkdir(exist_ok=True)
rc = 'src/resources.rc'
if arch=='arm64':
    # The window is native ARM64. Windows 11 on Arm runs the separate x64 worker.
    manifest = Path('src/app.manifest').read_text().replace('"amd64"', '"arm64"')
    (out/'app.manifest').write_text(manifest)
    rc = 'build/arm64/resources.rc'
    Path(rc).write_text(Path('src/resources.rc').read_text().replace('src/app.manifest','build/arm64/app.manifest'))
target=['-target',triple+'-windows-gnu','-Oz','-DNDEBUG','-g0','-ffunction-sections','-fdata-sections']
for f in ('LzmaDec','Bra86'):
    run(zig, 'cc', *target,'-c',f'src/sdk/{f}.c','-o',out/f'{f}.o')
run(zig,'rc','/I.','/fo',out/'assets.res',rc)
run(zig,'c++',*target,'-std=c++17','-Isrc','-I.','-c','src/app.cpp','-o',out/'main.o')
run(zig,'c++',*target,'-municode','-mwindows','-Wl,--subsystem,windows','-s','-Wl,--gc-sections',
    out/'main.o',out/'LzmaDec.o',out/'Bra86.o',out/'assets.res',
    '-o',out/'MediaClean.exe','-lgdiplus','-lgdi32','-ldwmapi','-luxtheme',
    '-lcomctl32','-lcomdlg32','-lshell32','-lole32','-luuid')
app=(out/'MediaClean.exe').read_bytes()
pe=int.from_bytes(app[60:64],'little')
if int.from_bytes(app[pe+4:pe+6],'little')!=machine:
    raise SystemExit('Release rejected: wrong CPU architecture')
if app[pe:pe+4]!=b'PE\x00\x00' or int.from_bytes(app[pe+92:pe+94],'little')!=2:
    raise SystemExit("Release rejected: expected IMAGE_SUBSYSTEM_WINDOWS_GUI")
print(len(app),hashlib.sha256(app).hexdigest())
