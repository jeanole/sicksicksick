"""Agent states (spec section 5)."""

OFFLINE = "Offline"   # DLL not initialised, board released
IDLE = "Idle"         # board ready, no job loaded
LOADED = "Loaded"     # template loaded, fields filled
PREVIEW = "Preview"   # red-light outline running
MARKING = "Marking"   # laser firing
ERROR = "Error"       # DLL or board fault

ALL = (OFFLINE, IDLE, LOADED, PREVIEW, MARKING, ERROR)

# Results of one mark attempt.
RESULT_MARKED = "marked"
RESULT_FAILED = "failed"
RESULT_STOPPED = "stopped"
RESULTS = (RESULT_MARKED, RESULT_FAILED, RESULT_STOPPED)
