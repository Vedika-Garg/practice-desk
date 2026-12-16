"""Identity and client boundaries."""

from alembic import op

revision = "001"
down_revision = None


def upgrade():
    for sql in [
        "CREATE TABLE users(id uuid PRIMARY KEY, email text UNIQUE NOT NULL, password_hash text NOT NULL)",
        """CREATE TABLE sessions(id uuid PRIMARY KEY, token_hash text UNIQUE NOT NULL,
            user_id uuid NOT NULL REFERENCES users, expires timestamptz NOT NULL)""",
        "CREATE TABLE firms(id uuid PRIMARY KEY, name text NOT NULL)",
        """CREATE TABLE memberships(id uuid PRIMARY KEY, firm_id uuid NOT NULL REFERENCES firms,
            user_id uuid NOT NULL REFERENCES users, role text NOT NULL
            CHECK(role IN ('owner','admin','accountant','client_user')), active boolean NOT NULL,
            UNIQUE(user_id,firm_id), UNIQUE(firm_id,id,role))""",
        """CREATE TABLE clients(id uuid PRIMARY KEY, firm_id uuid NOT NULL REFERENCES firms,
            name text NOT NULL, index_version integer NOT NULL, UNIQUE(firm_id,id))""",
        """CREATE TABLE client_assignments(firm_id uuid NOT NULL, member_id uuid NOT NULL,
            client_id uuid NOT NULL, role text NOT NULL CHECK(role IN ('accountant','client_user')),
            PRIMARY KEY(member_id,client_id),
            FOREIGN KEY(firm_id,member_id,role) REFERENCES memberships(firm_id,id,role),
            FOREIGN KEY(firm_id,client_id) REFERENCES clients(firm_id,id))""",
        "CREATE UNIQUE INDEX one_client_per_client_user ON client_assignments(member_id) WHERE role='client_user'",
        """CREATE TABLE invitations(id uuid PRIMARY KEY, firm_id uuid NOT NULL REFERENCES firms,
            email text NOT NULL, token_hash text UNIQUE NOT NULL, expires timestamptz NOT NULL,
            role text NOT NULL CHECK(role IN ('admin','accountant','client_user')), client_id uuid,
            CHECK(role <> 'client_user' OR client_id IS NOT NULL),
            FOREIGN KEY(firm_id,client_id) REFERENCES clients(firm_id,id))""",
    ]:
        op.execute(sql)


def downgrade():
    for table in (
        "invitations",
        "client_assignments",
        "clients",
        "memberships",
        "firms",
        "sessions",
        "users",
    ):
        op.drop_table(table)
