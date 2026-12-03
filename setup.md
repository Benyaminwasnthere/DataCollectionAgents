# Python Virtual Environment (`.venv`) Setup Guide

## 1. Create the Virtual Environment

Open your terminal in your project's root directory and run:

```bash
# Windows (using the Python Launcher)
py -m venv .venv

# macOS / Linux
python3 -m venv .venv
```

---

## 2. Activate the Virtual Environment

You must activate `.venv` in every new terminal session before installing packages or running scripts.

### Windows (PowerShell)
```powershell
.\.venv\Scripts\Activate.ps1
```
> **Troubleshooting PowerShell Execution Policy:** If you get a `running scripts is disabled on this system` error, run this command once to allow local scripts:
> ```powershell
> Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
> ```

### Windows (Command Prompt / CMD)
```cmd
.venv\Scripts\activate.bat
```

### Windows (Git Bash)
```bash
source .venv/Scripts/activate
```

### macOS / Linux (Bash / Zsh)
```bash
source .venv/bin/activate
```

*Once activated, your terminal prompt will show `(.venv)` at the beginning.*

---

## 3. Upgrade `pip` & Install Dependencies

With `(.venv)` active, upgrade `pip` to avoid build/wheel issues and install your packages:

```bash
python -m pip install --upgrade pip
```

### Install from an existing `requirements.txt`
```bash
pip install -r requirements.txt
```

### Install new packages manually
```bash
pip install <package-name>
# Example: pip install requests fastapi uvicorn
```

---

## 4. Save Dependencies (`requirements.txt`)

Whenever you install new libraries that your project depends on, export them so others (or you on another machine) can reproduce the environment:

```bash
pip freeze > requirements.txt
```

---

## 5. Git Configuration (`.gitignore`)

**Never commit your `.venv` folder to Git.** Add `.venv/` to your `.gitignore` file:

```gitignore
# Virtual Environment
.venv/
venv/
env/

# Python cache
__pycache__/
*.py[cod]
*$py.class
```

---

## 6. IDE Setup (VS Code / Cursor)

1. Open the Command Palette (`Ctrl + Shift + P` on Windows/Linux, `Cmd + Shift + P` on macOS).
2. Type and select **`Python: Select Interpreter`**.
3. Choose the interpreter labeled **`./.venv/Scripts/python.exe`** (or `./.venv/bin/python`).

---

## 7. Deactivate or Delete the Environment

### Deactivate (exit `.venv`)
```bash
deactivate
```

### Reset / Rebuild from scratch
If your environment breaks or gets bloated, simply delete the folder and recreate it:

```bash
# Windows (PowerShell)
Remove-Item -Recurse -Force .venv
py -m venv .venv

# macOS / Linux
rm -rf .venv
python3 -m venv .venv

> **Prerequisite:** You will need **Ollama** installed and running locally (`http://localhost:11434`), with your required models pulled (for example, `ollama pull llama3.2:3b` and `ollama pull moondream:latest`), before running the application.

## 8. Install Ollama (System Prerequisite)

You will need **Ollama** running on your machine so your Python agents can call local LLMs and vision models:

```bash
# Windows (PowerShell)
irm [https://ollama.com/install.ps1](https://ollama.com/install.ps1) | iex

# macOS / Linux
curl -fsSL [https://ollama.com/install.sh](https://ollama.com/install.sh) | sh
```