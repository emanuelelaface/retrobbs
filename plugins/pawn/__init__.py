"""The Pawn v2.3 for RetroBBS."""
import logging
from .processor import MachineError
from .terminal import EndSession, Session


def setup():
    return 'PAWN', []


def plugFunction(conn):
    session = None
    try:
        session = Session(conn)
        session.run()
    except EndSession:
        pass
    except (MachineError, OSError, ValueError) as err:
        logging.getLogger(__name__).exception('The Pawn: %s', err)
        if conn.connected:
            if session:
                session.reset()
            conn.SendTML('<CLR>The Pawn - game unavailable.<BR>Check the server log.<BR>Press a key.')
            conn.Receive(1)
    finally:
        if conn.connected and session:
            session.reset(leaving=True)
