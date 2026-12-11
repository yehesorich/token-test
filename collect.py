import requests, json, time, os

FILE = "batches.json"
batches = json.load(open(FILE)) if os.path.exists(FILE) else []

def lookup(addrs):
    out = {}
    url = "https://api.dexscreener.com/tokens/v1/solana/" + ",".join(addrs)
    for p in requests.get(url, timeout=30).json():
        a = p["baseToken"]["address"]
        liq = (p.get("liquidity") or {}).get("usd", 0)
        if a not in out or liq > out[a]["liq"]:
            made = p.get("pairCreatedAt")
            out[a] = {"name": p["baseToken"]["symbol"], "liq": liq,
                      "vol": (p.get("volume") or {}).get("h24", 0),
                      "price": float(p.get("priceUsd") or 0),
                      "age_h": round((time.time() - made / 1000) / 3600, 1) if made else None}
    return out

for b in batches:
    if not b["done"] and time.time() - b["time"] >= 1700:
        try:
            now = lookup(list(b["tokens"].keys()))
            mins = round((time.time() - b["time"]) / 60)
            for a, t in b["tokens"].items():
                p2 = now[a]["price"] if a in now else 0
                pct = (p2 - t["price"]) / t["price"] * 100 if p2 > 0 else -100
                b["results"].append({"addr": a, "name": t["name"], "liq": t["liq"], "vol": t["vol"], "age_h": t["age_h"], "pct": pct, "mins": mins})
            b["done"] = True
        except Exception as e:
            b["results"] = []
            print("hiccup, will retry:", e)

try:
    seen = {a for b in batches for a in b["tokens"]}
    r = requests.get("https://api.dexscreener.com/token-profiles/latest/v1", timeout=30).json()
    new = [t["tokenAddress"] for t in r if t["chainId"] == "solana" and t["tokenAddress"] not in seen][:30]
    if new:
        snap = {a: t for a, t in lookup(new).items() if t["price"] > 0}
        if snap:
            batches.append({"time": time.time(), "done": False, "tokens": snap, "results": []})
            print("New snapshot taken:", len(snap), "tokens")
except Exception as e:
    print("hiccup on new snapshot:", e)

json.dump(batches, open(FILE, "w"))
total = sum(len(b["results"]) for b in batches if b["done"])
print("Finished tokens:", total, "| batches waiting:", len([b for b in batches if not b["done"]]))
