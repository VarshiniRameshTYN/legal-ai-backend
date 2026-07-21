"""
laccis/vector_pipeline/llm/document_agent.py — tool-using chat agent for a document.

Ported from Tools/LACCIS-new/backend/vector_pipeline/llm/document_agent.py.
LangChain + LLM provider imports are deferred to call time. DB reads go
through Django's default connection.
"""

import json
import logging

from apps.laccis.utils.database import get_db_connection


logger = logging.getLogger(__name__)


# Basic in-memory conversational storage
session_memory: dict = {}


def _get_contract_type(document_id: str, tenant_id: str = "") -> str:
    """The contract type (NDA/MSA/SOW/RA) of the document being chatted about."""
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT document_type FROM laccis.documents WHERE id = %s AND tenant_id = %s",
                (document_id, tenant_id),
            )
            row = cur.fetchone()
        return row[0] if row and row[0] else ""
    except Exception as exc:
        logger.warning(f"[Chat] Could not resolve contract type for {document_id}: {exc}")
        return ""


def _langchain_tools(tenant_id: str = "", contract_type: str = ""):
    """Build and cache the LangChain tool decorators — lazy to avoid boot cost."""
    from langchain_core.tools import tool

    @tool
    def search_standard_templates(query: str = "") -> str:
        """Returns the firm's STANDARD template clauses for THIS contract's type, to
        compare the contract against. Use when asked how a clause compares to the
        firm's standard, or what the standard says. The whole standard fits here —
        read it and answer; no need to pass a contract type."""
        from apps.laccis.services.comparison_service import fetch_template_clauses

        try:
            clauses = fetch_template_clauses(tenant_id, contract_type)
            if not clauses:
                return f"No standard template has been uploaded yet for {contract_type or 'this contract type'}."
            return "\n\n".join(f"[{c['clause']}]: {c['content']}" for c in clauses)
        except Exception as e:
            return f"Error fetching standard template: {str(e)}"

    @tool
    def get_client_clauses(document_id: str, clause_type: str = None) -> str:
        """Fetches the actual clauses uploaded by the client from PostgreSQL."""
        try:
            conn = get_db_connection()
            with conn.cursor() as cur:
                if clause_type:
                    cur.execute(
                        "SELECT clause, content FROM laccis.clauses WHERE document_id = %s AND tenant_id = %s AND clause ILIKE %s LIMIT 15",
                        (document_id, tenant_id, f"%{clause_type}%"),
                    )
                else:
                    cur.execute(
                        "SELECT clause, content FROM laccis.clauses WHERE document_id = %s AND tenant_id = %s LIMIT 15",
                        (document_id, tenant_id),
                    )
                rows = cur.fetchall()
                if not rows:
                    return "No clauses found for this document matching your criteria."
                response = ""
                for row in rows:
                    response += f"[{row[0]}]: {row[1][:500]}...\n\n"
                return response
        except Exception as e:
            return f"Database error fetching clauses: {str(e)}"

    @tool
    def get_risk_analysis(document_id: str) -> str:
        """Fetches the overall risk tagging and analysis for the document."""
        try:
            conn = get_db_connection()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT review_data FROM laccis.document_reviews WHERE document_id = %s AND tenant_id = %s",
                    (document_id, tenant_id),
                )
                row = cur.fetchone()
                if not row:
                    return "No risk analysis has been generated for this document yet."
                review_data = row[0]
                if not isinstance(review_data, list):
                    if isinstance(review_data, str):
                        review_data = json.loads(review_data)
                    else:
                        return "Risk data is malformed."
                high_risk = []
                medium_risk = []
                for clause in review_data:
                    risk = clause.get("risk", "Low")
                    if risk == "High":
                        high_risk.append(
                            f"[{clause.get('clause_type', 'Unknown')}]: {clause.get('content', '')[:200]}..."
                        )
                    elif risk == "Medium":
                        medium_risk.append(
                            f"[{clause.get('clause_type', 'Unknown')}]: {clause.get('content', '')[:200]}..."
                        )
                response = (
                    f"Document Risk Summary:\nTotal Clauses Analyzed: {len(review_data)}\n"
                )
                response += f"High Risk Clauses ({len(high_risk)}):\n" + "\n".join(high_risk) + "\n\n"
                response += f"Medium Risk Clauses ({len(medium_risk)}):\n" + "\n".join(medium_risk)
                return response
        except Exception as e:
            return f"Database error fetching risk analysis: {str(e)}"

    return search_standard_templates, get_client_clauses, get_risk_analysis


def _get_llm():
    """Get LLM instance via the central factory (Bedrock → OpenAI fallback)."""
    from apps.laccis.ai.llm.llm_factory import get_llm_instance
    return get_llm_instance()


def get_agent_executor(tenant_id: str = "", contract_type: str = ""):
    """Returns an LLM equipped with the tools."""
    llm = _get_llm()
    search_tpl, get_client_cl, get_risk = _langchain_tools(tenant_id, contract_type)
    return llm.bind_tools([search_tpl, get_client_cl, get_risk])


def _parse_text_tool_calls(content: str):
    """Parse tool calls that the LLM wrote as plain text instead of structured tool_calls."""
    import re

    tool_names = ["get_client_clauses", "search_standard_templates", "get_risk_analysis"]
    for name in tool_names:
        pattern = rf"{name}\((.*?)\)"
        match = re.search(pattern, content, re.DOTALL)
        if match:
            args_str = match.group(1)
            args = {}
            for kv in re.findall(r'(\w+)\s*=\s*["\']([^"\']*)["\']', args_str):
                args[kv[0]] = kv[1]
            return {"name": name, "args": args}
    return None


def _execute_tool(tool_name: str, tool_args: dict, document_id: str, tenant_id: str = "", contract_type: str = "") -> str:
    """Execute a tool by name and return the result."""
    search_tpl, get_client_cl, get_risk = _langchain_tools(tenant_id, contract_type)
    if tool_name == "get_client_clauses":
        tool_args["document_id"] = document_id
        return str(get_client_cl.invoke(tool_args))
    elif tool_name == "search_standard_templates":
        return str(search_tpl.invoke({"query": tool_args.get("query", "")}))
    elif tool_name == "get_risk_analysis":
        tool_args["document_id"] = document_id
        return str(get_risk.invoke(tool_args))
    return f"Error: Tool {tool_name} not found."


def chat_with_document(
    document_id: str,
    user_message: str,
    session_id: str = "default_session",
    tenant_id: str = "",
) -> str:
    """Main entry point for chatting with a document."""
    from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

    contract_type = _get_contract_type(document_id, tenant_id)
    llm = get_agent_executor(tenant_id, contract_type)

    if session_id not in session_memory:
        system_instruction = f"""You are an elite legal AI assistant embedded in the LACCIS contract review platform.
You are chatting with a legal professional who is reviewing a single document (ID: {document_id}).
You have access to tools to query the client's clauses, search standard legal templates, and fetch the overall risk analysis.
Always give direct, strictly factual answers. If asked about what the contract says, always use your 'get_client_clauses' tool first to read it.
If asked about document risks or high-risk clauses, use the 'get_risk_analysis' tool.
Do NOT guess what the contract says."""
        session_memory[session_id] = [SystemMessage(content=system_instruction)]

    session_memory[session_id].append(HumanMessage(content=user_message))
    response = llm.invoke(session_memory[session_id])
    session_memory[session_id].append(response)

    tool_calls = response.tool_calls if response.tool_calls else []

    if not tool_calls and response.content:
        parsed = _parse_text_tool_calls(response.content)
        if parsed:
            logger.info(f"Parsed text-based tool call: {parsed['name']}")
            tool_result = _execute_tool(parsed["name"], parsed["args"], document_id, tenant_id, contract_type)
            session_memory[session_id].pop()
            session_memory[session_id].append(
                HumanMessage(
                    content=f"[Tool Result for {parsed['name']}]:\n{tool_result}\n\nNow answer the user's question based on this data. Be direct and factual."
                )
            )
            final_response = llm.invoke(session_memory[session_id])
            session_memory[session_id].append(final_response)
            return final_response.content

    if tool_calls:
        for tool_call in tool_calls:
            tool_name = tool_call["name"]
            tool_args = tool_call["args"]
            logger.info(f"Agent invoked tool: {tool_name} with args {tool_args}")
            tool_result = _execute_tool(tool_name, tool_args, document_id, tenant_id, contract_type)
            session_memory[session_id].append(
                ToolMessage(content=tool_result, tool_call_id=tool_call["id"])
            )

        final_response = llm.invoke(session_memory[session_id])
        session_memory[session_id].append(final_response)
        return final_response.content

    return response.content
