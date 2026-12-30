import os
import re
import json
import time
import html
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta

GH_TOKEN = os.environ.get("GH_TOKEN", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN", "")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "")
TG_CHAT_ID_2 = os.environ.get("TG_CHAT_ID_2", "")
EVENT_NAME = os.environ.get("GITHUB_EVENT_NAME", "")

CACHE_DIR = ".commit_cache"
MAX_RUN_SECONDS = 45 * 60

CLASS_A_REPOS = [
    "starknet-io/SNIPs", "sui-foundation/sips", "ArbitrumFoundation/governance", "ZKsync-Association/zk-governance",
    "aave-dao/aave-proposals-v3", "ethereum/consensus-specs", "ethereum-optimism/specs", "monad-crypto/protocols",
    "solana-foundation/solana-improvement-documents", "bitcoin/bips", "ethereum/EIPs", "cosmos/cips"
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
    "celestiaorg/celestia-app", "Uniswap/v4-core", "Uniswap/governance", "hyperliquid-dex/node",
    "pendle-finance/pendle-core-v2-public", "sky-ecosystem/dss", "smartcontractkit/chainlink", "lidofinance/core",
    "wormhole-foundation/wormhole", "ethena-labs/ethena-minting-client",
    "FraxFinance/fraxtal-contracts", "FraxFinance/fraxtal-node", "FraxFinance/frax-solidity",
    "ondoprotocol/rwa-contracts", "curvefi/curve-dao-contracts", "compound-finance/comet", "aave/aave-v3-origin",
    "kaspanet/rusty-kaspa", "zeta-chain/node", "akash-network/node", "Instadapp/fluid-contracts-public",
    "drift-labs/protocol-v2", "MystenLabs/deepbookv3", "OrderlyNetwork/contract-evm", "AztecProtocol/aztec-packages",
    "Irys-xyz/irys", "subsquid/subsquid-network-contracts",
    "safe-fndn/safe-smart-account", "clanker-devco/v4-contracts", "ourzora/zora-protocol", "soonlabs/agave",
    "mind-network/mind-sap-contracts", "mind-network/mind-restaking-contracts", "b2network/b2-zkevm-node"
]

STRICT_WHITELIST_REPOS = {
    "AztecProtocol/aztec-packages",
    "ourzora/zora-protocol"
}

BOT_RE = re.compile(r"(dependabot|renovate|github-actions|mergify)\[bot\]|^dependabot$|^renovate$", re.I)

HARD_NOISE_RE = re.compile(
    r"(^(ci|lint|style|typo|log|snapshot|natspec|rpc|jsonrpc|cli|tui|gui)(\([^)]+\))?[/:]|"
    r"^fix\((rpc|cli|prune|provider|updating-changelog|ci)\):|"
    r"(buildkite|influxdb|smoke tests?|compiler cache|pin every action|published wheels?|scheduled nightly tag|bridge-ui))",
    re.I
)

CHORE_NOISE_RE = re.compile(r"^chore(\([^)]+\))?:", re.I)

WHITE_RE = re.compile(
    r"((?<!key\s)\breleases?\b|mainnet|hardfork|hard-fork|hard fork|fork|activation|upgrade|epoch|protocol[ _-]?version|"
    r"emission|tokenomics|fee|fee[ _-]?switch|burn|buyback|inflation|halving|airdrop|vault|oracle|"
    r"staking|reward|slash|governance|compliance|freeze|umbrella|frxusd|mint|l1-contracts|sequencer|"
    r"derivation|consensus|state[-_ ]?sync|mempool|post[-_ ]?quantum|ml[-_ ]?dsa|hyperlane|ibc|embed\s+v[0-9]+\.[0-9]+|"
    r"(^|[^a-z0-9])(eip|sip|cip|nep|bip|simd|adr|erc|brc)[ -]?[0-9]+|"
    r"(^|[^a-z0-9])(nu[0-9]+|eth/[0-9]+|pre-v[0-9]+))",
    re.I
)

SEARCH_TRIGGER_RE = re.compile(
    r"(release|mainnet|hardfork|hard-fork|fork|upgrade|emergency|hotfix|security|vulnerab|exploit|hack|"
    r"recovery|halt|pause|freeze|post[-_ ]?quantum|migration|revert|incident|slash|governance|airdrop)",
    re.I
)

TEST_STRICT_WHITE_RE = re.compile(
    r"((^|[^a-z0-9])(eip|sip|cip|nep|bip|simd|adr|erc|brc)[ -]?[0-9]+|"
    r"(^|[^a-z0-9])(nu[0-9]+|eth/[0-9]+|pre-v[0-9]+)|post[-_ ]?quantum|ml[-_ ]?dsa)",
    re.I
)

BLACK_RE = re.compile(
    r"^(docs?|tests?|fuzz|build|refactor|fix\(test\))([(:]|$)",
    re.I
)

BREAKING_RE = re.compile(r"^[a-z0-9_-]+(\([^)]+\))?!:", re.I)
STRICT_FEAT_RE = re.compile(r"^(\[feat\]|feat(\([^)]+\))?!?:)", re.I)
SQUASH_PR_RE = re.compile(r"\(#\d+\)$")


def to_bj_time(iso_str):
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return dt.astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return iso_str


def should_keep(repo, rclass, author, login, title):
    if rclass == "A":
        return True
    if BOT_RE.search(f"{author} {login}"):
        return False
    if HARD_NOISE_RE.search(title):
        return False
    if re.match(r"^(tests?|fuzz|fix\(test\))([(:]|$)", title, re.I):
        if BREAKING_RE.search(title):
            return True
        return bool(TEST_STRICT_WHITE_RE.search(title))
    if WHITE_RE.search(title):
        return True
    if repo in STRICT_WHITELIST_REPOS:
        return bool(BREAKING_RE.search(title) or STRICT_FEAT_RE.search(title))
    if BREAKING_RE.search(title):
        return True
    if CHORE_NOISE_RE.search(title) or BLACK_RE.search(title):
        return False
    return True


def http_json(url, headers=None, payload=None, timeout=45):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = ""
        try:
            err_body = e.read().decode("utf-8", errors="ignore")[:250].replace("\n", " ")
        except Exception:
            pass
        raise RuntimeError(f"HTTP Error {e.code}: {e.reason} | {err_body}")


def gh_get(repo, path):
    url = "https://api." + "github.com" + f"/repos/{repo}/{path}"
    h = {"Accept": "application/vnd.github+json", "User-Agent": "Monitor"}
    if GH_TOKEN:
        h["Authorization"] = f"Bearer {GH_TOKEN}"
    try:
        return http_json(url, h, timeout=20)
    except Exception as e:
        print(f"    ⚠️ GitHub API 请求失败 [{repo}/{path}]: {e}")
        return None


def get_commit_diff_context(repo, sha, max_chars=900):
    detail = gh_get(repo, f"commits/{sha}")
    if not isinstance(detail, dict):
        return ""
    files = detail.get("files") or []
    if not files:
        return ""
    snippets = []
    used = 0
    for f in files[:6]:
        fname = f.get("filename", "")
        status = f.get("status", "")
        patch = (f.get("patch") or "").strip()
        if len(patch) > 320:
            patch = patch[:320] + "..."
        block = f"[{status}] {fname}\n{patch}" if patch else f"[{status}] {fname}"
        if used + len(block) > max_chars:
            break
        snippets.append(block)
        used += len(block)
    return "\n".join(snippets)


def ask_gemini(repo, rclass, kind, title, body):
    if not GEMINI_API_KEY:
        return "未配置 GEMINI_API_KEY"
    need_search = (
        rclass == "A"
        or kind.startswith("Release")
        or bool(BREAKING_RE.search(title))
        or bool(SEARCH_TRIGGER_RE.search(f"{title} {body[:300]}"))
    )
    search_hint = "（如检索到近期相关公告或事件背景请结合分析）" if need_search else ""
    prompt = (
        f"你是区块链技术情报员，用简体中文160字内分三点客观分析（勿用Markdown）{search_hint}：\n"
        f"仓库：{repo}（{rclass}类）\n类型：{kind}\n标题：{title}\n详情：{body[:1400]}\n"
        f"1.核心改动 2.链上/代币影响 3.关注建议"
    )
    base = "https://generativelanguage." + "google" + "apis" + "." + "com/v1beta"
    models = [
        "gemini-4-hydrogen",
        "gemini-3.6-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3-flash",
        "gemini-2.5-flash-lite",
        "gemma-4-31b-it",
        "gemma-4-31b",
        "gemma-4-26b-it",
        "gemma-4-26b",
        "gemini-3.8-flash"
    ]
    no_thinking_budget_models = {"gemini-3.5-flash-lite", "gemini-3.6-flash"}
    for m in models:
        u = f"{base}/models/{m}:generateContent?key={GEMINI_API_KEY}"
        gen_cfg = {"maxOutputTokens": 4096}
        if not m.startswith("gemma-") and m not in no_thinking_budget_models:
            gen_cfg["thinkingConfig"] = {"thinkingBudget": 0}
        use_search_now = need_search and not m.startswith("gemma-")
        for attempt in range(2):
            body_obj = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": gen_cfg
            }
            if use_search_now:
                body_obj["tools"] = [{"googleSearch": {}}]
            try:
                res = http_json(u, {"Content-Type": "application/json"}, body_obj, timeout=50)
                parts = res["candidates"][0]["content"].get("parts", [])
                final_texts = [p.get("text", "") for p in parts if not p.get("thought") and p.get("text")]
                ans = "".join(final_texts).strip()
                if not ans:
                    raise RuntimeError("返回正文为空（仅包含思考过程或无有效文本）")
                mode_tag = "+联网" if use_search_now else ""
                print(f"    🤖 AI 分析成功 (使用模型: {m}{mode_tag})")
                return ans
            except Exception as e:
                err_str = str(e)
                if use_search_now and ("400" in err_str or "googleSearch" in err_str or "Tool" in err_str):
                    print(f"    🌐 模型 {m} 不支持联网工具，自动降级为离线模式重试...")
                    use_search_now = False
                    continue
                if "429" in err_str:
                    print(f"    ⏳ 模型 {m} 触发限流(429)，切换下一个模型...")
                    time.sleep(1.5)
                    break
                elif "503" in err_str and attempt == 0:
                    print(f"    🔄 模型 {m} 瞬时过载(503)，等待 4 秒后重试一次...")
                    time.sleep(4)
                    continue
                elif "404" in err_str or "400" in err_str:
                    print(f"    🚫 模型 {m} 跳过({err_str})")
                    break
                else:
                    print(f"    ⚠️ 模型 {m} 异常({err_str})，尝试下一个...")
                    time.sleep(2)
                    break
    print("    ❌ 所有模型均不可用或已达限额")
    return "AI 研判暂不可用（触发接口限流，请稍后关注）"


def throttle_sleep(repo_events):
    if repo_events > 3:
        print(f"    🛡️ 单仓库连续推送第 {repo_events} 条，触发防刷屏平滑冷却 (6.0秒)...")
        time.sleep(6.0)
    else:
        time.sleep(3.5)


def send_tg(text, target=None):
    ids = [target] if target else [x for x in [TG_CHAT_ID, TG_CHAT_ID_2] if x]
    if not TG_BOT_TOKEN or not ids:
        return
    u = "https://" + "api.telegram.org" + f"/bot{TG_BOT_TOKEN}/sendMessage"
    for cid in ids:
        for attempt in range(3):
            try:
                http_json(u, {"Content-Type": "application/json"}, {
                    "chat_id": cid, "parse_mode": "HTML",
                    "text": text[:4096], "disable_web_page_preview": True
                })
                print(f"    📨 TG 推送成功 -> {cid}")
                time.sleep(1)
                break
            except Exception as e:
                print(f"    ⚠️ TG 发送失败 (第 {attempt + 1}/3 次) [{cid}]: {e}")
                time.sleep(3)


def send_tg_split(raw_t, ai_t):
    if TG_CHAT_ID:
        send_tg(raw_t, TG_CHAT_ID)
    if TG_CHAT_ID_2:
        send_tg(ai_t, TG_CHAT_ID_2)


def read_f(p):
    return open(p, "r", encoding="utf-8").read().strip() if os.path.exists(p) else ""


def write_f(p, v):
    with open(p, "w", encoding="utf-8") as f:
        f.write(v)


def read_json_set(p):
    if not os.path.exists(p):
        return None
    try:
        with open(p, "r", encoding="utf-8") as f:
            return set(json.load(f))
    except Exception:
        return set()


def write_json_set(p, s):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(sorted(list(s))[-300:], f)


def write_json_str_set(p, s):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(sorted(list(s))[-500:], f)


def main():
    start_time = time.time()
    os.makedirs(CACHE_DIR, exist_ok=True)
    repos = [(r, "A") for r in CLASS_A_REPOS] + [(r, "B") for r in CLASS_B_REPOS]
    total_repos = len(repos)
    sent = 0
    active_repos = []

    print(f"🚀 开始巡检，共 {total_repos} 个仓库 (A类: {len(CLASS_A_REPOS)} 个, B类: {len(CLASS_B_REPOS)} 个)\n" + "=" * 50)

    for idx, (repo, rclass) in enumerate(repos, 1):
        if time.time() - start_time > MAX_RUN_SECONDS:
            print(f"\n⏰ 运行已达 {MAX_RUN_SECONDS // 60} 分钟安全上限，主动退出以保障保存缓存。")
            break

        print(f"[{idx}/{total_repos}] 检查 {repo} ({rclass}类)...")
        repo_events = 0

        key = repo.replace("/", "_")
        pr_cache_file = os.path.join(CACHE_DIR, f"{key}_prs.json")
        seen_prs = read_json_set(pr_cache_file)
        is_first_pr_run = seen_prs is None
        if seen_prs is None:
            seen_prs = set()

        sent_titles_file = os.path.join(CACHE_DIR, f"{key}_titles.json")
        seen_titles = read_json_set(sent_titles_file) or set()

        merged_shas = set()
        pulls = gh_get(repo, "pulls?state=closed&sort=updated&direction=desc&per_page=15")
        if isinstance(pulls, list) and pulls:
            new_merged_prs = []
            for pr in pulls:
                merged_at = pr.get("merged_at")
                if not merged_at:
                    continue
                pr_num = pr.get("number")
                base_info = pr.get("base") or {}
                target_branch = base_info.get("ref", "")
                default_branch = (base_info.get("repo") or {}).get("default_branch", "")
                if default_branch and target_branch != default_branch:
                    continue
                m_sha = pr.get("merge_commit_sha")
                if m_sha:
                    merged_shas.add(m_sha)
                head_sha = (pr.get("head") or {}).get("sha")
                if head_sha:
                    merged_shas.add(head_sha)
                if is_first_pr_run:
                    seen_prs.add(pr_num)
                elif pr_num not in seen_prs:
                    seen_prs.add(pr_num)
                    new_merged_prs.append(pr)

            write_json_set(pr_cache_file, seen_prs)
            if is_first_pr_run:
                print(f"    🆕 首次运行，已建立 PR 历史基线 ({len(seen_prs)} 条)")

            for pr in reversed(new_merged_prs):
                title = pr.get("title") or ""
                user_obj = pr.get("user") or {}
                login = user_obj.get("login", "")
                pr_num = pr.get("number")
                if not should_keep(repo, rclass, login, login, title):
                    print(f"    ⏭️ 过滤低价值 PR #{pr_num}: {title[:60]}")
                    continue
                norm_t = title.strip().lower()
                if norm_t in seen_titles:
                    print(f"    ♻️ 跳过重复标题 PR #{pr_num}: {title[:60]}")
                    continue
                seen_titles.add(norm_t)
                print(f"    ✨ 发现新合并 PR #{pr_num}: {title[:60]}")
                bj_time = to_bj_time(pr.get("merged_at", ""))
                body_raw = pr.get("body") or "无详细说明"
                full_msg = f"Merge PR #{pr_num}: {title}\n\n{body_raw}"
                safe_msg = full_msg[:2200] + ("...(内容过长已截断)" if len(full_msg) > 2200 else "")
                raw_text = (
                    f"📦 <b>仓库:</b> {repo}\n"
                    f"👤 <b>合并作者:</b> {html.escape(login)}\n"
                    f"⏰ <b>合并时间(北京):</b> {bj_time}\n"
                    f"🔗 <b>详情:</b> <a href=\"{pr.get('html_url', '')}\">查看 PR (#{pr_num})</a>\n\n"
                    f"📝 <b>变动内容:</b>\n{html.escape(safe_msg)}"
                )
                ai = ask_gemini(repo, rclass, f"Merged PR #{pr_num}", title, body_raw)
                ai_text = f"{raw_text}\n\n🤖 <b>AI 研判:</b>\n{html.escape(ai)}"
                send_tg_split(raw_text, ai_text)
                sent += 1
                repo_events += 1
                throttle_sleep(repo_events)

        commits = gh_get(repo, "commits?per_page=10")
        if isinstance(commits, list) and commits:
            top = commits[0]["sha"]
            cf = os.path.join(CACHE_DIR, key)
            last = read_f(cf)
            if top != last:
                write_f(cf, top)
                if not last:
                    print(f"    🆕 首次运行，已建立 Commit 基线 ({top[:7]})")
                items = []
                for c in commits:
                    if c["sha"] == last:
                        break
                    items.append(c)
                    if not last:
                        break
                for c in reversed(items):
                    c_sha = c["sha"]
                    if c_sha in merged_shas:
                        continue
                    msg = c["commit"]["message"]
                    title = msg.splitlines()[0] if msg else ""
                    if len(c.get("parents", [])) >= 2 or bool(SQUASH_PR_RE.search(title.strip())):
                        continue
                    author = c["commit"]["author"]["name"]
                    login = (c.get("author") or {}).get("login", "")
                    if not should_keep(repo, rclass, author, login, title):
                        print(f"    ⏭️ 过滤低价值 Commit ({c_sha[:7]}): {title[:60]}")
                        continue
                    norm_t = title.strip().lower()
                    if norm_t in seen_titles:
                        print(f"    ♻️ 跳过与已推送 PR 重复的 Commit ({c_sha[:7]}): {title[:60]}")
                        continue
                    seen_titles.add(norm_t)
                    print(f"    ✨ 发现直接推送 Commit ({c_sha[:7]}): {title[:60]}")
                    bj_time = to_bj_time(c["commit"]["committer"]["date"])
                    extra_body = msg
                    if len(msg.strip()) <= len(title.strip()) + 20:
                        diff_ctx = get_commit_diff_context(repo, c_sha)
                        if diff_ctx:
                            extra_body = f"{msg}\n\n代码改动摘要:\n{diff_ctx}"
                    safe_msg = msg[:2200] + ("...(内容过长已截断)" if len(msg) > 2200 else "")
                    raw_text = (
                        f"📦 <b>仓库:</b> {repo}\n"
                        f"👤 <b>直接推送者:</b> {html.escape(author)}\n"
                        f"⏰ <b>推送时间(北京):</b> {bj_time}\n"
                        f"🔗 <b>详情:</b> <a href=\"{c['html_url']}\">查看 Commit ({c_sha[:7]})</a>\n\n"
                        f"📝 <b>变动内容:</b>\n{html.escape(safe_msg)}"
                    )
                    ai = ask_gemini(repo, rclass, "Direct Push", title, extra_body)
                    ai_text = f"{raw_text}\n\n🤖 <b>AI 研判:</b>\n{html.escape(ai)}"
                    send_tg_split(raw_text, ai_text)
                    sent += 1
                    repo_events += 1
                    throttle_sleep(repo_events)

        write_json_str_set(sent_titles_file, seen_titles)

        if rclass == "B":
            rels = gh_get(repo, "releases?per_page=5")
            if isinstance(rels, list):
                valid = [x for x in rels if not x.get("draft")]
                if valid and valid[0].get("tag_name"):
                    rel = valid[0]
                    tag_name = rel["tag_name"]
                    rf = os.path.join(CACHE_DIR, f"{key}_release")
                    last_tag = read_f(rf)
                    if tag_name != last_tag:
                        write_f(rf, tag_name)
                        print(f"    🚀 发现新版本发布: {tag_name} (旧版本: {last_tag or '无'})")
                        rel_name = rel.get("name") or ""
                        bj_pub = to_bj_time(rel.get("published_at", ""))
                        raw_body = rel.get("body") or "无发布说明"
                        safe_body = raw_body[:1400] + ("...(发布说明过长已截断)" if len(raw_body) > 1400 else "")
                        rel_type = "预发布版 (Pre-release)" if rel.get("prerelease") else "正式版 (Mainnet/Stable)"
                        raw_text = (
                            f"🚀🚨【正式版本发布 / 发版双轨警报】\n\n"
                            f"📦 <b>仓库:</b> {repo}\n"
                            f"🏷️ <b>版本号:</b> {html.escape(tag_name)} ({rel_type})\n"
                            f"📌 <b>版本标题:</b> {html.escape(rel_name)}\n"
                            f"⏰ <b>发布时间(北京):</b> {bj_pub}\n"
                            f"🔗 <b>发版详情:</b> <a href=\"{rel['html_url']}\">前往 GitHub Release</a>\n\n"
                            f"📋 <b>更新日志摘要:</b>\n{html.escape(safe_body)}"
                        )
                        ai = ask_gemini(repo, "B", f"Release {tag_name}", rel_name or tag_name, raw_body)
                        ai_text = f"{raw_text}\n\n🤖 <b>AI 研判:</b>\n{html.escape(ai)}"
                        send_tg_split(raw_text, ai_text)
                        sent += 1
                        repo_events += 1
                        throttle_sleep(repo_events)

        if repo_events > 0:
            active_repos.append(f"{repo} ({repo_events}条)")
        else:
            print("    - 无新增动态")

    elapsed = int(time.time() - start_time)
    print("=" * 50)
    print(f"🏁 巡检完成！耗时 {elapsed} 秒，共推送 {sent} 条有效动态。")
    if active_repos:
        print(f"📌 有更新的仓库 ({len(active_repos)} 个): {', '.join(active_repos)}")
    else:
        print("📌 本轮所有仓库均无新增动态。")

    if sent == 0 and EVENT_NAME == "workflow_dispatch":
        send_tg(f"✅ 手动测试成功！双路电报与 {total_repos} 个区块链仓库基线已就绪，当前暂无新增动态。")


if __name__ == "__main__":
    main()
