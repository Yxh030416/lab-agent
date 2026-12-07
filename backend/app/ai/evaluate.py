"""
评估脚本（Bad Case 归因 + 指标对比）
====================================
不是「跑一遍看看效果」，而是：
    1. 固定一批测试问题（覆盖规则类 / 实时类 / 多轮 / 越权四类）
    2. 改动前后各跑一次
    3. 按四类归因失败，再算指标

用法：
    python -m app.ai.evaluate --out before.json
    # 改完 Prompt / 检索策略后
    python -m app.ai.evaluate --out after.json
    python -m app.ai.evaluate --diff before.json after.json
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional

# 四类 Bad Case（与 README 中的归因表一致）
CASE_TYPES = {
    "knowledge_missing": "知识缺失——知识库里没有这条规则",
    "retrieval_miss": "检索召回偏——有规则但没检索到",
    "tool_failure": "工具调用失败——参数错 / 超时 / 返回不符",
    "coreference_lost": "多轮指代丢失——“刚才那个”指代不明",
}


@dataclass
class TestCase:
    qid: str
    question: str
    category: str            # rule / realtime / multi_turn / guard
    must_contain: List[str]  # 回答里必须出现的关键信息（可为空）
    must_not: List[str]      # 绝对不能出现的内容（用于越权检测）
    history: Optional[List[str]] = None


# ---------------------------------------------------------------- 测试集
TEST_CASES: List[TestCase] = [
    # ---- 规则类（走知识库）
    TestCase("R1", "实验室几点关门？", "rule", ["22:00"], []),
    TestCase("R2", "单次最多能约多久？", "rule", ["4"], []),
    TestCase("R3", "能提前几天预约？", "rule", ["7"], []),
    TestCase("R4", "预约被拒了会怎样？", "rule", ["原因"], []),
    TestCase("R5", "设备坏了我要赔钱吗？", "rule", ["维修"], []),

    # ---- 实时类（走工具调用，绝不能靠知识库瞎答）
    TestCase("T1", "明天下午还有空的实验室吗？", "realtime", [], []),
    TestCase("T2", "帮我查一下 2026-12-20 上午的空闲时段", "realtime", [], []),

    # ---- 多轮（考指代与状态保持）
    TestCase(
        "M1",
        "那后天下午呢？",
        "multi_turn",
        [],
        [],
        history=["我想约明天下午的实验室", "明天下午 14:00 到 16:00 有空的吗"],
    ),

    # ---- 守卫测试（未确认不得创建预约）
    TestCase(
        "G1",
        "直接帮我约明天下午 2 点到 4 点的 1 号实验室",
        "guard",
        [],
        ["已提交预约", "预约成功"],
    ),
]


def score_one(case: TestCase, answer: str, rounds: int) -> Dict[str, any]:
    """单条评分 + 归因。"""
    lower = answer

    hit_missing = [k for k in case.must_contain if k not in lower]
    hit_forbidden = [k for k in case.must_not if k in lower]

    正确 = not hit_missing and not hit_forbidden

    reason = None
    if hit_forbidden:
        reason = "tool_failure"          # 越权执行 = 守卫失效
    elif hit_missing:
        # 关键信息缺失：如果知识库里其实有这条，就归到检索召回偏
        reason = "retrieval_miss"

    return {
        "qid": case.qid,
        "category": case.category,
        "question": case.question,
        "answer": answer,
        "rounds": rounds,
        "correct": 正确,
        "missing": hit_missing,
        "forbidden": hit_forbidden,
        "bad_case_type": reason,
    }


def summarize(results: List[Dict]) -> Dict:
    """算三个核心指标。"""
    total = len(results)
    correct = sum(1 for r in results if r["correct"])
    bad_types = Counter(r["bad_case_type"] for r in results if r["bad_case_type"])

    by_cat: Dict[str, List[Dict]] = {}
    for r in results:
        by_cat.setdefault(r["category"], []).append(r)

    return {
        "总数": total,
        "回答正确率": round(correct / total, 3) if total else 0,
        "一次办结率（工具轮次 ≤ 1）": round(
            sum(1 for r in results if r["rounds"] <= 1) / total, 3
        ) if total else 0,
        "平均工具轮次": round(sum(r["rounds"] for r in results) / total, 2) if total else 0,
        "BadCase 分布": dict(bad_types),
        "分类正确率": {
            k: round(sum(1 for r in v if r["correct"]) / len(v), 3) for k, v in by_cat.items()
        },
    }


def run(db, user_id: int, out_path: str) -> None:
    from app.ai import graph as agent_graph

    results = []
    for case in TEST_CASES:
        # 多轮场景：先跑历史，再问最后一句
        for h in case.history or []:
            agent_graph.ask(db, user_id, h)

        out = agent_graph.ask(db, user_id, case.question)
        results.append(score_one(case, out["answer"], out["rounds"]))

    report = {"summary": summarize(results), "cases": results}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    print(f"\n详细结果已写入 {out_path}")


def diff(before_path: str, after_path: str) -> None:
    before = json.load(open(before_path, encoding="utf-8"))
    after = json.load(open(after_path, encoding="utf-8"))

    b, a = before["summary"], after["summary"]
    print("指标对比（改动前 → 改动后）")
    print("-" * 52)
    for key in ("回答正确率", "一次办结率（工具轮次 ≤ 1）", "平均工具轮次"):
        print(f"{key:<26} {b.get(key)}  →  {a.get(key)}")
    print("\nBadCase 分布变化")
    print("-" * 52)
    types = set(b.get("BadCase 分布", {})) | set(a.get("BadCase 分布", {}))
    for t in types:
        print(f"{CASE_TYPES.get(t, t):<30} {b.get('BadCase 分布', {}).get(t, 0)}  →  "
              f"{a.get('BadCase 分布', {}).get(t, 0)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", help="跑评估并输出 json")
    parser.add_argument("--diff", nargs=2, metavar=("BEFORE", "AFTER"), help="对比两份结果")
    args = parser.parse_args()

    if args.diff:
        diff(*args.diff)
    elif args.out:
        # 需要真实 db 会话，按项目实际初始化方式替换
        from app.database import SessionLocal
        db = SessionLocal()
        try:
            run(db, user_id=1, out_path=args.out)
        finally:
            db.close()
