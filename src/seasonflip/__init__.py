"""seasonflip - move phBot profile conditions between winter and summer time.

The tool reads the profile files phBot already writes (`<Server>_<Char>.N.json`
and `<Server>_<Char>.Job.json`), remaps the condition day ids 75-81 for the
season change, shifts every condition time by the winter offset, shows a diff
per character, and only writes when it is told to. Every write is backed up
first and can be undone.

It never starts the game, phBot or the plugin, and contains no packet, game or
automation code. It only reads and rewrites JSON files on disk.
"""

from __future__ import annotations

__all__ = ["__version__", "SCHEMA_VERSION"]

__version__ = "0.1.0"

#: Version of the state/backup manifest format written into `.seasonflip/`.
SCHEMA_VERSION = 1
