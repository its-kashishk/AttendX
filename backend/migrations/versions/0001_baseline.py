"""Baseline: the schema exactly as created by the original project (Base.metadata.create_all).

Existing databases created before Alembic was introduced are *stamped* at this
revision by `python -m app.cli migrate` (no table is touched), then upgraded.

Revision ID: 0001_baseline
Revises:
"""
from alembic import op

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE users (
	id INTEGER NOT NULL, 
	email VARCHAR NOT NULL, 
	hashed_password VARCHAR NOT NULL, 
	full_name VARCHAR NOT NULL, 
	role VARCHAR NOT NULL, 
	is_active BOOLEAN, 
	created_at DATETIME, 
	updated_at DATETIME, 
	PRIMARY KEY (id)
)""")
    op.execute("""CREATE UNIQUE INDEX ix_users_email ON users (email)""")
    op.execute("""CREATE INDEX ix_users_id ON users (id)""")
    op.execute("""CREATE TABLE students (
	id INTEGER NOT NULL, 
	college_id VARCHAR NOT NULL, 
	full_name VARCHAR NOT NULL, 
	branch VARCHAR NOT NULL, 
	semester VARCHAR NOT NULL, 
	section VARCHAR NOT NULL, 
	email VARCHAR, 
	enrollment_status VARCHAR, 
	face_enrolled BOOLEAN, 
	enrollment_at DATETIME, 
	created_at DATETIME, 
	updated_at DATETIME, 
	PRIMARY KEY (id)
)""")
    op.execute("""CREATE UNIQUE INDEX ix_students_college_id ON students (college_id)""")
    op.execute("""CREATE INDEX ix_students_id ON students (id)""")
    op.execute("""CREATE TABLE courses (
	id INTEGER NOT NULL, 
	code VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	branch VARCHAR, 
	semester VARCHAR, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	UNIQUE (code)
)""")
    op.execute("""CREATE INDEX ix_courses_id ON courses (id)""")
    op.execute("""CREATE TABLE face_templates (
	id INTEGER NOT NULL, 
	student_id INTEGER NOT NULL, 
	embedding BLOB NOT NULL, 
	embedding_dim INTEGER NOT NULL, 
	quality_score FLOAT, 
	created_at DATETIME, 
	model_version VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(student_id) REFERENCES students (id)
)""")
    op.execute("""CREATE INDEX ix_face_templates_id ON face_templates (id)""")
    op.execute("""CREATE INDEX ix_face_templates_student_id ON face_templates (student_id)""")
    op.execute("""CREATE TABLE sections (
	id INTEGER NOT NULL, 
	name VARCHAR NOT NULL, 
	course_id INTEGER, 
	semester VARCHAR, 
	branch VARCHAR, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(course_id) REFERENCES courses (id)
)""")
    op.execute("""CREATE INDEX ix_sections_id ON sections (id)""")
    op.execute("""CREATE TABLE class_sessions (
	id INTEGER NOT NULL, 
	course_id INTEGER NOT NULL, 
	section VARCHAR NOT NULL, 
	faculty_id INTEGER NOT NULL, 
	start_time DATETIME NOT NULL, 
	end_time DATETIME NOT NULL, 
	status VARCHAR, 
	attendance_mode VARCHAR, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(course_id) REFERENCES courses (id), 
	FOREIGN KEY(faculty_id) REFERENCES users (id)
)""")
    op.execute("""CREATE INDEX ix_class_sessions_id ON class_sessions (id)""")
    op.execute("""CREATE TABLE audit_logs (
	id INTEGER NOT NULL, 
	actor_id INTEGER, 
	actor_email VARCHAR, 
	action VARCHAR NOT NULL, 
	record_type VARCHAR, 
	record_id VARCHAR, 
	reason TEXT, 
	policy_version VARCHAR, 
	timestamp DATETIME, 
	details TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
)""")
    op.execute("""CREATE INDEX ix_audit_logs_id ON audit_logs (id)""")
    op.execute("""CREATE TABLE attendance_records (
	id INTEGER NOT NULL, 
	student_id INTEGER NOT NULL, 
	session_id INTEGER NOT NULL, 
	status VARCHAR NOT NULL, 
	marked_by VARCHAR, 
	timestamp DATETIME, 
	match_score FLOAT, 
	liveness_status VARCHAR, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_student_session UNIQUE (student_id, session_id), 
	FOREIGN KEY(student_id) REFERENCES students (id), 
	FOREIGN KEY(session_id) REFERENCES class_sessions (id)
)""")
    op.execute("""CREATE INDEX ix_attendance_records_id ON attendance_records (id)""")
    op.execute("""CREATE INDEX ix_attendance_records_session_id ON attendance_records (session_id)""")
    op.execute("""CREATE INDEX ix_attendance_records_student_id ON attendance_records (student_id)""")
    op.execute("""CREATE TABLE attendance_suggestions (
	id INTEGER NOT NULL, 
	student_id INTEGER NOT NULL, 
	session_id INTEGER NOT NULL, 
	positive_checkpoints INTEGER, 
	total_valid_checkpoints INTEGER, 
	suggested_outcome VARCHAR NOT NULL, 
	explanation VARCHAR, 
	review_status VARCHAR, 
	reviewed_by INTEGER, 
	reviewed_at DATETIME, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(student_id) REFERENCES students (id), 
	FOREIGN KEY(session_id) REFERENCES class_sessions (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
)""")
    op.execute("""CREATE INDEX ix_attendance_suggestions_id ON attendance_suggestions (id)""")
    op.execute("""CREATE TABLE checkpoints (
	id INTEGER NOT NULL, 
	session_id INTEGER NOT NULL, 
	checkpoint_index INTEGER NOT NULL, 
	scheduled_at DATETIME NOT NULL, 
	window_seconds INTEGER, 
	status VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(session_id) REFERENCES class_sessions (id)
)""")
    op.execute("""CREATE INDEX ix_checkpoints_id ON checkpoints (id)""")
    op.execute("""CREATE TABLE checkpoint_observations (
	id INTEGER NOT NULL, 
	session_id INTEGER NOT NULL, 
	checkpoint_id INTEGER NOT NULL, 
	student_id INTEGER NOT NULL, 
	outcome VARCHAR NOT NULL, 
	confidence FLOAT, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_checkpoint_obs UNIQUE (session_id, student_id, checkpoint_id), 
	FOREIGN KEY(session_id) REFERENCES class_sessions (id), 
	FOREIGN KEY(checkpoint_id) REFERENCES checkpoints (id), 
	FOREIGN KEY(student_id) REFERENCES students (id)
)""")
    op.execute("""CREATE INDEX ix_checkpoint_observations_id ON checkpoint_observations (id)""")


def downgrade() -> None:
    for t in ["checkpoint_observations", "checkpoints", "attendance_suggestions", "attendance_records",
              "audit_logs", "class_sessions", "sections", "face_templates", "courses", "students", "users"]:
        op.execute(f"DROP TABLE IF EXISTS {t}")
