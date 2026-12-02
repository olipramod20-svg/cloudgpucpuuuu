# Optional Windows sign-in startup

CloudPilot needs its Windows companion running to read live device details or start a saved day plan. The hosted GitHub Pages preview cannot do this.

To open it when you sign in:

1. Download and extract the repository ZIP, install Python 3.10 or later if needed, and confirm `start_windows.bat` opens CloudPilot correctly.
2. Press **Windows + R**, type `shell:startup`, and press Enter.
3. Create a shortcut to the extracted `start_windows.bat` and put that shortcut in the Startup folder.
4. Sign out and back in to confirm it opens. Keep the console window open and the computer awake for scheduled work.
5. To disable startup, remove the CloudPilot shortcut from the Startup folder.

This is an optional manual shortcut. CloudPilot does not create a Windows scheduled task or change startup settings automatically. A day plan runs only when the companion is open, the computer is awake, and the chosen local time window is active.
