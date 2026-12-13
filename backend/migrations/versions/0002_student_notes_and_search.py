"""Add student notes, notifications, and fast source lookup."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("documents") as batch:
        batch.add_column(sa.Column("owner_id", sa.String(32), nullable=True))
        batch.add_column(
            sa.Column("shared", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch.create_foreign_key(
            "fk_documents_owner_id",
            "users",
            ["owner_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch.create_check_constraint(
            "ck_shared_student_note", "owner_id IS NOT NULL OR NOT shared"
        )
        batch.drop_constraint("uq_document_subject_hash", type_="unique")
    op.create_index(
        "uq_curriculum_documents_checksum",
        "documents",
        ["subject_id", "checksum"],
        unique=True,
        postgresql_where=sa.text("owner_id IS NULL"),
        sqlite_where=sa.text("owner_id IS NULL"),
    )
    op.create_index(
        "uq_student_documents_checksum",
        "documents",
        ["subject_id", "owner_id", "checksum"],
        unique=True,
    )
    op.create_index("ix_documents_owner_created", "documents", ["owner_id", "created_at"])
    op.create_table(
        "note_notifications",
        sa.Column(
            "student_id",
            sa.String(32),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "document_id",
            sa.String(32),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
    )
    op.create_index(
        "ix_note_notifications_inbox", "note_notifications", ["student_id", "created_at"]
    )
    op.create_index("ix_note_notifications_document_id", "note_notifications", ["document_id"])
    if op.get_context().dialect.name == "postgresql":
        op.create_index(
            "ix_chunks_full_text",
            "document_chunks",
            [sa.text("to_tsvector('english', text)")],
            postgresql_using="gin",
        )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT 1 FROM documents WHERE owner_id IS NOT NULL LIMIT 1")):
        raise RuntimeError(
            "Downgrading would remove student note permissions. Restore a compatible backup."
        )
    if op.get_context().dialect.name == "postgresql":
        op.drop_index("ix_chunks_full_text", table_name="document_chunks")
    op.drop_table("note_notifications")
    op.drop_index("ix_documents_owner_created", table_name="documents")
    op.drop_index("uq_student_documents_checksum", table_name="documents")
    op.drop_index("uq_curriculum_documents_checksum", table_name="documents")
    with op.batch_alter_table("documents") as batch:
        batch.drop_constraint("ck_shared_student_note", type_="check")
        batch.drop_constraint("fk_documents_owner_id", type_="foreignkey")
        batch.create_unique_constraint("uq_document_subject_hash", ["subject_id", "checksum"])
        batch.drop_column("shared")
        batch.drop_column("owner_id")
