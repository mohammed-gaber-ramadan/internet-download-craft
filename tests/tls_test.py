"""2.0: Windows certificate checking and secure-session reuse (needs the internet).

Run:  python tests/tls_test.py
Uses badssl.com, a public site made for testing how programs handle good and bad certificates.
"""
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from dlcraft import engine, netconf  # noqa: E402

fails = 0


def check(name, cond, extra=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else ""))
    fails += 0 if cond else 1


def get(url, windows=True):
    op = netconf.build_opener({"proxy_mode": "system", "windows_certs": windows}, engine._ssl_ctx)
    try:
        return netconf.test_connection(op, url), ""
    except Exception as e:  # noqa: BLE001
        return None, str(e)


code, err = get("https://www.example.com/", windows=False)
# (information only: once Windows has checked example.com it installs the missing root certificate, after which
#  Python accepts the site too)
print(f"INFO without Windows checking, example.com: {'opens' if code == 200 else 'refused'}")
code, err = get("https://www.example.com/")
check("with Windows checking, example.com opens", code == 200, err)
code, err = get("https://incomplete-chain.badssl.com/")
check("a site with an incomplete certificate chain opens (Windows fetches the missing part)", code == 200, err)
for bad in ("expired", "wrong.host", "self-signed", "untrusted-root"):
    code, err = get(f"https://{bad}.badssl.com/")
    check(f"a bad certificate is still refused: {bad}", code is None, f"{code} {err}")
print("   ", netconf.TLS_STATS)

engine.apply_network({"proxy_mode": "system"})
netconf.TLS_STATS.update(new=0, reused=0)
out = os.path.join(HERE, "out_tls")
shutil.rmtree(out, ignore_errors=True)
m = engine.Manager(None, persist=False)
m.settings["av_enabled"] = False
t = m.add("https://test-videos.co.uk/vids/bigbuckbunny/mp4/h264/1080/Big_Buck_Bunny_1080_10s_30MB.mp4", "bbb.mp4", out)
while t.active or t.status == "Connecting":
    time.sleep(0.2)
st = dict(netconf.TLS_STATS)
check(f"secure sessions reused by the extra connections ({st['reused']} of {st['new'] + st['reused']})",
      t.status == "Complete" and st["reused"] > 0, f"{t.status} {t.error} {st}")
shutil.rmtree(out, ignore_errors=True)
print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
