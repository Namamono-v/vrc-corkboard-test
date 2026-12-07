"""Discord のチャンネルに貼られた写真を、GitHub Pages の決まった名前（p00.jpg〜）に取り込む。
GitHub Actions から数分おきに動く（.github/workflows/sync.yml）。必要な秘密の値:
  DISCORD_BOT_TOKEN  … bot のトークン
  DISCORD_CHANNEL_ID … 写真を貼るチャンネルの ID
写真は SLOTS 枚の輪で回す（一番古い枠から上書き）。今の並びは index.json に書く（新しい順）。
Discord のリンクには期限があるので、画像はこのリポジトリに保存し直してから配る。"""
import io, json, os, sys, time, urllib.request
from PIL import Image, ImageOps

SLOTS = int(os.environ.get("SLOTS", "32"))
MAX_SIDE = 1024          # VRChat の上限は 2048。軽さと見た目の釣り合いで 1024
API = "https://discord.com/api/v10"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "state.json")
INDEX = os.path.join(ROOT, "index.json")
EXT = (".jpg", ".jpeg", ".png", ".webp")


def req(url, token=None):
    h = {"User-Agent": "vrc-corkboard (github actions)"}
    if token: h["Authorization"] = "Bot " + token
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30) as r:
        return r.read()


def main():
    token = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
    chan = os.environ.get("DISCORD_CHANNEL_ID", "").strip()
    if not token or not chan:
        print("DISCORD_BOT_TOKEN / DISCORD_CHANNEL_ID がまだ設定されていない（何もしない）"); return 0
    st = {"last_id": "0", "next": 0, "slots": [None] * SLOTS}
    if os.path.exists(STATE):
        st.update(json.load(open(STATE, encoding="utf-8")))
        if len(st["slots"]) != SLOTS: st["slots"] = (st["slots"] + [None] * SLOTS)[:SLOTS]
    # 前回より新しいメッセージを古い順に（最初の実行は最近の 50 件だけ）
    url = f"{API}/channels/{chan}/messages?limit=50"
    if st["last_id"] != "0": url += "&after=" + st["last_id"]
    msgs = json.loads(req(url, token))
    msgs.sort(key=lambda m: int(m["id"]))
    added = 0
    for m in msgs:
        st["last_id"] = m["id"]
        for a in m.get("attachments", []):
            name = a.get("filename", "").lower()
            if not name.endswith(EXT) and not str(a.get("content_type", "")).startswith("image/"): continue
            try:
                im = Image.open(io.BytesIO(req(a["url"])))
                im = ImageOps.exif_transpose(im).convert("RGB")
                im.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
            except Exception as e:
                print("skip", name, e); continue
            k = st["next"]; st["next"] = (k + 1) % SLOTS
            im.save(os.path.join(ROOT, "p%02d.jpg" % k), quality=85, optimize=True)
            # 公開される記録なので、投稿者の名前は残さない
            st["slots"][k] = {"msg": m["id"], "w": im.width, "h": im.height, "t": m.get("timestamp", "")[:19]}
            added += 1
    # 新しい順の並び（使っている枠だけ）
    used = [i for i in range(SLOTS) if st["slots"][i]]
    used.sort(key=lambda i: int(st["slots"][i]["msg"]), reverse=True)
    idx = {"v": 1, "n": len(used), "order": used,
           "size": [[st["slots"][i]["w"], st["slots"][i]["h"]] for i in used],
           # 写真ごとの番号（ワールドは「枠と番号」が変わった写真だけ読み直す）
           "id": [str(st["slots"][i]["msg"]) for i in used],
           "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    json.dump(st, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if added: json.dump(idx, open(INDEX, "w"), separators=(",", ":"))
    print("added", added, "messages", len(msgs))


if __name__ == "__main__":
    sys.exit(main())
