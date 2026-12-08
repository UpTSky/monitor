import datetime
import html
import json
import os
import time
import urllib.request

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
TG_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TG_BACKUP_ID = os.environ["TELEGRAM_CHAT_ID"]
TG_ANALYSIS_ID = os.environ["TELEGRAM_ANALYSIS_CHAT_ID"]
GH_TOKEN = os.environ["GH_TOKEN"]
CACHE_DIR = ".commit_cache"

CLASS_A = [
    "starknet-io/SNIPs", "sui-foundation/sips",
    "ArbitrumFoundation/governance", "ZKsync-Association/zk-governance",
    "aave-dao/aave-proposals-v3", "ethereum/consensus-specs",
    "ethereum-optimism/specs", "monad-crypto/protocols"
]

CLASS_B = [
    "ethereum/go-ethereum", "anza-xyz/agave", "bitcoin/bitcoin",
    "crypto-org-chain/cronos", "maticnetwork/bor", "offchainlabs/nitro",
    "ethereum-optimism/op-geth", "bnb-chain/bsc", "ava-labs/avalanchego",
    "aptos-labs/aptos-core", "monero-project/monero",
    "IntersectMBO/cardano-node", "paritytech/polkadot-sdk", "cosmos/gaia",
    "ton-blockchain/ton", "mystenlabs/sui", "ledgerwatch/erigon",
    "paradigmxyz/reth", "flashbots/mev-boost", "availproject/avail",
    "celestiaorg/celestia-core", "0xsoniclabs/sonic",
    "movementlabsxyz/movement", "category-labs/monad",
    "category-labs/monad-bft", "MinaProtocol/mina", "AleoHQ/snarkOS",
    "Electric-Coin-Company/zcash", "ZcashFoundation/zebra", "XRPLF/rippled",
    "base/base", "LayerZero-Labs/LayerZero-v2", "RaoFoundation/subtensor",
    "berachain/beacon-kit", "filecoin-project/lotus",
    "stacks-network/stacks-core", "near/nearcore", "sei-protocol/sei-chain",
    "matter-labs/zksync-era", "scroll-tech/scroll", "taikoxyz/taiko-mono",
    "Layr-Labs/eigenlayer-contracts", "Layr-Labs/eigenlayer-middleware",
    "babylonlabs-io/babylon", "hyperlane-xyz/hyperlane-monorepo",
    "jito-foundation/jito-solana", "sigp/lighthouse",
    "matter-labs/era-contracts", "celestiaorg/celestia-app"
]

SYSTEM_PROMPT = (
    "你是资深加密行业技术分析师。我会发给你一批 GitHub 代码提交或 Release 动态（每条带有 [ID: 数字] 标记）。"
    "请逐条审核，严格剔除单元测试、CI构建、依赖库更新、注释文档修改、常规重构等对节点运维和市场无重大影响的工程噪音。"
    "仅针对【主网正式发版、硬分叉升级、重大安全漏洞修补、核心共识/经济参数调整、重磅功能落地、治理提案】输出分析。"
    "输出格式必须严格遵守（不要写长篇新闻稿）：\n"
    "[ID: 数字]\n"
    "影响分析：（用2-3句大白话说明技术实质、节点要求及对代币/市场的影响）\n"
    "===NEXT===\n"
    "如果本批全部无价值，请只回复：NONE"
)


def gh_get(path):
    host = ".".join(["api", "github", "com"])
    url = "https://" + host + path
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {GH_TOKEN}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "crypto-monitor"
        }
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def to_bj(utc_str):
    try:
        dt = datetime.datetime.strptime(utc_str, "%Y-%m-%dT%H:%M:%SZ")
        bj = dt + datetime.timedelta(hours=8)
        return bj.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return utc_str


def send_tg(chat_id, text):
    host = ".".join(["api", "telegram", "org"])
    url = "https://" + host + f"/bot{TG_TOKEN}/sendMessage"
    for i in range(0, len(text), 3800):
        chunk = text[i:i + 3800]
        payload = {
            "chat_id": chat_id,
            "text": chunk,
            "parse_mode": "HTML",
            "disable_web_page_preview": True
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        try:
            urllib.request.urlopen(req, timeout=30).read()
        except Exception as e:
            print("TG Error:", e)
        time.sleep(3.2)


def call_gemini(batch_text):
    host = ".".join(["generativelanguage", "googleapis", "com"])
    url = "https://" + host + f"/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_KEY}"
    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"parts": [{"text": batch_text}]}],
        "generationConfig": {"temperature": 0.2}
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        return res["candidates"][0]["content"]["parts"][0]["text"].strip()


def read_cache(name):
    p = os.path.join(CACHE_DIR, name)
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as f:
            return f.read().strip()
    return ""


def write_cache(name, val):
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(os.path.join(CACHE_DIR, name), "w", encoding="utf-8") as f:
        f.write(val)


def main():
    queue = []
    all_repos = [(r, "A") for r in CLASS_A] + [(r, "B") for r in CLASS_B]

    for repo, rclass in all_repos:
        safe_name = repo.replace("/", "_")
        commits = gh_get(f"/repos/{repo}/commit
