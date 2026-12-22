"""initial schema

Revision ID: 0001
Revises: 
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
revision: str = '0001'
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('cases',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('workspace', sa.String(length=80), nullable=False),
    sa.Column('label', sa.String(length=80), nullable=False),
    sa.Column('cargo_ref', sa.String(length=40), nullable=False),
    sa.Column('vessel', sa.String(length=80), nullable=False),
    sa.Column('discharge_port', sa.String(length=80), nullable=False),
    sa.Column('commodity', sa.String(length=80), nullable=False),
    sa.Column('mode', sa.Enum('sample', 'working', name='mode', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('review_status', sa.Enum('open', 'risk_accepted', 'clarification_requested', 'referred_contracts', 'referred_claims', name='review_status', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('revision', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_cases')),
    sa.UniqueConstraint('workspace', 'label', name=op.f('uq_cases_workspace_label'))
    )
    op.create_table('agreements',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('case_id', sa.Uuid(), nullable=False),
    sa.Column('role', sa.Enum('purchase', 'charter', 'sale', name='role', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.ForeignKeyConstraint(['case_id'], ['cases.id'], name=op.f('fk_agreements_case_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_agreements')),
    sa.UniqueConstraint('case_id', 'role', name=op.f('uq_agreements_case_id_role')),
    sa.UniqueConstraint('id', 'case_id', name=op.f('uq_agreements_id_case_id'))
    )
    op.create_table('event_sets',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('case_id', sa.Uuid(), nullable=False),
    sa.Column('version_no', sa.Integer(), nullable=False),
    sa.Column('supersedes_id', sa.Uuid(), nullable=True),
    sa.Column('state', sa.Enum('proposed', 'confirmed', 'superseded', name='state', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('source', sa.Enum('sample', 'sof_csv', 'sof_json', 'manual', name='source', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('source_name', sa.String(length=160), nullable=True),
    sa.Column('source_sha256', sa.String(length=64), nullable=True),
    sa.Column('cargo_ref', sa.String(length=40), nullable=False),
    sa.Column('discharge_port', sa.String(length=80), nullable=False),
    sa.Column('nor_validity', sa.Enum('valid', 'disputed', 'unreviewed', name='nor_validity', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('single_full_parcel', sa.Boolean(), nullable=False),
    sa.Column('continuous_time', sa.Boolean(), nullable=False),
    sa.Column('no_post_disconnection_delay', sa.Boolean(), nullable=False),
    sa.Column('basis', sa.Text(), nullable=True),
    sa.Column('created_by', sa.String(length=80), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('reviewed_by', sa.String(length=80), nullable=True),
    sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['case_id'], ['cases.id'], name=op.f('fk_event_sets_case_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['supersedes_id'], ['event_sets.id'], name=op.f('fk_event_sets_supersedes_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_event_sets')),
    sa.UniqueConstraint('case_id', 'version_no', name=op.f('uq_event_sets_case_id_version_no'))
    )
    op.create_index('uq_event_sets_confirmed', 'event_sets', ['case_id'], unique=True, postgresql_where=sa.text("state = 'confirmed'"))
    op.create_table('assessment_runs',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('case_id', sa.Uuid(), nullable=False),
    sa.Column('run_no', sa.Integer(), nullable=False),
    sa.Column('idempotency_key', sa.String(length=80), nullable=False),
    sa.Column('rule_version', sa.String(length=40), nullable=False),
    sa.Column('event_set_id', sa.Uuid(), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('outgoing_amount', sa.Numeric(precision=16, scale=2), nullable=False),
    sa.Column('incoming_amount', sa.Numeric(precision=16, scale=2), nullable=True),
    sa.Column('signed_difference', sa.Numeric(precision=16, scale=2), nullable=False),
    sa.Column('uncovered_exposure', sa.Numeric(precision=16, scale=2), nullable=False),
    sa.Column('trace', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_by', sa.String(length=80), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('stale_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('stale_reason', sa.Text(), nullable=True),
    sa.CheckConstraint('uncovered_exposure >= 0', name=op.f('ck_assessment_runs_exposure_not_negative')),
    sa.ForeignKeyConstraint(['case_id'], ['cases.id'], name=op.f('fk_assessment_runs_case_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['event_set_id'], ['event_sets.id'], name=op.f('fk_assessment_runs_event_set_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_assessment_runs')),
    sa.UniqueConstraint('case_id', 'idempotency_key', name=op.f('uq_assessment_runs_case_id_idempotency_key')),
    sa.UniqueConstraint('case_id', 'run_no', name=op.f('uq_assessment_runs_case_id_run_no'))
    )
    op.create_index('uq_assessment_runs_current', 'assessment_runs', ['case_id'], unique=True, postgresql_where=sa.text('stale_at IS NULL'))
    op.create_table('document_versions',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('case_id', sa.Uuid(), nullable=False),
    sa.Column('agreement_id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.Enum('agreement', 'amendment', name='kind', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('version_no', sa.Integer(), nullable=False),
    sa.Column('status', sa.Enum('draft', 'accepted', 'rejected', name='status', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('declared_status', sa.Enum('accepted', 'draft', 'not_stated', name='declared_status', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('amends_id', sa.Uuid(), nullable=True),
    sa.Column('supersedes_id', sa.Uuid(), nullable=True),
    sa.Column('filename', sa.String(length=160), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('byte_size', sa.Integer(), nullable=False),
    sa.Column('page_count', sa.Integer(), nullable=False),
    sa.Column('storage_key', sa.String(length=120), nullable=False),
    sa.Column('uploaded_by', sa.String(length=80), nullable=False),
    sa.Column('uploaded_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('status_by', sa.String(length=80), nullable=True),
    sa.Column('status_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('status_reason', sa.Text(), nullable=True),
    sa.Column('acceptance_span_id', sa.Uuid(), nullable=True),
    sa.CheckConstraint("(kind = 'amendment') = (amends_id IS NOT NULL)", name=op.f('ck_document_versions_amendment_target')),
    sa.ForeignKeyConstraint(['agreement_id', 'case_id'], ['agreements.id', 'agreements.case_id'], name=op.f('fk_document_versions_agreement_id_case_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['amends_id'], ['document_versions.id'], name=op.f('fk_document_versions_amends_id')),
    sa.ForeignKeyConstraint(['supersedes_id'], ['document_versions.id'], name=op.f('fk_document_versions_supersedes_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_document_versions')),
    sa.UniqueConstraint('agreement_id', 'kind', 'version_no', name=op.f('uq_document_versions_agreement_id_kind_version_no')),
    sa.UniqueConstraint('case_id', 'sha256', name=op.f('uq_document_versions_case_id_sha256')),
    sa.UniqueConstraint('id', 'case_id', name=op.f('uq_document_versions_id_case_id')),
    sa.UniqueConstraint('storage_key', name=op.f('uq_document_versions_storage_key'))
    )
    op.create_index('ix_document_versions_operative', 'document_versions', ['agreement_id', 'status'], unique=False)
    op.create_table('port_events',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('event_set_id', sa.Uuid(), nullable=False),
    sa.Column('event', sa.Enum('nor_tendered', 'idd_start', 'idd_end', 'discharge_commenced', 'hoses_disconnected', name='event', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('original_text', sa.String(length=40), nullable=False),
    sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('remark', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['event_set_id'], ['event_sets.id'], name=op.f('fk_port_events_event_set_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_port_events')),
    sa.UniqueConstraint('event_set_id', 'event', name=op.f('uq_port_events_event_set_id_event'))
    )
    op.create_table('audit_events',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('case_id', sa.Uuid(), nullable=False),
    sa.Column('actor', sa.String(length=80), nullable=False),
    sa.Column('action', sa.String(length=60), nullable=False),
    sa.Column('summary', sa.Text(), nullable=False),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('document_id', sa.Uuid(), nullable=True),
    sa.Column('assessment_id', sa.Uuid(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['assessment_id'], ['assessment_runs.id'], name=op.f('fk_audit_events_assessment_id')),
    sa.ForeignKeyConstraint(['case_id'], ['cases.id'], name=op.f('fk_audit_events_case_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['document_id'], ['document_versions.id'], name=op.f('fk_audit_events_document_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_events'))
    )
    op.create_index('ix_audit_events_history', 'audit_events', ['case_id', 'id'], unique=False)
    op.create_table('evidence_spans',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('document_id', sa.Uuid(), nullable=False),
    sa.Column('page', sa.Integer(), nullable=False),
    sa.Column('ordinal', sa.Integer(), nullable=False),
    sa.Column('char_start', sa.Integer(), nullable=False),
    sa.Column('char_end', sa.Integer(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('x0', sa.Float(), nullable=False),
    sa.Column('y0', sa.Float(), nullable=False),
    sa.Column('x1', sa.Float(), nullable=False),
    sa.Column('y1', sa.Float(), nullable=False),
    sa.ForeignKeyConstraint(['document_id'], ['document_versions.id'], name=op.f('fk_evidence_spans_document_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_evidence_spans')),
    sa.UniqueConstraint('document_id', 'page', 'ordinal', name=op.f('uq_evidence_spans_document_id_page_ordinal'))
    )
    op.create_table('extraction_runs',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('case_id', sa.Uuid(), nullable=False),
    sa.Column('document_id', sa.Uuid(), nullable=False),
    sa.Column('method', sa.Enum('sample', 'manual', 'pattern', 'model', name='method', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('status', sa.Enum('running', 'succeeded', 'failed', name='status', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('model_name', sa.String(length=120), nullable=True),
    sa.Column('schema_version', sa.String(length=40), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('started_by', sa.String(length=80), nullable=False),
    sa.Column('elapsed_ms', sa.Integer(), nullable=True),
    sa.Column('input_tokens', sa.Integer(), nullable=True),
    sa.Column('output_tokens', sa.Integer(), nullable=True),
    sa.Column('tool_trace', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('notes', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('error_code', sa.String(length=60), nullable=True),
    sa.Column('error_message', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['document_id', 'case_id'], ['document_versions.id', 'document_versions.case_id'], name=op.f('fk_extraction_runs_document_id_case_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_extraction_runs'))
    )
    op.create_index('ix_extraction_runs_history', 'extraction_runs', ['case_id', 'started_at'], unique=False)
    op.create_table('review_decisions',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('case_id', sa.Uuid(), nullable=False),
    sa.Column('assessment_id', sa.Uuid(), nullable=True),
    sa.Column('disposition', sa.Enum('open', 'risk_accepted', 'clarification_requested', 'referred_contracts', 'referred_claims', name='disposition', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('rationale', sa.Text(), nullable=False),
    sa.Column('decided_by', sa.String(length=80), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['assessment_id'], ['assessment_runs.id'], name=op.f('fk_review_decisions_assessment_id')),
    sa.ForeignKeyConstraint(['case_id'], ['cases.id'], name=op.f('fk_review_decisions_case_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_review_decisions'))
    )
    op.create_index('ix_review_decisions_history', 'review_decisions', ['case_id', 'created_at'], unique=False)
    op.create_table('document_flags',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('document_id', sa.Uuid(), nullable=False),
    sa.Column('span_id', sa.Uuid(), nullable=True),
    sa.Column('code', sa.String(length=60), nullable=False),
    sa.Column('message', sa.Text(), nullable=False),
    sa.Column('origin', sa.Enum('sample', 'manual', 'pattern', 'model', name='origin', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('state', sa.Enum('open', 'dismissed', name='state', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('resolved_by', sa.String(length=80), nullable=True),
    sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('resolution', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['document_id'], ['document_versions.id'], name=op.f('fk_document_flags_document_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['span_id'], ['evidence_spans.id'], name=op.f('fk_document_flags_span_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_document_flags'))
    )
    op.create_index(op.f('ix_document_flags_document_id'), 'document_flags', ['document_id'], unique=False)
    op.create_table('term_snapshots',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('case_id', sa.Uuid(), nullable=False),
    sa.Column('document_id', sa.Uuid(), nullable=False),
    sa.Column('sequence_no', sa.Integer(), nullable=False),
    sa.Column('origin', sa.Enum('sample', 'manual', 'pattern', 'model', name='origin', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('state', sa.Enum('candidate', 'approved', 'superseded', name='state', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('extraction_run_id', sa.Uuid(), nullable=True),
    sa.Column('applicability', sa.Enum('applicable', 'not_applicable', 'unresolved', name='applicability', native_enum=False, create_constraint=True, length=40), nullable=True),
    sa.Column('cargo_ref', sa.String(length=40), nullable=True),
    sa.Column('discharge_port', sa.String(length=80), nullable=True),
    sa.Column('currency', sa.String(length=3), nullable=True),
    sa.Column('daily_rate', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('allowed_hours', sa.Numeric(precision=8, scale=2), nullable=True),
    sa.Column('start_rule', sa.Enum('nor_delay_or_discharge', 'idd_conditional', name='start_rule', native_enum=False, create_constraint=True, length=40), nullable=True),
    sa.Column('nor_delay_hours', sa.Numeric(precision=8, scale=2), nullable=True),
    sa.Column('late_nor_delay_hours', sa.Numeric(precision=8, scale=2), nullable=True),
    sa.Column('rationale', sa.Text(), nullable=True),
    sa.Column('reviewed_by', sa.String(length=80), nullable=True),
    sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("state = 'candidate' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)", name=op.f('ck_term_snapshots_approval_is_attributed')),
    sa.CheckConstraint('allowed_hours IS NULL OR allowed_hours >= 0', name=op.f('ck_term_snapshots_allowed_not_negative')),
    sa.CheckConstraint('daily_rate IS NULL OR daily_rate > 0', name=op.f('ck_term_snapshots_rate_positive')),
    sa.ForeignKeyConstraint(['document_id', 'case_id'], ['document_versions.id', 'document_versions.case_id'], name=op.f('fk_term_snapshots_document_id_case_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['extraction_run_id'], ['extraction_runs.id'], name=op.f('fk_term_snapshots_extraction_run_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_term_snapshots')),
    sa.UniqueConstraint('document_id', 'sequence_no', name=op.f('uq_term_snapshots_document_id_sequence_no'))
    )
    op.create_index('uq_term_snapshots_approved', 'term_snapshots', ['document_id'], unique=True, postgresql_where=sa.text("state = 'approved'"))
    op.create_table('assessment_inputs',
    sa.Column('assessment_id', sa.Uuid(), nullable=False),
    sa.Column('snapshot_id', sa.Uuid(), nullable=False),
    sa.Column('role', sa.Enum('purchase', 'charter', 'sale', name='role', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.ForeignKeyConstraint(['assessment_id'], ['assessment_runs.id'], name=op.f('fk_assessment_inputs_assessment_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['snapshot_id'], ['term_snapshots.id'], name=op.f('fk_assessment_inputs_snapshot_id')),
    sa.PrimaryKeyConstraint('assessment_id', 'snapshot_id', name=op.f('pk_assessment_inputs'))
    )
    op.create_table('term_evidence',
    sa.Column('snapshot_id', sa.Uuid(), nullable=False),
    sa.Column('field', sa.String(length=40), nullable=False),
    sa.Column('span_id', sa.Uuid(), nullable=False),
    sa.Column('origin', sa.Enum('sample', 'manual', 'pattern', 'model', name='origin', native_enum=False, create_constraint=True, length=40), nullable=False),
    sa.Column('corrected', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['snapshot_id'], ['term_snapshots.id'], name=op.f('fk_term_evidence_snapshot_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['span_id'], ['evidence_spans.id'], name=op.f('fk_term_evidence_span_id')),
    sa.PrimaryKeyConstraint('snapshot_id', 'field', name=op.f('pk_term_evidence'))
    )
    op.create_index(op.f('ix_term_evidence_span_id'), 'term_evidence', ['span_id'], unique=False)
    # Added last because document_versions and evidence_spans refer to each other.
    op.create_foreign_key(
        'fk_document_versions_acceptance_span_id',
        'document_versions', 'evidence_spans', ['acceptance_span_id'], ['id'],
    )


def downgrade() -> None:
    op.drop_constraint('fk_document_versions_acceptance_span_id', 'document_versions')
    op.drop_index(op.f('ix_term_evidence_span_id'), table_name='term_evidence')
    op.drop_table('term_evidence')
    op.drop_table('assessment_inputs')
    op.drop_index('uq_term_snapshots_approved', table_name='term_snapshots', postgresql_where=sa.text("state = 'approved'"))
    op.drop_table('term_snapshots')
    op.drop_index(op.f('ix_document_flags_document_id'), table_name='document_flags')
    op.drop_table('document_flags')
    op.drop_index('ix_review_decisions_history', table_name='review_decisions')
    op.drop_table('review_decisions')
    op.drop_index('ix_extraction_runs_history', table_name='extraction_runs')
    op.drop_table('extraction_runs')
    op.drop_table('evidence_spans')
    op.drop_index('ix_audit_events_history', table_name='audit_events')
    op.drop_table('audit_events')
    op.drop_table('port_events')
    op.drop_index('ix_document_versions_operative', table_name='document_versions')
    op.drop_table('document_versions')
    op.drop_index('uq_assessment_runs_current', table_name='assessment_runs', postgresql_where=sa.text('stale_at IS NULL'))
    op.drop_table('assessment_runs')
    op.drop_index('uq_event_sets_confirmed', table_name='event_sets', postgresql_where=sa.text("state = 'confirmed'"))
    op.drop_table('event_sets')
    op.drop_table('agreements')
    op.drop_table('cases')
