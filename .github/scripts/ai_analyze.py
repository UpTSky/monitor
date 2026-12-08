import os
import re
import json
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta

GH_TOKEN = os.environ.get("GH_TOKEN", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN", "")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "")
EVENT_NAME = os.environ.get("GITHUB_EVENT_NAME", "")

CACHE_FILE = "cache.json"

CLASS_A_REPOS = [
    "starknet-io/SNIPs",
    "sui-foundation/sips",
    "ArbitrumFoundation/governance",
    "ZKsync-Association/zk-governance",
    "aave-dao/aave-proposals-v3",
    "ethereum/consensus-specs",
    "ethereum-optimism/specs",
    "monad-crypto/protocols"
]

CLASS_B_REPOS = [
    "ethereum/go-ethereum",
    "anza-xyz/agave",
    "bitcoin/bitcoin",
    "crypto-org-chain/cronos",
    "maticnetwork/bor",
    "offchainlabs/nitro",
    "ethereum-optimism/op-geth",
    "bnb-chain/bsc",
    "ava-labs/avalanchego",
    "aptos-labs/aptos-core",
    "monero-project/monero",
    "IntersectMBO/cardano-node",
    "paritytech/polkadot-sdk",
    "cosmos/gaia",
    "ton-blockchain/ton",
    "mystenlabs/sui",
    "ledgerwatch/erigon",
    "paradigmxyz/reth",
    "flashbots/mev-boost",
    "availproject/avail",
    "celestiaorg/celestia-core",
    "0xsoniclabs/sonic",
    "movementlabsxyz/movement",
    "category-labs/monad",
    "category-labs/monad-bft",
    "MinaProtocol/mina",
    "AleoHQ/snarkOS",
    "Electric-Coin-Company/zcash",
    "ZcashFoundation/zebra",
    "XRPLF/rippled",
    "base/base",
    "LayerZero-Labs/LayerZero-v2",
    "RaoFoundation/subtensor",
    "berachain/beacon-kit",
    "filecoin-project/lotus",
    "stacks-network/stacks-core",
    "near/nearcore",
    "sei-protocol/sei-chain",
    "matter-labs/zksync-era",
    "scroll-tech/scroll",
    "taikoxyz/taiko-mono",
    "Layr-Labs/eigenlayer-contracts",
    "Layr-Labs/eigenlayer-middleware",
    "babylonlabs-io/babylon",
    "hyperlane-xyz/hyperlane-monorepo",
    "jito-foundation/jito-solana",
    "sigp/lighthouse",
    "matter-labs/era-contracts",
    "celestiaorg/celestia-app"
]

BOT_REGEX = re.compile(r"(dependabot|renovate|github-actions|mergify)\[bot\]|^dependabot$|^renovate$", re.I)
WHITELIST_REGEX = re.compile(
    r"(release|mainnet|hardfork|hard-fork|hard fork|activation|upgrade|epoch|protocol[ _-]?version|emission|tokenomics|fee|burn|staking|reward|slash|governance|compliance|freeze|(^|[^a-z0-9])(eip|sip|cip|nep|bip)-[0-9]+)",
    re.I
)
BLACKLIST_REGEX = re.compile(
    r"^(docs?|tests?|ci|build|style|lint|refactor|chore\((deps|ci|infra)\)|fix\((rpc|test|prune|provider)\))([(:!]|$)",
    re.I
)


def to_beijing_time(utc_str):
    if not utc_str:
        return ""
    try:
        dt = datetime.fromisoformat(utc_str.replace("Z", "+00:00"))
        bj = dt.astimezone(timezone(timedelta(hours=8)))
        return bj.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return utc_str


def load_cache():
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if "commits" in data and "releases" in data:
                    return data
        except Exception:
            pass
    return {"commits": {}, "releases": {}}


def save_cache(data):
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def gh_get(repo, endpoint, per_page=15):
    host = "https://api." + "github.com"
    url = f"{host}/repos/{repo}/{endpoint}?per_page={per_page}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "Token-Monitor-Bot"
    }
    if GH_TOKEN:
        headers["Authorization"] = f"Bearer {GH_TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8")), "OK"
    except Exception as e:
        return [], str(e)


def should_keep_commit(repo_class, author, login, first_line):
    if repo_class == "A":
        return True
    author_combined = f"{author} {login}".strip()
    if BOT_REGEX.search(author_combined):
        return False
    if WHITELIST_REGEX.search(first_line):
        return True
    if BLACKLIST_REGEX.search(first_line):
        return False
    return True


def ask_gemini(repo, repo_class, kind, title, body):
    if not GEMINI_API_KEY:
        return "（未配置 GEMINI_API_KEY）"
    host = "https://generativelanguage." + "googleapis.com"
    api_url = f"{host}/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"

    role_desc = (
        "公链协议规范与去中心化治理提案库（Class A）"
        if repo_class == "A"
        else "区块链核心节点客户端与底层协议代码库（Class B）"
    )
    prompt = f"""你是资深区块链协议与加密市场研究员。请用简体中文简洁客观分析以下 GitHub 动态，严格控制在 160 字以内，不要使用 Markdown 星号或复杂排版：
仓库：{repo}（类型：{role_desc}）
动态类别：{kind}
标题：{title}
详细内容：{body[:1400]}

请分三点输出（每点一行）：
1. 核心变动：一句话概括代码改动、升级或提案内容。
2. 生态与代币影响：对主网升级、质押/Gas机制、代币经济或市场预期有何潜在影响。
3. 关注等级：高/中/低，并说明原因（若为常规维护请写“低，常规工程提交”）。"""

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 450}
    }
    req = urllib.request.Request(
        api_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            res = json.loads(resp.read().decode("utf-8"))
            return res["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception as e:
        return f"AI 分析异常: {e}"


def send_tg(text):
    if not TG_BOT_TOKEN or not TG_CHAT_ID:
        print("缺少 TG 配置，跳过发送")
        return False
    host = "https://api." + "telegram.org"
    url = f"{host}/bot{TG_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TG_CHAT_ID,
        "text": text,
        "disable_web_page_preview": True
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            print("Telegram 发送成功:", resp.status)
            return True
    except Exception as e:
        print("Telegram 发送失败:", e)
        return False


def main():
    print(f"=== 开始运行监控 | 触发方式: {EVENT_NAME} ===")
    print(f"密钥状态 -> GH_TOKEN:{bool(GH_TOKEN)} | GEMINI:{bool(GEMINI_API_KEY)} | TG_TOKEN:{bool(TG_BOT_TOKEN)} | CHAT_ID:{bool(TG_CHAT_ID)}")

    cache = load_cache()
    all_repos = [(r, "A") for r in CLASS_A_REPOS] + [(r, "B") for r in CLASS_B_REPOS]

    # 检测是否为首次运行，或缓存中仍是旧名单（非区块链仓库）
    existing_keys = set(cache["commits"].keys())
    target_keys = {r for r, _ in all_repos}
    is_reset_or_first = (len(existing_keys & target_keys) == 0)
    if is_reset_or_first:
        cache = {"commits": {}, "releases": {}}

    print(f"缓存状态 -> 是否首次/重置基线: {is_reset_or_first} | 匹配历史仓库数: {len(existing_keys & target_keys)}")

    queue = []
    ok_count = 0
    filtered_count = 0
    err_samples = []

    for repo, rclass in all_repos:
        commits, c_status = gh_get(repo, "commits", 15)
        if c_status == "OK":
            ok_count += 1
        elif len(err_samples) < 3:
            err_samples.append(f"{repo}: {c_status}")

        valid_commits = [c for c in commits if isinstance(c, dict) and "sha" in c]
        if valid_commits:
            latest_sha = valid_commits[0]["sha"]
            last_sha = cache["commits"].get(repo, "")

            if not is_reset_or_first and last_sha and latest_sha != last_sha:
                new_items = []
                for c in valid_commits:
                    if c["sha"] == last_sha:
                        break
                    new_items.append(c)

                for c in reversed(new_items):
                    commit_info = c.get("commit", {})
                    msg = commit_info.get("message", "")
                    first_line = msg.splitlines()[0] if msg else "No message"
                    author = commit_info.get("author", {}).get("name", "Unknown")
                    login = (c.get("author") or {}).get("login", "")
                    merge_date = to_beijing_time(commit_info.get("committer", {}).get("date", ""))
                    html_url = c.get("html_url", "")
                    short_sha = c["sha"][:7]

                    if should_keep_commit(rclass, author, login, first_line):
                        queue.append({
                            "type": "COMMIT",
                            "repo": repo,
                            "rclass": rclass,
                            "title": first_line,
                            "body": msg,
                            "author": author,
                            "time": merge_date,
                            "url": html_url,
                            "extra": short_sha
                        })
                    else:
                        filtered_count += 1

            cache["commits"][repo] = latest_sha

        if rclass == "B":
            releases, _ = gh_get(repo, "releases", 5)
            non_draft = [r for r in releases if isinstance(r, dict) and not r.get("draft", False) and r.get("tag_name")]
            if non_draft:
                rel = non_draft[0]
                tag = rel["tag_name"]
                last_tag = cache["releases"].get(repo, "")
                if not is_reset_or_first and last_tag and tag != last_tag:
                    rel_type = "预发布版 (Pre-release)" if rel.get("prerelease") else "正式版 (Mainnet/Stable)"
                    queue.append({
                        "type": "RELEASE",
                        "repo": repo,
                        "rclass": rclass,
                        "title": rel.get("name") or tag,
                        "body": rel.get("body") or "无发布说明",
                        "author": rel_type,
                        "time": to_beijing_time(rel.get("published_at", "")),
                        "url": rel.get("html_url", ""),
                        "extra": tag
                    })
                cache["releases"][repo] = tag

    save_cache(cache)
    print(f"扫描完成 -> 成功抓取仓库: {ok_count}/{len(all_repos)} | 过滤噪音: {filtered_count} 条 | 命中推送: {len(queue)} 条")
    if err_samples:
        print("异常样例:", err_samples)

    if is_reset_or_first:
        msg = (
            f"✅ 区块链监控列表已恢复并建立基线！\n"
            f"📦 监控仓库：57 个（Class A 治理/协议 8 个 + Class B 公链节点 49 个）\n"
            f"📡 连通检测：成功抓取 {ok_count}/{len(all_repos)} 个仓库\n"
            f"🤖 AI 引擎：Gemini 2.5 Flash 已就绪，后续命中规则将自动研判推送。"
        )
        send_tg(msg)
        return

    if not queue:
        if EVENT_NAME == "workflow_dispatch":
            err_note = f"\n⚠️ 异常样例: {err_samples[0]}" if err_samples else ""
            msg = (
                f"✅ 手动测试连通成功！\n"
                f"成功扫描区块链仓库：{ok_count}/{len(all_repos)} 个\n"
                f"过滤常规噪音：{filtered_count} 条\n"
                f"命中重要动态：0 条{err_note}"
            )
            send_tg(msg)
        return

    for idx, item in enumerate(queue[:15], 1):
        if item["type"] == "RELEASE":
            analysis = ask_gemini(item["repo"], item["rclass"], f"Release {item['extra']}", item["title"], item["body"])
            text = (
                f"🚀🚨【正式版本发布 / 发版双轨警报】\n"
                f"📦 仓库：{item['repo']}\n"
                f"🏷️ 版本：{item['extra']} ({item['author']})\n"
                f"📌 标题：{item['title']}\n"
                f"⏰ 时间(北京)：{item['time']}\n"
                f"🤖 AI 研判：\n{analysis}\n"
                f"🔗 详情：{item['url']}"
            )
        else:
            class_tag = "Class A 治理/规范" if item["rclass"] == "A" else "Class B 核心节点"
            analysis = ask_gemini(item["repo"], item["rclass"], f"Commit {item['extra']}", item["title"], item["body"])
            text = (
                f"📦【{class_tag}】{item['repo']}\n"
                f"👤 提交者：{item['author']}\n"
                f"⏰ 时间(北京)：{item['time']}\n"
                f"📝 标题：{item['title']}\n"
                f"🤖 AI 研判：\n{analysis}\n"
                f"🔗 详情：{item['url']}"
            )
        send_tg(text)
        if idx < len(queue[:15]):
            time.sleep(3.2)

    if len(queue) > 15:
        send_tg(f"⚠️ 本轮共有 {len(queue)} 条重要动态，已推送前 15 条，其余 {len(queue) - 15} 条已跳过以防刷屏。")


if __name__ == "__main__":
    main()
