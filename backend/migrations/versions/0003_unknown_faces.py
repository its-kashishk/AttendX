"""Phase 3: privacy-preserving unknown-face event log.

Additive only: creates one new table and its indexes. No existing table or row is
modified, so restoring the automatic pre-migration backup is never required to
recover data (though it remains the recommended rollback).

Revision ID: 0003_unknown_faces
Revises: 0002_phase2
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_unknown_faces"
down_revision = "0002_phase2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "unknown_face_events",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("detected_at", sa.DateTime(), nullable=True),
        sa.Column("session_id", sa.Integer(), sa.ForeignKey("class_sessions.id"), nullable=True),
        sa.Column("camera_source", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("best_score", sa.Float(), nullable=True),
        sa.Column("runner_up_score", sa.Float(), nullable=True),
        sa.Column("threshold", sa.Float(), nullable=True),
        sa.Column("quality_status", sa.String(), nullable=True),
        sa.Column("liveness_status", sa.String(), nullable=True),
        sa.Column("model_version", sa.String(), nullable=True),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column("acknowledged_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_unknown_face_events_id", "unknown_face_events", ["id"])
    op.create_index("ix_unknown_face_events_detected_at", "unknown_face_events", ["detected_at"])
    op.create_index("ix_unknown_face_events_session_id", "unknown_face_events", ["session_id"])


def downgrade() -> None:
    op.drop_index("ix_unknown_face_events_session_id", "unknown_face_events")
    op.drop_index("ix_unknown_face_events_detected_at", "unknown_face_events")
    op.drop_index("ix_unknown_face_events_id", "unknown_face_events")
    op.drop_table("unknown_face_events")
