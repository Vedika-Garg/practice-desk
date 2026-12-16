"""Durable document queue and published evidence."""

from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    for statement in [
        "ALTER TABLE firms ADD COLUMN last_served timestamptz",
        """CREATE TABLE documents(
          id uuid PRIMARY KEY DEFAULT gen_random_uuid(), firm_id uuid NOT NULL, client_id uuid NOT NULL,
          filename text NOT NULL, mime text NOT NULL, size integer NOT NULL, sha256 text NOT NULL,
          uploader uuid NOT NULL REFERENCES users, created_at timestamptz DEFAULT now() NOT NULL,
          status text DEFAULT 'Queued' CHECK(status IN ('Queued','Processing','Ready','Failed')) NOT NULL,
          stage text DEFAULT 'extraction' CHECK(stage IN ('extraction','indexing')) NOT NULL,
          attempts integer DEFAULT 0 NOT NULL, generation bigint DEFAULT 0 NOT NULL,
          due timestamptz DEFAULT now() NOT NULL, lease_until timestamptz, heartbeat timestamptz,
          error text, inject boolean DEFAULT false NOT NULL, ready_at timestamptz,
          FOREIGN KEY(firm_id,client_id) REFERENCES clients(firm_id,id),
          UNIQUE(client_id,sha256), UNIQUE(firm_id,client_id,id))""",
        "CREATE INDEX work_due ON documents(firm_id,due) WHERE status IN ('Queued','Processing')",
        "CREATE TABLE blobs(document_id uuid PRIMARY KEY REFERENCES documents ON DELETE CASCADE, data bytea NOT NULL)",
        "CREATE TABLE extractions(document_id uuid PRIMARY KEY REFERENCES documents ON DELETE CASCADE, data jsonb NOT NULL)",
        """CREATE TABLE chunks(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), firm_id uuid NOT NULL,
          client_id uuid NOT NULL, document_id uuid NOT NULL, ordinal integer NOT NULL,
          page integer NOT NULL CHECK(page>0), passage text NOT NULL, heading text NOT NULL,
          evidence jsonb NOT NULL, embedding vector(768), model text,
          terms tsvector GENERATED ALWAYS AS(to_tsvector('simple',heading||' '||passage)) STORED,
          UNIQUE(document_id,ordinal),
          FOREIGN KEY(firm_id,client_id,document_id) REFERENCES documents(firm_id,client_id,id) ON DELETE CASCADE)""",
        "CREATE INDEX search_terms ON chunks USING gin(terms)",
        "CREATE INDEX scoped_chunks ON chunks(firm_id,client_id,document_id)",
        """CREATE TABLE turns(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),firm_id uuid NOT NULL,
           client_id uuid NOT NULL,user_id uuid NOT NULL REFERENCES users, conversation uuid NOT NULL,
           question text NOT NULL, response jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
           FOREIGN KEY(firm_id,client_id) REFERENCES clients(firm_id,id))""",
        "CREATE INDEX history ON turns(firm_id,client_id,user_id,conversation,created_at)",
    ]:
        op.execute(statement)


def downgrade():
    for name in ("turns", "chunks", "extractions", "blobs", "documents"):
        op.drop_table(name)
    op.drop_column("firms", "last_served")
