"""
LangGraph 编排
==============
把「理解需求 → 查实验室 → 查空闲 → 推荐 → 用户确认 → 创建预约」做成有状态工作流。

为什么用状态机而不是让模型自由发挥：
1. 每一步都有明确的入参和出参，出问题能定位到具体节点
2. 写操作节点可以强制要求 confirmed=True 才能通过
3. recursion_limit 兜底，防止模型反复调用工具
"""
from __future__ import annotations

import os
from typing import Annotated, Any, Dict, List, Optional, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from app.ai import rag, tools as tool_impl


MAX_TOOL_ROUNDS = int(os.getenv("LLM_MAX_TOOL_ROUNDS", "3"))

SYSTEM_PROMPT = """你是高校实验室预约助手。目标：用最少的轮次帮用户把预约办成。

【必须遵守】
1. 规则类问题（开放时间 / 预约规则 / 设备要求 / 审核流程）以【知识库片段】为准；知识库没有就说“我不确定，建议联系管理员”，不要编。
2. 实时类问题（某天还有没有空位、某个实验室是否被占）必须调用工具查询，不要靠知识库回答。
3. 信息不全时先追问（日期、时段、人数、用途），不要猜。一次最多追问两个关键信息。
4. 创建预约属于写操作：必须先复述「实验室 + 日期 + 时段 + 用途」并得到用户明确同意，才能调用 create_booking。
5. 回答要短。结论放在最前面，理由和细节放后面。"""


class AgentState(TypedDict):
    messages: Annotated[List[BaseMessage], add_messages]
    user_id: int
    confirmed: bool          # 用户是否已确认写操作
    tool_rounds: int         # 已执行工具轮次（防死循环）


# ---------------------------------------------------------------- LangChain 工具封装
@tool
def list_labs(keyword: Optional[str] = None) -> Dict[str, Any]:
    """列出实验室及其能力。"""
    return {"_delegate": "list_labs", "args": {"keyword": keyword}}


@tool
def query_available_slots(
    day: str,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    lab_id: Optional[int] = None,
    capacity: Optional[int] = None,
) -> Dict[str, Any]:
    """查询某天可预约的空闲时段（实时数据）。"""
    return {"_delegate": "query_available_slots", "args": locals() | {}}


@tool
def check_conflict(lab_id: int, day: str, start_time: str, end_time: str) -> Dict[str, Any]:
    """校验某个具体时段是否可约。"""
    return {"_delegate": "check_conflict", "args": {
        "lab_id": lab_id, "day": day, "start_time": start_time, "end_time": end_time,
    }}


@tool
def create_booking(
    lab_id: int, day: str, start_time: str, end_time: str, purpose: str
) -> Dict[str, Any]:
    """创建预约（写操作，必须用户确认后调用）。"""
    return {"_delegate": "create_booking", "args": {
        "lab_id": lab_id, "day": day, "start_time": start_time,
        "end_time": end_time, "purpose": purpose,
    }}


LC_TOOLS = [list_labs, query_available_slots, check_conflict, create_booking]


def build_graph(db, user_id: int):
    """构建 Agent 图。db 会话通过闭包传入，避免把 ORM 对象塞进状态。"""
    from langchain_openai import ChatOpenAI

    llm = ChatOpenAI(
        model=os.getenv("LLM_MODEL", "deepseek-chat"),
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL"),
        temperature=float(os.getenv("LLM_TEMPERATURE", "0.2")),
        streaming=True,
    ).bind_tools(LC_TOOLS)

    def prepare(state: AgentState) -> Dict[str, Any]:
        """在模型回答前，先做一次知识库检索，把规则片段注入上下文。"""
        last_user = ""
        for m in reversed(state["messages"]):
            if isinstance(m, HumanMessage):
                last_user = str(m.content)
                break
        rule_ctx = rag.build_rule_context(last_user) if last_user else ""
        system = SystemMessage(content=f"{SYSTEM_PROMPT}\n\n【知识库片段】\n{rule_ctx}")
        msgs = [system] + state["messages"]
        return {"messages": msgs[-1:] if len(state["messages"]) == 1 else None} if False else {"messages": []}

    def agent(state: AgentState) -> Dict[str, Any]:
        last_user = ""
        for m in reversed(state["messages"]):
            if isinstance(m, HumanMessage):
                last_user = str(m.content)
                break
        rule_ctx = rag.build_rule_context(last_user) if last_user else ""
        system = SystemMessage(content=f"{SYSTEM_PROMPT}\n\n【知识库片段】\n{rule_ctx}")

        resp = llm.invoke([system] + state["messages"])
        return {"messages": [resp]}

    def run_tools(state: AgentState) -> Dict[str, Any]:
        """执行工具调用；写操作在这里做最后一道守卫。"""
        last = state["messages"][-1]
        tool_msgs: List[ToolMessage] = []

        for call in getattr(last, "tool_calls", []) or []:
            name = call["name"]
            args = call.get("args", {}) or {}

            # 守卫：写操作必须已确认
            if name in tool_impl.WRITE_TOOLS and not state.get("confirmed"):
                result = {
                    "ok": False,
                    "error": "用户尚未确认此操作，请先复述预约信息并等待确认，不要直接创建。",
                }
            else:
                # LangChain 工具层的参数里可能带 None，这里清理
                clean_args = {k: v for k, v in args.items() if v is not None}
                try:
                    result = tool_impl.dispatch(name, clean_args, db=db, user_id=user_id)
                except TypeError as e:
                    result = {"ok": False, "error": f"参数不匹配：{e}"}

            tool_msgs.append(
                ToolMessage(content=str(result), tool_call_id=call.get("id", ""), name=name)
            )

        return {
            "messages": tool_msgs,
            "tool_rounds": state.get("tool_rounds", 0) + 1,
        }

    def should_continue(state: AgentState) -> str:
        last = state["messages"][-1]
        if getattr(last, "tool_calls", None):
            if state.get("tool_rounds", 0) >= MAX_TOOL_ROUNDS:
                return "stop"          # 达到上限，强制结束，避免死循环
            return "tools"
        return "stop"

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent)
    graph.add_node("tools", run_tools)

    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", should_continue, {"tools": "tools", "stop": END})
    graph.add_edge("tools", "agent")

    return graph.compile(recursion_limit=MAX_TOOL_ROUNDS * 2 + 4)


def ask(db, user_id: int, message: str, confirmed: bool = False) -> Dict[str, Any]:
    """同步调用（非流式），用于调试与评估。"""
    app = build_graph(db, user_id)
    state = {
        "messages": [HumanMessage(content=message)],
        "user_id": user_id,
        "confirmed": confirmed,
        "tool_rounds": 0,
    }
    out = app.invoke(state)
    return {"answer": out["messages"][-1].content, "rounds": out.get("tool_rounds", 0)}
