import os
import json
import time
import urllib.request
import urllib.error

GH_TOKEN = os.environ.get("GH_TOKEN", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN", "")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "")
EVENT_NAME = os.environ.get("GITHUB_EVENT_NAME", "")

CACHE_FILE = "cache.json"

CORE_REPOS = [
    "Wei-Shaw/sub2api",
    "quantum-nous/new-api",
    "Calcium-Ion/new-api",
    "martialbe/one-api",
    "songquanpeng/one-api",
    "deanxv/claude-code-router",
    "musistudio/claude-code-router",
    "BerriAI/litellm",
    "Portkey-AI/gateway",
    "bricks-llm/bricksllm",
    "Kong/ai-gateway",
    "cloudflare/ai-gateway",
    "Helicone/helicone",
    "tensorzero/tensorzero",
    "router-for-me/CLIProxyAPI",
    "justlovemaki/AIClient-2-API",
    "zhu327/gemini-balance",
    "snailyp/gemini-balance",
    "antergone/palm-netlify-proxy",
    "PublicAffairs/openai-gemini",
    "simonw/llm",
    "openrouter/openrouter-runner",
    "Veloera/Veloera",
    "VoAPI/VoAPI",
    "ai-shifu/ChatFiles",
    "lobehub/lobe-chat",
    "ChatGPTNextWeb/NextChat",
    "open-webui/open-webui",
    "danny-avila/LibreChat",
    "mintplex-labs/anything-llm",
    "langgenius/dify",
    "labring/FastGPT",
    "infiniflow/ragflow",
    "chatchat-space/Langchain-Chatchat",
    "vllm-project/vllm",
    "sgl-project/sglang",
    "ollama/ollama",
    "ggml-org/llama.cpp",
    "mudler/LocalAI",
    "xorbitsai/inference"
]

PROXY_REPOS = [
    "2dust/v2rayN",
    "MatsuriDayo/nekoray",
    "clash-verge-rev/clash-verge-rev",
    "MetaCubeX/mihomo",
    "SagerNet/sing-box",
    "XTLS/Xray-core",
    "v2fly/v2ray-core",
    "hiddify/hiddify-app",
    "233boy/sing-box",
    "mack-a/v2ray-agent",
    "yonggekkk/sing-box-yg",
    "fscarmen/sing-box",
    "P3TERX/warp.sh",
    "fscarmen/warp",
    "teddysun/across",
    "FranzKafkaYu/x-ui",
    "MHSanaei/3x-ui"
]


def load_cache():
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"commits": {}, "releases": {}}


def save_cache(data):
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def gh_get(repo, endpoint, per_page=30):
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


def ask_gemini(repo, rclass, kind, title, body, url):
    if not GEMINI_API_KEY:
        return "（未配置 GEMINI_API_KEY）"
    host = "https://generativelanguage." + "googleapis.com"
    api_url = f"{host}/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"

    role_hint = (
        "AI中转网关/大模型接口聚合/Token分发与推理框架"
        if rclass == "CORE"
        else "网络代理内核/客户端工具"
    )
    prompt = f"""你是资深开源技术情报分析员。请用简体中文简洁客观分析以下 GitHub 动态，严格控制在 150 字以内，不要使用 Markdown 复杂格式：
仓库：{repo}（定位：{role_hint}）
类型：{kind}
标题：{title}
详情：{body[:1200]}

请分三点输出（每点一行）：
1. 核心改动：一句话概括改了什么或修了什么。
2. 业务影响：对中转站运营、Token计费、模型兼容性或节点稳定性有何影响。
3. 行动建议：是否需要立刻关注/升级/测试（无重大影响写“常规更新，暂无需操作”）。"""

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 400}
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
    is_first_run = (len(cache["commits"]) == 0 and len(cache["releases"]) == 0)
    print(f"缓存状态 -> 是否首次初始化: {is_first_run} | 已记录仓库数: {len(cache['commits'])}")

    all_repos = [(r, "CORE") for r in CORE_REPOS] + [(r, "PROXY") for r in PROXY_REPOS]
    queue = []
    ok_count = 0
    err_samples = []

    for repo, rclass in all_repos:
        commits, c_status = gh_get(repo, "commits", 30)
        releases, r_status = gh_get(repo, "releases", 10)

        if c_status == "OK":
            ok_count += 1
        elif len(err_samples) < 3:
            err_samples.append(f"{repo}: {c_status}")

        latest_commits = [c["sha"] for c in commits if isinstance(c, dict) and "sha" in c]
        latest_releases = [str(r["id"]) for r in releases if isinstance(r, dict) and "id" in r]

        old_commits = set(cache["commits"].get(repo, []))
        old_releases = set(cache["releases"].get(repo, []))

        if not is_first_run:
            for c in commits:
                if not isinstance(c, dict) or "sha" not in c:
                    continue
                sha = c["sha"]
                if sha not in old_commits:
                    msg = c.get("commit", {}).get("message", "")
                    title = msg.splitlines()[0] if msg else "No message"
                    html_url = c.get("html_url", "")
                    queue.append((repo, rclass, "Commit", title, msg, html_url))

            for r in releases:
                if not isinstance(r, dict) or "id" not in r:
                    continue
                rid = str(r["id"])
                if rid not in old_releases:
                    tag = r.get("tag_name", "")
                    name = r.get("name") or tag
                    body = r.get("body") or ""
                    html_url = r.get("html_url", "")
                    queue.append((repo, rclass, f"Release {tag}", name, body, html_url))

        if latest_commits:
            cache["commits"][repo] = latest_commits
        if latest_releases:
            cache["releases"][repo] = latest_releases

    save_cache(cache)
    print(f"扫描完成 -> 成功抓取仓库: {ok_count}/{len(all_repos)} | 发现新动态: {len(queue)} 条")
    if err_samples:
        print("异常样例:", err_samples)

    if is_first_run:
        msg = (
            f"✅ Token GitHub 监控首次初始化完成！\n"
            f"已成功建立 {ok_count}/{len(all_repos)} 个仓库基线缓存。\n"
            f"后续有新 Commit 或 Release 将自动推送 AI 分析。"
        )
        send_tg(msg)
        return

    if not queue:
        if EVENT_NAME == "workflow_dispatch":
            err_note = f"\n⚠️ 异常样例: {err_samples[0]}" if err_samples else ""
            msg = (
                f"✅ 手动测试连通成功！\n"
                f"成功扫描仓库：{ok_count}/{len(all_repos)} 个\n"
                f"新增动态：0 条（当前所有仓库均已是最新状态）{err_note}"
            )
            send_tg(msg)
        return

    for idx, (repo, rclass, kind, title, body, url) in enumerate(queue[:15], 1):
        tag_label = "🔥核心中转/AI" if rclass == "CORE" else "🌐代理工具"
        analysis = ask_gemini(repo, rclass, kind, title, body, url)
        text = (
            f"【{tag_label}】{repo}\n"
            f"📌 类型：{kind}\n"
            f"📝 标题：{title}\n"
            f"🤖 AI解读：\n{analysis}\n"
            f"🔗 链接：{url}"
        )
        send_tg(text)
        if idx < len(queue[:15]):
            time.sleep(3.2)

    if len(queue) > 15:
        send_tg(f"⚠️ 本轮共有 {len(queue)} 条更新，已推送前 15 条，其余 {len(queue) - 15} 条已跳过以防刷屏。")


if __name__ == "__main__":
    main()
