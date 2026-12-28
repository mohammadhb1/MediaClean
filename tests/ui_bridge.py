"""Real desktop + embedded localhost API, limited to a synthetic WAV on a private desktop."""
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit
import json
import tempfile
import time
import wave

import ui_batch
import ui_smoke as ui

ACTIVE = "اتصال محلی فعال است"
REVIEW = "بازبینی پیشنهاد محلی"


class Bridge(ui_batch.Batch):
    def exchange(self, route, payload=None, key=None, **extra):
        client = HTTPConnection("127.0.0.1", self.port, timeout=4)
        headers = {"Authorization": "Bearer " + (key or self.token), "Content-Type":"application/json", **extra}
        try:
            client.request("GET" if payload is None else "POST", "/v1/" + route,
                           None if payload is None else json.dumps(payload).encode(), headers)
            reply = client.getresponse()
            return reply.status, json.loads(reply.read())
        finally:
            client.close()

    def run(self):
        self.start()
        time.sleep(.5)
        self.finish(self.key_form(0x79,"اتصال هوش مصنوعی محلی"),1,another=True)
        h = self.form(ACTIVE)
        body = ui.get_child(h,30)
        endpoint = urlsplit(self.label(ui.get_child(body,100)))
        assert endpoint.hostname=="127.0.0.1"
        self.port = endpoint.port
        self.token = self.label(ui.get_child(body,101))
        assert len(self.token) == 64
        self.finish(h,2)
        assert self.exchange('context',key='wrong')[0]==401
        assert self.exchange('context',Origin="http://example.invalid")[0]==401
        status, ctx = self.exchange('context')
        rows = ctx['items']
        assert status==200 and len(rows)==1 and set(rows[0])=={"id","format"}
        i = rows[0]['id']
        assert rows[0]['format']=='wav'
        print("PASS localhost only, session key required, no names/paths by default", flush=True)
        for data in ({"targets":[i+123],"edits":{"sites":True}},
                     {"targets":[i],"edits":{"out":"ignored"}},
                     {"targets":[i],"edits":{"fields":{"title":"{stem}"}}}):
            assert self.exchange("proposals",data)[0]==400
        for button,expected in [(11,"rejected"),(1,"accepted")]:
            value="API album"
            data={"targets":[i],"edits":{"fields":{"album":value},"trimLast":2}}
            status, response=self.exchange("proposals",data)
            assert status==202
            assert self.exchange("proposals",data)[0]==409
            h=self.key_form(0x79, REVIEW)
            assert value in self.label(ui.get_child(ui.get_child(h,30),100))
            self.finish(h,button)
            self.until(lambda:self.exchange("proposals/"+response['id'])[1]["status"]==expected,expected)
            self.tags({"album":value if button==1 else ""})
        print("PASS invalid edits blocked, reject/approve, F2 reads accepted edits",flush=True)
        self.finish(self.key_form(0x79, ACTIVE),11)
        def stopped():
            try:
                self.exchange('context')
            except OSError:
                return True
            return False
        self.until(stopped, "Stop API")
        self.send(self.main,ui.WM_CLOSE,later=True)
        assert ui.wait_for(self.proc.process,20000)==0
        assert self.token not in self.config.read_text(encoding="utf-8")
        assert not (self.config.parent/"Metadata Cleaned").exists()
        print("PASS key revoked, no credential persisted and no media written",flush=True)


if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="mc-bridge-", dir=ui.PROJECT.parent) as tmp:
        src=Path(tmp)/"Input.wav"
        with wave.open(str(src),"wb") as file:
            file.setparams((1,2,44100,0,"NONE",""))
            file.writeframes(bytes(88200))
        original=src.read_bytes()
        ui_batch.exercise(Path(tmp),[src],Bridge)
        assert src.read_bytes()==original

