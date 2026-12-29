"""RetroBBS discovers packages in plugins/ via common.extensions.RegisterPlugins."""
from .terminal import EndSession, Session


def setup():
    return 'LIGHTHOUSE', []


def plugFunction(conn):
    session = Session(conn)
    try:
        session.run()
    except EndSession:
        pass
    finally:
        if conn.connected:
            session.reset(leaving=True)
