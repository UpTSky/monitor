import json
import os
import time
import urllib.request

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
TG_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TG_CHAT_ID = os.environ["TELEGRAM_ANALYSIS_CHAT_ID"]
QUEUE_FILE = "/tmp/ai_queue.jsonl"

SYSTEM_PROMPT = """你是资深加密行业技术分析师。我会发给你一批 GitHub 代码提交或 Release 动态（每条带有 [ID: 数字] 标记）。
请逐条审核，严格剔除单元测试、CI构建、依赖库更新、注释文档修改、常规重构等对节点运维和市场无重大影响的工程噪音。
仅针对【主网正式发版、硬分叉升级、重大安全漏洞修补、核心共识/经济参数调整、重磅功能落地、治理提案】输出分析。
输出格式必须严格遵守（不要写长篇新闻稿）：
[ID: 数字]
💡 影响分析：（用2-3句大白话说明技术实质、节点要求及对代币/市场的影响）
===NEXT===
如果本批全部无价值，请只回复：NONE"""


def call_gemini(batch_text):
    host = ".".join(["generativelanguage", "googleapis", "com"])
    path = f"/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_KEY}"
    url = "https://" + host + path
    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"parts": [{"text": batch_text}]}],
        "generationConfig": {"temperature": 0.2},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        return res["candidates"][0]["content"]["parts"][0]["text"].strip()


def send_tg(text):
    host = ".".join(["api", "telegram", "org"])
    url = "https://" + host + f"/bot{TG_TOKEN}/sendMessage"
    for i in range(0, len(text), 3800):
        chunk = text[i : i + 3800]
        payload = {
            "chat_id": TG_CHAT_ID,
            "text": chunk,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        urllib.request.urlopen(req, timeout=30).read()
        time.sleep(3.2)


def main():
    if not os.path.exists(QUEUE_FILE):
        return
    with open(QUEUE_FILE, "r", encoding="utf-8") as f:
        items = [json.loads(line) for line in f if line.strip()]
    if not items:
        return

    item_map = {str(idx): it for idx, it in enumerate(items, 1)}
    batch_size = 15

    for start in range(0, len(items), batch_size):
        sub_ids = [
            str(i)
            for i in range(start + 1, min(start + batch_size, len(items)) + 1)
        ]
        prompt_lines = [
            f"[ID: {i}]\n{item_map[i]['plain'][:1500]}" for i in sub_ids
        ]
        reply = call_gemini("\n\n---\n\n".join(prompt_lines))

        if reply != "NONE" and "[ID:" in reply:
            for block in reply.split("===NEXT==="):
                block = block.strip()
                if not block.startswith("[ID:"):
                    continue
                end_bracket = block.find("]")
                item_id = block[4:end_bracket].strip()
                analysis = block[end_bracket + 1 :].strip()
                if item_id in item_map:
                    final_msg = f"{item_map[item_id]['html']}\n\n{analysis}"
                    send_tg(final_msg)

        if start + batch_size < len(items):
            time.sleep(6)


if __name__ == "__main__":
    main()
