import importlib


def test_schedule_extraction_marks_processing_and_enqueues(monkeypatch):
    queue = importlib.import_module("apps.laccis.services.extraction_queue")

    calls = {"status": [], "submit": [], "commit_registered": False}

    monkeypatch.setattr(queue, "set_status", lambda document_id, status: calls["status"].append((document_id, status)))

    def fake_submit(*args, **kwargs):
        calls["submit"].append((args, kwargs))
        return True

    monkeypatch.setattr(queue, "_submit_extraction", fake_submit)

    def fake_on_commit(callback):
        calls["commit_registered"] = True
        callback()

    monkeypatch.setattr(queue.transaction, "on_commit", fake_on_commit)

    queue.schedule_extraction(
        "documents/doc-123_test.pdf",
        "doc-123",
        "MSA",
        "client",
        "tenant-1",
        original_contract_id="sc-1",
    )

    assert calls["status"] == [("doc-123", "processing")]
    assert calls["commit_registered"] is True
    assert calls["submit"] == [
        (
            ("documents/doc-123_test.pdf", "doc-123", "MSA", "client", "tenant-1"),
            {"original_contract_id": "sc-1"},
        )
    ]


def test_start_recovery_worker_queues_documents_once(monkeypatch):
    queue = importlib.import_module("apps.laccis.services.extraction_queue")
    monkeypatch.setattr(queue, "_RECOVERY_STARTED", False)
    monkeypatch.setattr(queue.sys, "argv", ["manage.py", "runserver"])

    submitted = []

    def fake_submit(*args, **kwargs):
        submitted.append((args, kwargs))
        return True

    monkeypatch.setattr(queue, "_submit_extraction", fake_submit)

    class FakeCursor:
        def __init__(self):
            self.last_query = None

        def execute(self, query, params=None):
            self.last_query = query

        def fetchone(self):
            return [True]

        def fetchall(self):
            return [
                ("tmpl-1", "templates/template_1.docx", "template", "tenant-1"),
                ("doc-1", "documents/doc_1.pdf", "MSA", "tenant-1"),
            ]

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    class FakeConnection:
        def cursor(self):
            return FakeCursor()

    class ImmediateThread:
        def __init__(self, target, name=None, daemon=None):
            self._target = target

        def start(self):
            self._target()

    monkeypatch.setattr(queue, "connection", FakeConnection())
    monkeypatch.setattr(queue.threading, "Thread", ImmediateThread)

    queue.start_recovery_worker()

    assert submitted == [
        (("templates/template_1.docx", "tmpl-1", "template", "legal", "tenant-1"), {}),
        (("documents/doc_1.pdf", "doc-1", "MSA", "client", "tenant-1"), {}),
    ]
