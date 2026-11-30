"""Provision a local reviewer account: python scripts/create_reviewer.py USERNAME"""

import getpass
import secrets
import sys

import psycopg

from app.api.reviewer_auth import dsn, ensure_auth_tables, hash_password


def main() -> None:
    if len(sys.argv) != 2 or not sys.argv[1].strip() or len(sys.argv[1]) > 120:
        raise SystemExit("Usage: python scripts/create_reviewer.py USERNAME")
    username = sys.argv[1].strip()
    password = getpass.getpass("Reviewer password: ")
    if len(password) < 6:
        raise SystemExit("Use at least 6 characters")
    confirm = getpass.getpass("Confirm password: ")
    if password != confirm:
        raise SystemExit("Passwords do not match")
    salt = secrets.token_hex(16)
    with psycopg.connect(dsn()) as connection:
        ensure_auth_tables(connection)
        connection.execute("""INSERT INTO reviewer_accounts (username, salt, password_hash) VALUES (%s, %s, %s)
            ON CONFLICT (username) DO UPDATE SET salt = EXCLUDED.salt, password_hash = EXCLUDED.password_hash""",
            (username, salt, hash_password(password, salt)))
        connection.execute("DELETE FROM reviewer_sessions WHERE username = %s", (username,))
    print(f"Reviewer account ready: {username}")


if __name__ == "__main__":
    main()
