"""Build the Android app offline using JDK 17, Android SDK 35 and Python 3.10+."""
from pathlib import Path
import argparse, os, subprocess, zipfile, hashlib, shutil, tempfile

ROOT = Path(__file__).resolve().parent
MAIN = ROOT / "app/src/main"
OUT = ROOT / "build"
JUMP = ROOT / "third_party/jump3r-1.0.5-sources.jar"
CHECK = "bbd353fcb01d6192b7faf00939cbb4f65e31c6911de4972007af0dd9775614e9"

def run(*cmd):
    subprocess.run([str(x) for x in cmd], check=True)

def build(key):
    if hashlib.sha256(JUMP.read_bytes()).hexdigest() != CHECK:
        raise ValueError("Check third_party/jump3r-1.0.5-sources.jar")
    sdk = Path(os.environ["ANDROID_HOME"]).resolve()
    jdk = Path(os.environ["JAVA_HOME"]).resolve() / "bin"
    lib = sdk / "platforms/android-35/android.jar"
    tools = sdk / "build-tools/35.0.0"
    exe = ".exe" if os.name == "nt" else ""
    java = jdk / ("java"+exe)
    aapt = tools / ("aapt2"+exe)
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        tmp = Path(d)
        classes, generated = tmp / "classes", tmp / "src"
        classes.mkdir()
        generated.mkdir()
        resources, raw = tmp / "resources.zip", tmp / "resources.apk"
        run(aapt,"compile","--dir",MAIN/"res","-o",resources)
        run(aapt,"link","-o",raw,"-I",lib,"--manifest",MAIN/"AndroidManifest.xml",
            "-A",MAIN/"assets","--java",generated,"--min-sdk-version","24","--target-sdk-version","35",resources)
        with zipfile.ZipFile(JUMP) as z:
            for n in z.namelist():
                if n.endswith(".java") and n.startswith(("de/sciss/jump3r/mp3/","de/sciss/jump3r/mpg/")):
                    z.extract(n, generated)
        sources = sorted([*generated.rglob("*.java"), *(MAIN/"java").rglob("*.java")])
        args = tmp/"javac.args"
        args.write_text("".join('"'+s.as_posix()+'"\n' for s in sources), encoding="utf-8")
        # Resolve platform symbols from a temporary, read-only class path.
        # This avoids javac mounting or locking the shared platform jar on Windows.
        platform = tmp / "platform"
        with zipfile.ZipFile(lib) as z:
            for entry in z.namelist():
                if entry.endswith(".class"):
                    z.extract(entry,platform)
        run(jdk/("javac"+exe),"-J-Dfile.encoding=UTF-8","--release","8","-encoding","UTF-8",
            "-g:source,lines","-cp",platform,"-d",classes,"@"+str(args))
        with zipfile.ZipFile(tmp/"classes.jar","w") as archive:
            for p in sorted(classes.rglob("*.class")):
                archive.write(p,p.relative_to(classes).as_posix())
        run(java,"-cp",tools/"lib/d8.jar","com.android.tools.r8.D8","--min-api","24","--release",
            "--lib",lib,"--output",tmp,tmp/"classes.jar")
        # Recreate headers consistently before alignment. Keep resources.arsc uncompressed.
        bundle=tmp/"bundle.apk"
        with zipfile.ZipFile(raw) as resources_zip, zipfile.ZipFile(bundle,"w") as z:
            for entry in resources_zip.infolist():
                z.writestr(entry.filename,resources_zip.read(entry),compress_type=entry.compress_type)
            z.write(tmp/"classes.dex","classes.dex",compress_type=zipfile.ZIP_DEFLATED)
        aligned = tmp/"aligned.apk"
        run(tools/("zipalign"+exe),"-f","4",bundle,aligned)
        run(tools/("zipalign"+exe),"-c","4",aligned)
        apk=OUT/("MediaClean-2.6.0-Android-Universal"+("" if key else "-unsigned")+".apk")
        if key:
            sign=[java,"-jar",tools/"lib/apksigner.jar"]
            run(*sign,"sign","--ks",key,"--ks-pass","env:MC_SIGN_STORE","--v4-signing-enabled","false","--out",apk,aligned)
            run(*sign,"verify","--verbose","--print-certs",apk)
        else:
            shutil.copyfile(aligned,apk)
        print(apk.name,apk.stat().st_size,hashlib.sha256(apk.read_bytes()).hexdigest())

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--keystore",type=Path,help="Single-key PKCS12, password in MC_SIGN_STORE")
    build(parser.parse_args().keystore)
