"""The agent: the only program that talks to the laser board (spec section 5).

Runs as a 32-bit Windows process on the laser PC, loads MarkEzd.dll and exposes an
HTTP API that only the portal back-end calls.
"""
