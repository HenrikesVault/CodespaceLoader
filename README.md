# GitHub Codespaces Keep-Alive

A keep-alive script to try and keep GitHub Codespaces running. (Just a concept for now, might not even work lol)

## How to use

### 1. Get a server

You can either:
- Use an external Linux server (recommended).
- Run it inside the Codespace itself (chaotic, probably defeats the whole purpose).

### 2. Install GitHub CLI

Install `gh` using the official GitHub APT repository:

```bash
(type -p wget >/dev/null || (sudo apt update && sudo apt install wget -y)) \
    && sudo mkdir -p -m 755 /etc/apt/keyrings \
    && out=$(mktemp) && wget -nv -O "$out" https://cli.github.com/packages/githubcli-archive-keyring.gpg \
    && cat "$out" | sudo tee /etc/apt/keyrings/githubcli-archive-keyring.gpg > /dev/null \
    && sudo chmod go+r /etc/apt/keyrings/githubcli-archive-keyring.gpg \
    && sudo mkdir -p -m 755 /etc/apt/sources.list.d \
    && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" | sudo tee /etc/apt/sources.list.d/github-cli.list > /dev/null \
    && sudo apt update \
    && sudo apt install gh -y
```

### 3. Login to GitHub

Authenticate the CLI and grant it Codespaces access:

```bash
gh auth login -s codespace
```

### 4. Find your Codespace ID

List your available Codespaces:

```bash
gh codespace list
```

Copy the identifier of the Codespace you want to keep alive.

### 5. Finish setup

Run the script and finish the initial setup.

You can also create a systemd service if you want.

## Notes

- This is experimental. Don't expect it to work perfectly.
- Your codespace server can still get suspended when you reach the monthly quota.
- I am not responsible or support the abuse of GitHub Codespaces servers. Use at your own risk.
