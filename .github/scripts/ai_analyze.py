import os
import re
import json
import time
import html
import urllib.request

GH_TOKEN = os.environ.get("GH_TOKEN", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN", "")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "")
TG_CHAT_ID_2 = os.environ.get("TG_CHAT_ID_2", "")
EVENT_NAME = os.environ.get("GITHUB_EVENT_NAME", "")

CACHE_DIR = ".commit_cache"

CLASS_A_REPOS = [
    "starknet-io/SNIPs", "sui-foundation/sips", "ArbitrumFoundation/governance", "ZKsync-Association/zk-governance",
    "aave-dao/aave-proposals-v3", "ethereum/consensus-specs", "ethereum-optimism/specs", "monad-crypto/protocols"
]

CLASS_B_REPOS = [
    "ethereum/go-ethereum", "anza-xyz/agave", "bitcoin/bitcoin", "crypto-org-chain/cronos",
    "maticnetwork/bor", "offchainlabs/nitro", "ethereum-optimism/op-geth", "bnb-chain/bsc",
    "ava-labs/avalanchego", "aptos-labs/aptos-core", "monero-project/monero", "IntersectMBO/cardano-node",
    "paritytech/polkadot-sdk", "cosmos/gaia", "ton-blockchain/ton", "mystenlabs/sui",
    "ledgerwatch/erigon", "paradigmxyz/reth", "flashbots/mev-boost", "availproject/avail",
    "celestiaorg/celestia-core", "0xsoniclabs/sonic", "movementlabsxyz/movement", "category-labs/monad",
    "category-labs/monad-bft", "MinaProtocol/mina", "AleoHQ/snarkOS", "Electric-Coin-Company/zcash",
    "ZcashFoundation/zebra", "XRPLF/rippled", "base/base", "LayerZero-Labs/LayerZero-v2",
    "RaoFoundation/subtensor", "berachain/beacon-kit", "filecoin-project/lotus", "stacks-network/stacks-core",
    "near/nearcore", "sei-protocol/sei-chain", "matter-labs/zksync-era", "scroll-tech/scroll",
    "taikoxyz/taiko-mono", "Layr-Labs/eigenlayer-contracts", "Layr-Labs/eigenlayer-middleware", "babylonlabs-io/babylon",
    "hyperlane-xyz/hyperlane-monorepo", "jito-foundation/jito-solana", "sigp/lighthouse", "matter-labs/era-contracts",
    "celestiaorg/celestia-app"
]

BOT_RE = re.compile(r"(dependabot|renovate|github-actions|mergify)\[bot\]|^dependabot$|^renovate$", re.I)
WHITE_RE = re.compile(r"(release|mainnet|hardfork|hard-fork|hard fork|activation|upgrade|epoch|protocol[ _-]?version|emission|tokenomics|fee|burn|staking|reward|slash|governance|compliance|freeze|(^|[^a-z0-9])(eip|sip|cip|nep|bip)-[0-9]+)", re.I)
BLACK_RE = re.compile(r"^(docs?|tests?|ci|build|style|lint|refactor|chore\((deps|ci|infra)\)|fix\((rpc|test|prune|provider)\))([(:!]|$)", re.I)


def should_keep(rclass, author, login, title):
    if rclass == "A":
        return True
    if BOT_RE.search(f"{author} {login}"):
        return False
    if WHITE_RE.search(title):
        return True
    if BLACK_RE.search(title):
        return False
    return True


def http_json(url, headers=None, payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.loads(r.read().decode("utf-8"))


def gh_get(repo, path):
    url = f"https://api.github.com/repos/{repo}/{path}"
    h = {"Accept": "application/vnd.github+json", "User-Agent": "Monitor"}
    if GH_TOKEN:
        h["Authorization"] = f"Bearer {GH_TOKEN}"
    try:
        return http_json(url, h)
    except Exception as e:
        print(f"GitHub API 请求失败 [{repo}/{path}]: {e}")
        return None


def ask_gemini(repo, rclass, kind, title, body):
    if not GEMINI_API_KEY:
        return "未配置 GEMINI_API_KEY"
    prompt = (
        f"你是区块链技术情报员，用简体中文150字内分三点客观分析（勿用Markdown）：\n"
        f"仓库：{repo}（{rclass}类）\n类型：{kind}\n标题：{title}\n详情：{body[:1200]}\n"
        f"1.核心改动 2.链上/代币影响 3.关注建议"
    )
    body_obj = {"contents": [{"parts": [{"text": prompt}]}]}
    err = ""
    for m in ["gemini-2.0-flash", "gemini-2.5-flash-lite"]:
        u = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={GEMINI_API_KEY}"
        try:
            res = http_json(u, {"Content-Type": "application/json"}, body_obj)
            return res["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception as e:
            err = f"{m}:{e}"
            if "429" in str(e): time.sleep(15)
            elif "503" in str(e) or "timed out" in str(e): time.sleep(5)
    return f"AI 分析异常: {err}"


def send_tg_split(raw_t, ai_t):
    send_tg(raw_t, TG_CHAT_ID)
    send_tg(ai_t, TG_CHAT_ID_2)

def send_tg(text, target=None):
    ids = [target] if target else [x for x in [TG_CHAT_ID, TG_CHAT_ID_2] if x]
    if not TG_BOT_TOKEN or not ids:
        print("未配置 Telegram Token 或 Chat ID")
        return
    u = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage"
    for cid in ids:
        try:
            http_json(u, {"Content-Type": "application/json"}, {
                "chat_id": cid,
                "text": text[:4000],
                "disable_web_page_preview": True
            })
        except Exception as e:
            print("TG发送失败:", cid, e)


def read_f(p):
    return open(p, "r", encoding="utf-8").read().strip() if os.path.exists(p) else ""


def write_f(p, v):
    with open(p, "w", encoding="utf-8") as f:
        f.write(v)


def main():
    os.makedirs(CACHE_DIR, exist_ok=True)
    repos = [(r, "A") for r in CLASS_A_REPOS] + [(r, "B") for r in CLASS_B_REPOS]
    sent = 0
    for repo, rclass in repos:
        key = repo.replace("/", "_")
        commits = gh_get(repo, "commits?per_page=15")
        if isinstance(commits, list) and commits:
            top = commits[0]["sha"]
            cf = os.path.join(CACHE_DIR, key)
            last = read_f(cf)
            if top != last:
                write_f(cf, top)
                items = []
                for c in commits:
                    if c["sha"] == last:
                        break
                    items.append(c)
                    if not last:
                        break
                for c in reversed(items):
                    msg = c["commit"]["message"]
                    title = msg.splitlines()[0]
                    author = c["commit"]["author"]["name"]
                    login = (c.get("author") or {}).get("login", "")
                    if not should_keep(rclass, author, login, title):
                        continue
                    ai = ask_gemini(repo, rclass, "Commit", title, msg)
                    tag = "📜【Class A 治理/规范】" if rclass == "A" else "📦【Class B 核心节点】"
                    send_tg_split(f"{tag}{repo}\n👤 提交：{author}\n📝 变动内容：\n{msg[:2500]}\n🔗 {c['html_url']}", f"{tag}{repo}\n👤 提交：{author}\n📝 变动内容：\n{msg[:1800]}\n🤖 AI 研判：\n{ai}\n🔗 {c['html_url']}")
                    sent += 1
                    time.sleep(15.0)
        if rclass == "B":
            rels = gh_get(repo, "releases?per_page=5")
            if isinstance(rels, list):
                valid = [x for x in rels if not x.get("draft")]
                if valid and valid[0].get("tag_name"):
                    tag_name = valid[0]["tag_name"]
                    rf = os.path.join(CACHE_DIR, f"{key}_release")
                    if tag_name != read_f(rf):
                        write_f(rf, tag_name)
                        ai = ask_gemini(repo, "B", f"Release {tag_name}", valid[0].get("name") or tag_name, valid[0].get("body") or "")
                        send_tg_split(f"🚀【发版警报】{repo} {tag_name}\n🔗 {valid[0]['html_url']}", f"🚀【发版警报】{repo} {tag_name}\n🤖 AI 研判：\n{ai}\n🔗 {valid[0]['html_url']}")
                        sent += 1
                        time.sleep(15.0)
    if sent == 0 and EVENT_NAME == "workflow_dispatch":
        send_tg("✅ 手动测试成功！双路电报与 57 个区块链仓库基线已就绪，当前暂无新增动态。")


if __name__ == "__main__":
    main()
