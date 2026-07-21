# LACCIS models — all tables live in the `laccis` schema of the tyn-server
# Neon DB. managed=False because schema ownership stays with the legacy
# schema.sql bootstrap script (see Tools/LACCIS-new/backend/schema.sql).
# The `vector` column on ClauseEmbedding is declared as a plain TextField
# placeholder because Django's ORM has no native pgvector column type here;
# SELECTs/INSERTs against embeddings use raw SQL in the service layer.
from django.db import models


class LaccisUser(models.Model):
    id = models.TextField(primary_key=True)
    name = models.TextField()
    email = models.TextField(unique=True)
    password_hash = models.TextField()
    role = models.TextField()
    nda_accepted = models.BooleanField(default=False)
    nda_accepted_at = models.DateTimeField(null=True, blank=True)
    nda_rejected = models.BooleanField(default=False)
    created_at = models.DateTimeField(null=True, blank=True)
    tenant_id = models.TextField(default='')

    class Meta:
        managed = False
        db_table = 'laccis"."users'  # schema-qualified via quote trick

    def __str__(self):
        return f"{self.name} <{self.email}>"


class Document(models.Model):
    id = models.TextField(primary_key=True)
    filename = models.TextField()
    document_type = models.TextField()
    user_id = models.TextField()
    user_email = models.TextField()
    user_role = models.TextField()
    size = models.BigIntegerField(default=0)
    status = models.TextField(default='uploaded')
    shared_with = models.JSONField(default=list)
    uploaded_at = models.DateTimeField(null=True, blank=True)
    file_path = models.TextField(null=True, blank=True)
    s3_url = models.TextField(null=True, blank=True)
    s3_key = models.TextField(null=True, blank=True)
    template_type = models.TextField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.TextField(null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.TextField(null=True, blank=True)
    is_finalized = models.BooleanField(default=False)
    google_doc_id = models.TextField(null=True, blank=True)
    client_marked_final = models.BooleanField(default=False)
    tenant_id = models.TextField(default='')

    class Meta:
        managed = False
        db_table = 'laccis"."documents'


class Clause(models.Model):
    clause_id = models.TextField(primary_key=True)
    clause = models.TextField()
    content_id = models.TextField(unique=True)
    content = models.TextField()
    page_number = models.IntegerField(default=1)
    document = models.TextField()
    source = models.TextField()
    document_id = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(null=True, blank=True)
    approval_status = models.CharField(max_length=50, default='pending')
    edited_content = models.TextField(null=True, blank=True)
    comment = models.TextField(null=True, blank=True)
    tenant_id = models.TextField(default='')

    class Meta:
        managed = False
        db_table = 'laccis"."clauses'


class DocumentReview(models.Model):
    document_id = models.TextField(primary_key=True)
    review_data = models.JSONField()
    created_at = models.DateTimeField(null=True, blank=True)
    tenant_id = models.TextField(default='')

    class Meta:
        managed = False
        db_table = 'laccis"."document_reviews'


class EditedClause(models.Model):
    content_id = models.TextField(primary_key=True)
    original_clause = models.TextField()
    edited_clause = models.TextField(null=True, blank=True)
    comment = models.TextField(null=True, blank=True)
    updated_at = models.DateTimeField(null=True, blank=True)
    tenant_id = models.TextField(default='')

    class Meta:
        managed = False
        db_table = 'laccis"."edited_clauses'


class Message(models.Model):
    id = models.TextField(primary_key=True)
    sender_id = models.TextField()
    recipient_id = models.TextField()
    content = models.TextField()
    timestamp = models.DateTimeField(null=True, blank=True)
    tenant_id = models.TextField(default='')

    class Meta:
        managed = False
        db_table = 'laccis"."messages'


class SharedContract(models.Model):
    id = models.TextField(primary_key=True)
    filename = models.TextField()
    document_type = models.TextField(null=True, blank=True)
    client_id = models.TextField()
    shared_by = models.TextField()
    shared_by_email = models.TextField()
    message = models.TextField(null=True, blank=True)
    size = models.BigIntegerField(default=0)
    status = models.TextField(default='pending_review')
    shared_at = models.DateTimeField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    file_path = models.TextField(null=True, blank=True)
    s3_key = models.TextField(null=True, blank=True)
    s3_url = models.TextField(null=True, blank=True)
    is_finalized = models.BooleanField(default=False)
    tenant_id = models.TextField(default='')

    class Meta:
        managed = False
        db_table = 'laccis"."shared_contracts'


class ActivityLog(models.Model):
    id = models.TextField(primary_key=True)
    user_id = models.TextField()
    client_id = models.TextField(null=True, blank=True)
    action = models.TextField()
    details = models.TextField(default='')
    timestamp = models.DateTimeField(null=True, blank=True)
    tenant_id = models.TextField(default='')

    class Meta:
        managed = False
        db_table = 'laccis"."activity_log'


class ClauseSuggestion(models.Model):
    id = models.TextField(primary_key=True)
    clause_id = models.TextField()
    clause = models.TextField()
    content_id = models.TextField()
    content = models.TextField()
    page_number = models.IntegerField(default=1)
    document = models.TextField()
    document_id = models.TextField(null=True, blank=True)
    change_type = models.TextField()
    original_text = models.TextField()
    suggested_text = models.TextField(default='')
    author = models.TextField()
    timestamp = models.DateTimeField(null=True, blank=True)
    status = models.TextField(default='pending')
    tenant_id = models.TextField(default='')

    class Meta:
        managed = False
        db_table = 'laccis"."clause_suggestions'


class ClauseEmbedding(models.Model):
    id = models.IntegerField(primary_key=True)
    clause_id = models.TextField()
    clause = models.TextField()
    content_id = models.TextField(unique=True)
    content = models.TextField()
    # Actual column is pgvector(1024). Django ORM is not used to read/write
    # this column directly — services use raw SQL with pgvector Python client.
    embedding = models.TextField(null=True, blank=True)
    document = models.TextField(null=True, blank=True)
    document_id = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(null=True, blank=True)
    page_number = models.IntegerField(null=True, blank=True)
    tenant_id = models.TextField(default='')

    class Meta:
        managed = False
        db_table = 'laccis"."clause_embeddings'
