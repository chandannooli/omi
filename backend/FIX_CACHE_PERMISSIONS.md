# Fix Cache Directory Permissions

## Quick Fix (Run in Terminal)

```bash
# Fix permissions on system cache directory
chmod -R 755 ~/.cache

# Or if that doesn't work, try:
sudo chmod -R 755 ~/.cache
```

## Alternative: Use Custom Cache (Already Done)

The code now uses `backend/.cache/` instead of `~/.cache/` to avoid permission issues.

## Verify It's Working

After restarting the backend, check if the custom cache is being used:
```bash
ls -la backend/.cache/
```

You should see:
- `huggingface/` directory
- `torch/` directory

If these directories are created, the custom cache is working!

