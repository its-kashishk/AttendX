"""Phase 2: ownership, session state machine, CCTV evidence, approval metadata, token revocation.

Data-preserving:
* every existing row is kept;
* free-text student/session sections are converted into Section rows and linked;
* existing sessions produce FacultyAssignment rows so their faculty keep access;
* legacy CCTV review statuses are mapped to the spec values;
* legacy attendance `marked_by` is mapped to the new `source` column.

The migration refuses to continue (and changes nothing that the automatic
backup cannot restore) if uniqueness rules being introduced are already
violated by existing data.

Revision ID: 0002_phase2
Revises: 0001_baseline
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_phase2"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None

POLICY = "cctv-prototype-2of4-v1"


def _fail_if(conn, sql: str, message: str):
    rows = conn.execute(sa.text(sql)).fetchall()
    if rows:
        raise RuntimeError(f"Migration 0002 stopped before changing data: {message} Offending rows: {rows[:10]}")


def upgrade() -> None:
    conn = op.get_bind()

    # ---- 0. pre-flight checks for constraints we are about to add -----------------
    _fail_if(conn, "SELECT session_id, checkpoint_index, COUNT(*) FROM checkpoints "
                   "GROUP BY session_id, checkpoint_index HAVING COUNT(*) > 1",
             "duplicate checkpoint sequence numbers exist for a session.")
    _fail_if(conn, "SELECT session_id, student_id, COUNT(*) FROM attendance_suggestions "
                   "GROUP BY session_id, student_id HAVING COUNT(*) > 1",
             "more than one CCTV suggestion exists for the same student and session.")
    _fail_if(conn, "SELECT TRIM(COALESCE(branch,'')), TRIM(COALESCE(semester,'')), TRIM(name), COUNT(*) FROM sections "
                   "GROUP BY 1,2,3 HAVING COUNT(*) > 1",
             "duplicate section definitions exist.")

    # ---- 1. users -----------------------------------------------------------------
    with op.batch_alter_table("users") as b:
        b.add_column(sa.Column("student_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"))
        b.add_column(sa.Column("password_changed_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("last_login_at", sa.DateTime(), nullable=True))
        b.create_foreign_key("fk_users_student_id", "students", ["student_id"], ["id"], ondelete="SET NULL")
        b.create_unique_constraint("uq_users_student_id", ["student_id"])

    op.create_table(
        "revoked_tokens",
        sa.Column("jti", sa.String(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_revoked_tokens_user_id", "revoked_tokens", ["user_id"])
    op.create_index("ix_revoked_tokens_expires_at", "revoked_tokens", ["expires_at"])

    # ---- 2. sections ----------------------------------------------------------------
    conn.execute(sa.text("UPDATE sections SET name=TRIM(name), branch=TRIM(COALESCE(branch,'')), "
                         "semester=TRIM(COALESCE(semester,''))"))
    with op.batch_alter_table("sections") as b:
        b.alter_column("branch", existing_type=sa.String(), nullable=False, server_default="")
        b.alter_column("semester", existing_type=sa.String(), nullable=False, server_default="")
        b.create_unique_constraint("uq_section_identity", ["branch", "semester", "name"])

    # Sections for every distinct student group.
    conn.execute(sa.text(
        "INSERT INTO sections (name, branch, semester, created_at) "
        "SELECT DISTINCT TRIM(s.section), TRIM(s.branch), TRIM(s.semester), CURRENT_TIMESTAMP FROM students s "
        "WHERE NOT EXISTS (SELECT 1 FROM sections x WHERE x.name=TRIM(s.section) "
        "AND x.branch=TRIM(s.branch) AND x.semester=TRIM(s.semester))"))

    with op.batch_alter_table("students") as b:
        b.add_column(sa.Column("section_id", sa.Integer(), nullable=True))
        b.create_foreign_key("fk_students_section_id", "sections", ["section_id"], ["id"])
        b.create_index("ix_students_section_id", ["section_id"])
    conn.execute(sa.text(
        "UPDATE students SET section_id = (SELECT x.id FROM sections x WHERE x.name=TRIM(students.section) "
        "AND x.branch=TRIM(students.branch) AND x.semester=TRIM(students.semester))"))

    # ---- 3. class sessions --------------------------------------------------------------
    with op.batch_alter_table("class_sessions") as b:
        b.add_column(sa.Column("section_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("started_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("ended_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("cancel_reason", sa.Text(), nullable=True))
        b.add_column(sa.Column("checkpoint_offsets", sa.String(), nullable=False, server_default="0,10,20,30"))
        b.add_column(sa.Column("checkpoint_window_seconds", sa.Integer(), nullable=False, server_default="30"))
        b.add_column(sa.Column("min_positive_checkpoints", sa.Integer(), nullable=False, server_default="2"))
        b.add_column(sa.Column("policy_version", sa.String(), nullable=False, server_default=POLICY))
        b.create_foreign_key("fk_class_sessions_section_id", "sections", ["section_id"], ["id"])
        b.create_index("ix_class_sessions_section_id", ["section_id"])
        b.create_index("ix_class_sessions_course_id", ["course_id"])
        b.create_index("ix_class_sessions_faculty_id", ["faculty_id"])
        b.create_index("ix_class_sessions_status", ["status"])

    conn.execute(sa.text("UPDATE class_sessions SET status=LOWER(TRIM(COALESCE(status,'scheduled')))"))
    # The original 'start' endpoint overwrote start_time with the real start time.
    conn.execute(sa.text("UPDATE class_sessions SET started_at=start_time WHERE status IN ('active','completed')"))
    conn.execute(sa.text("UPDATE class_sessions SET ended_at=end_time WHERE status='completed'"))

    sessions = conn.execute(sa.text(
        "SELECT cs.id, TRIM(cs.section), COALESCE(TRIM(c.branch),''), COALESCE(TRIM(c.semester),'') "
        "FROM class_sessions cs LEFT JOIN courses c ON c.id=cs.course_id")).fetchall()
    for sid, sec, branch, sem in sessions:
        row = conn.execute(sa.text("SELECT id FROM sections WHERE name=:n AND branch=:b AND semester=:s"),
                           {"n": sec, "b": branch, "s": sem}).fetchone()
        if row is None:
            matches = conn.execute(sa.text("SELECT id FROM sections WHERE name=:n"), {"n": sec}).fetchall()
            if len(matches) == 1:
                row = matches[0]
        if row is None:
            conn.execute(sa.text("INSERT INTO sections (name, branch, semester, created_at) "
                                 "VALUES (:n,:b,:s,CURRENT_TIMESTAMP)"), {"n": sec, "b": branch, "s": sem})
            row = conn.execute(sa.text("SELECT id FROM sections WHERE name=:n AND branch=:b AND semester=:s"),
                               {"n": sec, "b": branch, "s": sem}).fetchone()
        conn.execute(sa.text("UPDATE class_sessions SET section_id=:x WHERE id=:id"), {"x": row[0], "id": sid})

    # ---- 4. faculty assignments (keeps historical access) ------------------------------
    op.create_table(
        "faculty_assignments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("faculty_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section_id", sa.Integer(), sa.ForeignKey("sections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.UniqueConstraint("faculty_id", "course_id", "section_id", name="uq_faculty_assignment"),
    )
    op.create_index("ix_faculty_assignments_id", "faculty_assignments", ["id"])
    op.create_index("ix_faculty_assignments_faculty_id", "faculty_assignments", ["faculty_id"])
    op.create_index("ix_faculty_assignments_course_id", "faculty_assignments", ["course_id"])
    op.create_index("ix_faculty_assignments_section_id", "faculty_assignments", ["section_id"])
    conn.execute(sa.text(
        "INSERT INTO faculty_assignments (faculty_id, course_id, section_id, created_at) "
        "SELECT DISTINCT cs.faculty_id, cs.course_id, cs.section_id, CURRENT_TIMESTAMP FROM class_sessions cs "
        "JOIN users u ON u.id=cs.faculty_id AND u.role='faculty' "
        "WHERE cs.section_id IS NOT NULL AND cs.course_id IN (SELECT id FROM courses)"))

    # ---- 5. checkpoints -----------------------------------------------------------------
    with op.batch_alter_table("checkpoints") as b:
        b.add_column(sa.Column("window_start", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("window_end", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("status_reason", sa.Text(), nullable=True))
        b.create_unique_constraint("uq_checkpoint_sequence", ["session_id", "checkpoint_index"])
    for cid, _sched, win in conn.execute(sa.text("SELECT id, scheduled_at, COALESCE(window_seconds,30) FROM checkpoints")).fetchall():
        conn.execute(sa.text("UPDATE checkpoints SET window_start=scheduled_at, "
                             "window_end=datetime(scheduled_at, '+' || :w || ' seconds') WHERE id=:id"),
                     {"w": int(win), "id": cid})
    conn.execute(sa.text("UPDATE checkpoints SET status='camera_unavailable', "
                         "status_reason='legacy technical_failure' WHERE status='technical_failure'"))

    # ---- 6. checkpoint observations ------------------------------------------------------
    with op.batch_alter_table("checkpoint_observations") as b:
        b.add_column(sa.Column("status_reason", sa.Text(), nullable=True))
        b.add_column(sa.Column("model_version", sa.String(), nullable=True))
        b.add_column(sa.Column("recorded_by", sa.Integer(), nullable=True))
        b.add_column(sa.Column("observed_at", sa.DateTime(), nullable=True))
        b.create_foreign_key("fk_observations_recorded_by", "users", ["recorded_by"], ["id"])
    conn.execute(sa.text("UPDATE checkpoint_observations SET observed_at=created_at"))

    # ---- 7. suggestions ---------------------------------------------------------------------
    with op.batch_alter_table("attendance_suggestions") as b:
        b.add_column(sa.Column("inconclusive_checkpoints", sa.Integer(), nullable=False, server_default="0"))
        b.add_column(sa.Column("camera_unavailable_checkpoints", sa.Integer(), nullable=False, server_default="0"))
        b.add_column(sa.Column("required_checkpoints", sa.Integer(), nullable=False, server_default="4"))
        b.add_column(sa.Column("policy_version", sa.String(), nullable=True))
        b.add_column(sa.Column("review_reason", sa.Text(), nullable=True))
        b.add_column(sa.Column("final_status", sa.String(), nullable=True))
        b.add_column(sa.Column("updated_at", sa.DateTime(), nullable=True))
        b.create_unique_constraint("uq_suggestion_session_student", ["session_id", "student_id"])
    conn.execute(sa.text(
        "UPDATE attendance_suggestions SET review_status = CASE LOWER(COALESCE(review_status,'pending')) "
        "WHEN 'pending' THEN 'PENDING_REVIEW' WHEN 'approved' THEN 'APPROVED' WHEN 'rejected' THEN 'REJECTED' "
        "ELSE UPPER(review_status) END, policy_version='legacy-v1.0'"))

    # ---- 8. attendance records ------------------------------------------------------------
    with op.batch_alter_table("attendance_records") as b:
        b.add_column(sa.Column("source", sa.String(), nullable=False, server_default="legacy"))
        b.add_column(sa.Column("recorded_by", sa.Integer(), nullable=True))
        b.add_column(sa.Column("approved_by", sa.Integer(), nullable=True))
        b.add_column(sa.Column("approved_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("suggestion_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("policy_version", sa.String(), nullable=True))
        b.add_column(sa.Column("model_version", sa.String(), nullable=True))
        b.create_foreign_key("fk_attendance_recorded_by", "users", ["recorded_by"], ["id"])
        b.create_foreign_key("fk_attendance_approved_by", "users", ["approved_by"], ["id"])
        b.create_foreign_key("fk_attendance_suggestion_id", "attendance_suggestions", ["suggestion_id"], ["id"])
    conn.execute(sa.text(
        "UPDATE attendance_records SET source = CASE marked_by WHEN 'auto' THEN 'webcam' "
        "WHEN 'manual' THEN 'manual' WHEN 'cctv_approved' THEN 'cctv' ELSE 'legacy' END"))
    conn.execute(sa.text(
        "UPDATE attendance_records SET suggestion_id = (SELECT g.id FROM attendance_suggestions g "
        "WHERE g.session_id=attendance_records.session_id AND g.student_id=attendance_records.student_id "
        "AND g.review_status='APPROVED'), "
        "approved_by = (SELECT g.reviewed_by FROM attendance_suggestions g WHERE g.session_id=attendance_records.session_id "
        "AND g.student_id=attendance_records.student_id AND g.review_status='APPROVED'), "
        "approved_at = (SELECT g.reviewed_at FROM attendance_suggestions g WHERE g.session_id=attendance_records.session_id "
        "AND g.student_id=attendance_records.student_id AND g.review_status='APPROVED') "
        "WHERE source='cctv'"))

    # ---- 9. audit + settings -----------------------------------------------------------
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_timestamp", "audit_logs", ["timestamp"])
    op.create_table(
        "app_settings",
        sa.Column("key", sa.String(), primary_key=True),
        sa.Column("value", sa.String(), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    # Restoring the automatic pre-migration backup is the recommended rollback.
    op.drop_table("app_settings")
    op.drop_index("ix_audit_logs_timestamp", "audit_logs")
    op.drop_index("ix_audit_logs_action", "audit_logs")
    with op.batch_alter_table("attendance_records") as b:
        for fk in ("fk_attendance_recorded_by", "fk_attendance_approved_by", "fk_attendance_suggestion_id"):
            b.drop_constraint(fk, type_="foreignkey")
        for c in ("source", "recorded_by", "approved_by", "approved_at", "suggestion_id", "policy_version", "model_version"):
            b.drop_column(c)
    with op.batch_alter_table("attendance_suggestions") as b:
        b.drop_constraint("uq_suggestion_session_student", type_="unique")
        for c in ("inconclusive_checkpoints", "camera_unavailable_checkpoints", "required_checkpoints",
                  "policy_version", "review_reason", "final_status", "updated_at"):
            b.drop_column(c)
    with op.batch_alter_table("checkpoint_observations") as b:
        b.drop_constraint("fk_observations_recorded_by", type_="foreignkey")
        for c in ("status_reason", "model_version", "recorded_by", "observed_at"):
            b.drop_column(c)
    with op.batch_alter_table("checkpoints") as b:
        b.drop_constraint("uq_checkpoint_sequence", type_="unique")
        for c in ("window_start", "window_end", "status_reason"):
            b.drop_column(c)
    op.drop_table("faculty_assignments")
    with op.batch_alter_table("class_sessions") as b:
        b.drop_constraint("fk_class_sessions_section_id", type_="foreignkey")
        for ix in ("ix_class_sessions_section_id", "ix_class_sessions_course_id", "ix_class_sessions_faculty_id", "ix_class_sessions_status"):
            b.drop_index(ix)
        for c in ("section_id", "started_at", "ended_at", "cancel_reason", "checkpoint_offsets",
                  "checkpoint_window_seconds", "min_positive_checkpoints", "policy_version"):
            b.drop_column(c)
    with op.batch_alter_table("students") as b:
        b.drop_constraint("fk_students_section_id", type_="foreignkey")
        b.drop_index("ix_students_section_id")
        b.drop_column("section_id")
    with op.batch_alter_table("sections") as b:
        b.drop_constraint("uq_section_identity", type_="unique")
    op.drop_table("revoked_tokens")
    with op.batch_alter_table("users") as b:
        b.drop_constraint("uq_users_student_id", type_="unique")
        b.drop_constraint("fk_users_student_id", type_="foreignkey")
        for c in ("student_id", "token_version", "password_changed_at", "last_login_at"):
            b.drop_column(c)
