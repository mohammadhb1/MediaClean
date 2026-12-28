"""End-to-end Windows test with a generated ZIP. Uses the local Mutagen and Pillow fixtures."""
import ctypes as C
from pathlib import Path
import tempfile
import time
import zipfile

import ui_smoke as ui
import ui_batch
import packaged_checks as fixtures

class Lyrics(ui_batch.Batch):
    def run(self):
        self.start()
        self.scale = ui.window_dpi(self.main)/96
        _, _, w, h = ui.bounds(self.main,client=True)
        self.width, self.height = round(w/self.scale), round(h/self.scale)
        time.sleep(0.6)
        self.point(self.width-25-200-8-130-205,106)
        form=self.form("ویرایش گروهی لیریک")
        body=ui.get_child(form,30)
        two=C.create_unicode_buffer("۲")
        ui.check(self.send(ui.get_child(body,103),0xC,0,C.addressof(two)), "Set Persian trim")
        for index in (105,106,111):
            ui.check(self.send(ui.get_child(body,index),ui.CB_SELECT,1)==1,"Set URL, handle and Signature")
        self.finish(form)
        directory=self.config.parent/"Metadata Cleaned"
        form=self.key_form(0x72,"بررسی و مقایسهٔ متادیتا")
        buf=C.create_unicode_buffer(65536)
        self.send(ui.get_child(ui.get_child(form,30),101),0xD,len(buf),C.addressof(buf))
        ui.check("پیش‌نمایش" in buf.value and not any(directory.rglob("*.mp3")),"Read-only preview")
        self.finish(form,2)
        print("PASS ZIP selection, Persian trim and F3 preview", flush=True)
        self.point(100,self.height-48)
        def ready():
            self.dialog()
            found=list(directory.rglob("[0-3].mp3"))
            return found if {p.stem for p in found}==set("0123") else None
        files=self.until(ready,"Four MP3 outputs",45)
        with zipfile.ZipFile(self.config.parent/"کلیپ.zip") as z:
            for path in files:
                i=int(path.stem)
                src=z.read("music/"+path.name)
                dst=path.read_bytes()
                tags=fixtures.ID3(path)
                ui.check(fixtures.audio(src)==fixtures.audio(dst),"Audio identity")
                ui.check(len(tags.getall("APIC"))==2 and str(tags['TIT2'])=="عنوان "+str(i),"Artwork and title")
                ui.check([x.url for x in tags.getall("WXXX")]==[fixtures.link],"URL")
                texts=[x.text for x in tags.getall("USLT")]
                if i==0:
                    ui.check(not texts,"No lyrics")
                elif i==1:
                    ui.check(texts==["[00:10.00] بند 10\n[00:20.00]\n[00:25.00]\n[00:28.00]"],"LRC integrity")
                else:
                    ui.check(texts==[f"بند {i}\n\n{fixtures.link}"],"Signed plain lyrics")
        print("PASS GUI lyrics, two covers, clean titles, URL, LRC times, ordinary and absent lyrics",flush=True)
        # Files can appear just before the worker delivers summary and idle.
        # F3 is gated on idle. Wait for the report before requesting a clean exit.
        form = self.key_form(0x72, "بررسی و مقایسهٔ متادیتا")
        self.finish(form, 2)
        self.send(self.main,ui.WM_CLOSE,later=True)
        ui.check(ui.wait_for(self.proc.process,20000)==0,"Shutdown timeout")

if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="mc-lyrics-",dir=ui.PROJECT.parent) as folder:
        root=Path(folder)
        path=root/"کلیپ.zip"
        with zipfile.ZipFile(path,"w") as z:
            for i in range(4):
                z.writestr(f"music/{i}.mp3",fixtures.make(i))
        ui_batch.exercise(root,[path],Lyrics)

