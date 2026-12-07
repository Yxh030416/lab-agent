"""
本地规则版 Agent（无大模型时的降级方案）
=======================================

当 .env 里没有配置有效的 OPENAI_API_KEY 时，走这条链路。
它用规则解析意图 + 真实的 RAG 检索 + 真实的工具调用，
产出的结论和事件流与「大模型版」完全一致（status / tool_start / tool_end / token / done）。

意义：
1. 项目可以开箱即跑，没有 key 也能演示完整链路
2. 面试时可以对比说明：同一套工具和业务逻辑，换掉「决策层」而已
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Dict, Generator, List

from sqlalchemy.orm import Session

from app.ai import rag, tools

STATUS_OK = True


def _parse_day(text: str) -> str:
    """从自然语言里解析日期。"""
    today = datetime.now()
    if "后天" in text:
        return (today + timedelta(days=2)).strftime("%Y-%m-%d")
    if "明天" in text:
        return (today + timedelta(days=1)).strftime("%Y-%m-%d")
    if "今天" in text:
        return today.strftime("%Y-%m-%d")
    m = re.search(r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})", text)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m = re.search(r"(\d{1,2})月(\d{1,2})[日号]", text)
    if m:
        return f"{today.year}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    return ""


def _parse_times(text: str) -> tuple[str, str]:
    """解析时段，支持 14:00、下午2点、9点到11点。"""
    t = text
    # 下午/晚上 → +12
    pm = any(k in t for k in ("下午", "晚上", "傍晚"))

    m = re.search(r"(\d{1,2})[:：](\d{2})\s*(?:-|到|至|~)\s*(\d{1,2})[:：](\d{2})", t)
    if m:
        h1, m1, h2, m2 = map(int, m.groups())
        if pm and h1 < 12:
            h1 += 12
        if pm and h2 < 12 and h2 <= h1 - 12 + 12:
            h2 += 12
        return f"{h1:02d}:{m1:02d}", f"{h2:02d}:{m2:02d}"

    m = re.search(r"(\d{1,2})\s*点\s*(?:到|至|-|~)\s*(\d{1,2})\s*点", t)
    if m:
        h1, h2 = int(m.group(1)), int(m.group(2))
        if pm:
            h1 = h1 + 12 if h1 < 12 else h1
            h2 = h2 + 12 if h2 < 12 else h2
        return f"{h1:02d}:00", f"{h2:02d}:00"

    m = re.search(r"(\d{1,2})\s*点", t)
    if m:
        h = int(m.group(1))
        if pm and h < 12:
            h += 12
        return f"{h:02d}:00", f"{h + 2:02d}:00"

    return "", ""


def _extract_lab(text: str, db: Session) -> Dict[str, Any] | None:
    """从文本里匹配实验室（按名称关键词）。"""
    r = tools.dispatch("list_labs", {}, db, user_id=0)
    labs = r.get("data", [])
    # 优先完整名称
    for lab in labs:
        if lab["name"] in text:
            return lab
    # 再按关键词
    for lab in labs:
        for kw in (lab["tags"] or "").split(","):
            kw = kw.strip()
            if kw and kw in text:
                return lab
    return None


def _is_rule_question(text: str) -> bool:
    keys = ("几点", "多久", "多久", "规则", "规定", "能约", "可以约", "提前", "取消", "违约",
            "审核", "关门", "开门", "时间", "赔偿", "损坏", "培训", "允许", "可以带")
    return any(k in text for k in keys)


def run_stream(
    db: Session, user_id: int, message: str, history: List[Dict[str, str]], confirmed: bool
) -> Generator[Dict[str, Any], None, None]:
    text = message.strip()
    yield {"event": "status", "data": {"text": "正在检索知识库与业务数据…"}}

    # ---------------- 1. 规则类问题 → RAG
    if _is_rule_question(text) and not _parse_day(text):
        yield {"event": "tool_start", "data": {"name": "检索知识库", "args": {"q": text}}}
        hits = rag.retrieve(text, k=2)
        yield {
            "event": "tool_end",
            "data": {"name": "检索知识库", "result": [{"section": h["section"], "content": h["content"][:120]} for h in hits]},
        }
        if hits:
            body = hits[0]["content"].replace("\n-", "\n·").strip()
            answer = f"【{hits[0]['section']}】\n{body}"
        else:
            answer = "知识库里没有找到相关规定，建议联系管理员确认。"
        yield {"event": "token", "data": {"text": answer}}
        yield {"event": "done", "data": {"ok": True, "engine": "local"}}
        return

    # ---------------- 2. 预约 / 查询意图
    day = _parse_day(text)
    start, end = _parse_times(text)
    lab = _extract_lab(text, db)

    if not day:
        yield {"event": "token", "data": {"text": "请告诉我具体是哪一天，比如「明天下午」或「12月10日上午」。"}}
        yield {"event": "done", "data": {"ok": True, "engine": "local"}}
        return

    # 2.1 只查询空闲
    if not start or not any(k in text for k in ("约", "订", "预定", "预约", "帮我定")):
        yield {"event": "tool_start", "data": {"name": "query_available_slots", "args": {"day": day}}}
        r = tools.dispatch(
            "query_available_slots",
            {"day": day, "lab_id": lab["lab_id"] if lab else None},
            db, user_id,
        )
        yield {"event": "tool_end", "data": {"name": "query_available_slots", "result": r}}

        slots = r.get("data", [])
        if not slots:
            yield {"event": "token", "data": {"text": f"{day} 没有查到空闲时段，可能要换一天看看。"}}
        else:
            lines = [f"{day} 还有这些空闲时段："]
            for s in slots[:6]:
                lines.append(f"· {s['lab_name']}　{s['start_time']}-{s['end_time']}（可容纳 {s['capacity']} 人）")
            lines.append("\n要我帮你约其中某个时段吗？告诉我实验室和时间就行。")
            yield {"event": "token", "data": {"text": "\n".join(lines)}}
        yield {"event": "done", "data": {"ok": True, "engine": "local"}}
        return

    # 2.2 创建预约
    if not lab:
        yield {"event": "token", "data": {"text": "没听出你要约哪个实验室，可以告诉我名字或关键词，比如「3D打印」「人工智能」。"}}
        yield {"event": "done", "data": {"ok": True, "engine": "local"}}
        return

    args = {
        "lab_id": lab["lab_id"],
        "day": day,
        "start_time": start,
        "end_time": end,
        "purpose": "AI 助手创建",
    }

    # 冲突校验
    yield {"event": "tool_start", "data": {"name": "check_booking_conflict", "args": args}}
    chk = tools.dispatch("check_booking_conflict", {k: args[k] for k in
                        ("lab_id", "day", "start_time", "end_time")}, db, user_id)
    yield {"event": "tool_end", "data": {"name": "check_booking_conflict", "result": chk}}

    if not chk.get("available"):
        yield {"event": "token", "data": {"text": f"这个时段约不了：{chk.get('reason', '不可用')}。换个时间试试？"}}
        yield {"event": "done", "data": {"ok": True, "engine": "local"}}
        return

    summary = f"{lab['name']}　{day}　{start}-{end}"

    if not confirmed:
        yield {"event": "tool_start", "data": {"name": "create_booking", "args": args}}
        yield {
            "event": "tool_end",
            "data": {
                "name": "create_booking",
                "result": {
                    "ok": False,
                    "need_confirm": True,
                    "error": "用户尚未确认，已拦截（写操作守卫生效）",
                },
            },
        }
        yield {
            "event": "token",
            "data": {
                "text": (
                    f"确认一下：{summary}，用途「AI 助手创建」。\n\n"
                    "⚠️ 这次我没有直接提交——创建预约属于写操作，需要你先确认。\n"
                    "勾选下方的「我已确认预约信息」，再发一次就帮你落单。"
                )
            },
        }
        yield {"event": "done", "data": {"ok": True, "engine": "local", "need_confirm": True}}
        return

    yield {"event": "tool_start", "data": {"name": "create_booking", "args": args}}
    r = tools.dispatch("create_booking", args, db, user_id)
    yield {"event": "tool_end", "data": {"name": "create_booking", "result": r}}

    if r.get("ok"):
        yield {"event": "token", "data": {"text": f"已提交预约申请（#{r.get('booking_id')}），等待管理员审核。\n地点：{summary}"}}
    else:
        yield {"event": "token", "data": {"text": f"创建失败：{r.get('error')}"}}
    yield {"event": "done", "data": {"ok": bool(r.get("ok")), "engine": "local"}}
