import requests, json, time, os

FILE = "batches.json"
KEY = os.environ.get("HELIUS_KEY", "")
RPC = "https://mainnet.helius-rpc.com/?api-key=" + KEY
batches = json.load(open(FILE)) if os.path.exists(FILE) else []
SAFE = ("mint_auth", "freeze_auth", "top1", "top10", "top10x1")

def rpc(method, params):
    time.sleep(0.15)
    r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=20).json()
    return r.get("result")

def safety(addr):
    if not KEY:
        return {}
    out = {}
    try:
        info = rpc("getAccountInfo", [addr, {"encoding": "jsonParsed"}])
        p = info["value"]["data"]["parsed"]["info"]
        supply = int(p["supply"])
        out["mint_auth"] = p.get("mintAuthority") is not None
        out["freeze_auth"] = p.get("freezeAuthority") is not None
        big = rpc("getTokenLargestAccounts", [addr])["value"]
        amts = [int(x["amount"]) for x in big]
        if supply > 0 and amts:
            out["top1"] = round(100 * amts[0] / supply, 1)
            out["top10"] = round(100 * sum(amts[:10]) / supply, 1)
            out["top10x1"] = round(100 * sum(amts[1:11]) / supply, 1)
    except Exception as e:
        print("safety error:", type(e).__name__)
    return out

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
                rec = {"addr": a, "name": t["name"], "liq": t["liq"], "vol": t["vol"], "age_h": t["age_h"], "pct": pct, "mins": mins}
                for k in SAFE:
                    if k in t:
                        rec[k] = t[k]
                b["results"].append(rec)
            b["done"] = True
        except Exception as e:
            b["results"] = []
            print("hiccup, will retry:", type(e).__name__)

if not KEY:
    print("No HELIUS_KEY found. Collecting without safety checks.")

try:
    seen = {a for b in batches for a in b["tokens"]}
    r = requests.get("https://api.dexscreener.com/token-profiles/latest/v1", timeout=30).json()
    new = [t["tokenAddress"] for t in r if t["chainId"] == "solana" and t["tokenAddress"] not in seen][:30]
    if new:
        snap = {a: t for a, t in lookup(new).items() if t["price"] > 0}
        for a, t in snap.items():
            t.update(safety(a))
        if snap:
            batches.append({"time": time.time(), "done": False, "tokens": snap, "results": []})
            got = len([t for t in snap.values() if "top10" in t])
            print("New snapshot taken:", len(snap), "tokens | with safety data:", got)
except Exception as e:
    print("hiccup on new snapshot:", type(e).__name__)

json.dump(batches, open(FILE, "w"))
total = sum(len(b["results"]) for b in batches if b["done"])
print("Finished tokens:", total, "| batches waiting:", len([b for b in batches if not b["done"]]))
