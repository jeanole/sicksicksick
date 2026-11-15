"""Entry point of sickshitserver.exe (PyInstaller)."""

import multiprocessing

if __name__ == "__main__":
    multiprocessing.freeze_support()  # must come first: the DLL's child process re-runs this program
    from laserportal.launcher import main

    main()
