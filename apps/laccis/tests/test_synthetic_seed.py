from apps.laccis.synthetic_seed import (
    CLIENT_DOCUMENTS,
    CLAUSE_COMMENTS,
    DEMO_TENANT_ID,
    DOCUMENT_REVIEWS,
    SHARED_CONTRACTS,
    SUGGESTIONS,
    TEMPLATE_CLAUSES,
    TEMPLATES,
    USERS,
    counts,
)


def test_laccis_seed_counts_are_stable():
    assert counts() == {
        "users": 22,
        "documents": 130,
        "templates": 4,
        "client_documents": 126,
        "clauses": 645,
        "document_reviews": 126,
        "edited_clauses": 32,
        "shared_contracts": 65,
        "clause_suggestions": 246,
        "clause_comments": 248,
        "messages": 38,
        "activity_log": 323,
    }


def test_laccis_seed_ids_are_unique():
    user_ids = [user.id for user in USERS]
    doc_ids = [doc.id for doc in TEMPLATES + CLIENT_DOCUMENTS]
    contract_ids = [row.id for row in SHARED_CONTRACTS]
    suggestion_ids = [row["id"] for row in SUGGESTIONS]
    comment_ids = [row["id"] for row in CLAUSE_COMMENTS]

    assert len(user_ids) == len(set(user_ids))
    assert len(doc_ids) == len(set(doc_ids))
    assert len(contract_ids) == len(set(contract_ids))
    assert len(suggestion_ids) == len(set(suggestion_ids))
    assert len(comment_ids) == len(set(comment_ids))


def test_laccis_review_entries_reference_existing_documents():
    document_ids = {doc.id for doc in CLIENT_DOCUMENTS}
    template_ids = {doc.id for doc in TEMPLATES}

    assert DEMO_TENANT_ID == "__laccis_demo__"
    assert set(DOCUMENT_REVIEWS) == document_ids
    assert set(TEMPLATE_CLAUSES) == template_ids

    for document_id, clauses in DOCUMENT_REVIEWS.items():
        assert document_id in document_ids
        for clause in clauses:
            assert clause["content_id"].startswith("doc-")
            assert clause["clause_type"]
            assert clause["content"]
            assert clause["risk"] in {"High", "Medium", "Low"}
