"""Connected stock notices and reorder review requests."""

from alembic import op

from app.models.operations import OperationsNotice, ReorderRequest

revision = "0002_connected_operations"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    for model in (OperationsNotice, ReorderRequest):
        model.__table__.create(bind=bind, checkfirst=True)
        if bind.dialect.name == "postgresql":
            name = model.__tablename__
            op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {name} FORCE ROW LEVEL SECURITY")
            op.execute(f"DROP POLICY IF EXISTS tenant_iso_{name} ON {name}")
            op.execute(
                f"CREATE POLICY tenant_iso_{name} ON {name} USING (organization_id = NULLIF(current_setting('app.current_organization_id', true), '')::uuid) WITH CHECK (organization_id = NULLIF(current_setting('app.current_organization_id', true), '')::uuid)"
            )


def downgrade():
    for model in (ReorderRequest, OperationsNotice):
        model.__table__.drop(bind=op.get_bind(), checkfirst=True)
