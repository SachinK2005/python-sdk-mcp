# Internship Setup Guide

## Prerequisites

Install these before anything else.

- Git: https://git-scm.com/downloads
- Node.js (includes npm): https://nodejs.org/en/download
- uv (Python package manager): https://docs.astral.sh/uv/getting-started/installation/

You do not need to install Python separately. uv handles that.

After installing uv, make sure it is up to date:

```bash
uv self update
```

## GitHub account

1. Create an account at https://github.com if you do not have one
2. Go to Settings > Developer settings > Personal access tokens > Tokens (classic)
3. Click "Generate new token (classic)"
4. Give it a name, set expiry to 90 days, and check the `repo` scope
5. Copy the token and save it somewhere safe. You will not see it again.

When Git asks for a password during clone or push, use this token instead of your GitHub password.

## GitHub Desktop

1. Download and install from https://desktop.github.com
2. Open it and sign in with your GitHub account
3. Go to File > Clone Repository > URL
4. Paste `https://github.com/adharsh2208vthink/python-sdk-mcp` and choose a local folder
5. Click Clone

You can use GitHub Desktop to create branches, commit changes, and push without using the terminal.

## Clone the repo (terminal alternative)

If you prefer the terminal over GitHub Desktop:

```bash
git clone https://github.com/adharsh2208vthink/python-sdk-mcp
cd python-sdk-mcp
```

When prompted, enter your GitHub username and paste the token as the password.

## Install dependencies

```bash
uv sync --no-group docs
```

## Verify it works

```bash
uv run --frozen --with mcp mcp dev examples/mcpserver/hello_world.py
```

This opens the MCP Inspector in your browser. Select the `greet` tool, pass a name, and confirm you get a response. Hit Ctrl+C to stop the server.

## Install Kilo

Now that the repo is working, go to https://kilo.ai/cli, copy the install command for your OS, and run it from inside the repo directory.

Once installed, try this prompt to get started:

> "Give me a high level overview of this codebase. What is it, how is it structured, and what are the main components?"

That is it. You are ready to start exploring.

## Notes

- Always use `uv run --frozen` to run Python commands, not `python` directly
- Never use `pip install`. Use `uv add` if you need a new package
- Run tests with `uv run --frozen pytest`
