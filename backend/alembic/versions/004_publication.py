"""Invalidate search evidence even for a maintenance deletion."""

from alembic import op

revision = "004"
down_revision = "003"


def upgrade():
    op.execute("""CREATE FUNCTION desk_after_delete() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF OLD.status='Ready' THEN
        UPDATE clients SET index_version=index_version+1
          WHERE id=OLD.client_id AND firm_id=OLD.firm_id;
        DELETE FROM turns WHERE firm_id=OLD.firm_id AND client_id=OLD.client_id
          AND response->'citations' @> jsonb_build_array(jsonb_build_object('document_id',OLD.id::text));
      END IF;
      RETURN OLD;
    END $$""")
    op.execute("""CREATE TRIGGER expire_removed_document AFTER DELETE ON documents
        FOR EACH ROW EXECUTE FUNCTION desk_after_delete()""")


def downgrade():
    op.execute("DROP TRIGGER expire_removed_document ON documents")
    op.execute("DROP FUNCTION desk_after_delete()")
