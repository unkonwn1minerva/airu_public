# AIRU App Build/Install Guide (Windows)

## 1) Build a desktop app
Run:

```bat
tools\setup\build_AIRU_app.bat
```

Output:

- `dist\AIRU\AIRU.exe`

## 2) Install global launcher command
Run:

```bat
tools\setup\install_AIRU_global.bat
```

This installs app files into:

- `%LOCALAPPDATA%\AIRU\app`

and creates launcher command:

- `airu`

## 3) Run from anywhere
Open a new terminal and run:

```bat
airu
```

## Notes

- To store logs/memory in a custom path, set:
  - `AIRU_DATA_DIR=C:\your\path`
- If `airu` command is not found, run the app directly:
  - `%LOCALAPPDATA%\AIRU\app\AIRU.exe`
