"""Offline assistant checks. Never contacts a service."""
import json
from unittest.mock import patch
import ai_assist as ai

sample={"confirmed":True,"model":"example","message":"حذف دو خط آخر", "secret":"demo-test-key", "endpoint":"https://example.invalid/v1/chat/completions"}
events=[]
def output(**kw):
    events.append(kw)

def verify():
    response=json.dumps({"choices":[{"message":{"content":json.dumps({"advice":"توضیح", "rules":{
        "trimLast":2,"trimFirst":99999,"sites":True,"handles":1,"cover":"remove","fields":{"artist":"remove"},
        "title":"عنوان","artist":"{stem}","regex":"drop","endpoint":"x","path":"secret","strict":False
    }})}}]}).encode()
    with patch.object(ai,'_post',return_value=response) as post:
        try:
            ai.handle(None,dict(sample,confirmed=False),{},output)
        except ValueError:
            pass
        else:
            raise AssertionError("Confirmation is required")
        assert not post.called
        ai.handle(None,dict(sample),{"history":"PRIVATE_PATH"},output)
        data=json.loads(post.call_args.args[2])
        assert set(data)=={"model","messages"}
        assert len(data["messages"])==2 and data["messages"][1]["content"]==sample["message"]
        assert b"PRIVATE_PATH" not in post.call_args.args[2] and sample["secret"].encode() not in post.call_args.args[2]
        assert events==[{"event":"advice","advice":"توضیح","patch":{"trimLast":2,"sites":True,"fields":{"title":"=عنوان"}}}]
    for bad in ("http://example.invalid/api", "https://u:p@example.invalid/api", "https://example.invalid/api?key=test"):
        try:
            ai._post(bad,"secret",b"")
        except ValueError:
            continue
        raise AssertionError("Invalid destination accepted")
    assert ai.interpret("plain text")==("plain text",{})
    assert ai.local_suggestion("دو خط آخر را بردار",True)["patch"]=={"trimLast":2}
    assert ai.local_suggestion("remove last 2 lines",False)["patch"]=={"trimLast":2}
    assert ai.local_suggestion("دو خط آخر را حذف نکن",True)["patch"]=={}
    assert ai.local_suggestion("LAME",False)["action"]=="report"
    for name in ("small", "mp3_320", "mp3_v0", "mp3_v2"):
        request = {"action":"conversion","preset":name}
        assert ai.route(request)==request
    assert ai.route({"action":"run","preset":"small"})=={}
    assert ai.route({"action":"conversion","preset":"untrusted"})=={"action":"conversion"}
    with patch.object(ai,"_post",side_effect=AssertionError("Unexpected network")):
        ai.handle(None,{"local":True,"message":"۲ خط اول را حذف کن"},{},output)
        assert events[-1]["patch"]=={"trimFirst":2}
    print("PASS local assistant and routing")
    print("PASS consent gate, text-only request, restricted edit schema, endpoint validation, plain-text fallback")

if __name__=="__main__":
    verify()
