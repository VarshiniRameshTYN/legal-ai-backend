"""
laccis/vector_pipeline/llm/prompt.py — LangChain PromptTemplate for clause analysis.

Ported 1:1 from Tools/LACCIS-new/backend/vector_pipeline/llm/prompt.py.
"""

# Import is deferred so the Django app can start without langchain installed.
def get_legal_analysis_prompt():
    from langchain_core.prompts import PromptTemplate

    return PromptTemplate.from_template(
        """
You are an expert legal contract analyst.

Clause Type     : {clause_type}
Clause Content  : {content}
Semantic Similarity: {sbert_score}
Keyword Risk    : {keyword_risk}
Score Risk      : {score_risk}
Overall Risk    : {final_risk}

Based on the above, provide:
1. Why this clause is risky
2. Potential legal consequences
3. Suggested mitigation or rephrasing
4. Risk confidence score out of 10

Be concise and professional.
"""
    )
