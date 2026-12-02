# Media Scout

Media Scout is a Windows desktop app that searches a local folder of images and videos with Mistral Clipstral. Describe what you want to find or pick a reference image, then open the strongest matches from the results grid.

## Set up on Windows

1. Install [64-bit Python 3.13](https://www.python.org/downloads/windows/) with Tcl/Tk and the `py` launcher. Python 3.12 also works for setup. If Python is managed by the Python Install Manager, `py install 3.13` installs the 3.13 runtime.
2. Clone this project with Git or extract its source ZIP to a writable folder. Open **Media Scout.vbs** once. It creates the **Media Scout** desktop and Start menu shortcuts and installs the app's Python packages. If setup asks you to fix something, open Media Scout again afterward. Setup retries until it finishes.

   ```powershell
   git clone https://github.com/EmpressVera/Media-Scout Media-Scout
   ```

3. Have a complete [Mistral Clipstral model folder](https://huggingface.co/mistralai/Mistral-Multimodal-Embed-1B) ready. If you already have the model, use that folder. Otherwise, with the [Hugging Face CLI](https://huggingface.co/docs/huggingface_hub/en/guides/cli) installed, run the following in PowerShell.

   ```powershell
   hf download mistralai/Mistral-Multimodal-Embed-1B --local-dir "$env:USERPROFILE\Models\Clipstral"
   ```

4. Open **Media Scout** from the desktop or Start menu. To pin it, search for **Media Scout** in Start and choose **Pin to taskbar**. In the app, choose the folder containing `model.safetensors`, pick a media folder, and select **Scan or refresh folder**.

Setup requires internet access. After setup, model loading, indexing, and search run locally. Clipstral executes Python code from the selected model directory, so use the official download or a copy you trust. The app saves folder settings, embeddings, and thumbnails under `%LOCALAPPDATA%\MediaScout`. You can override that path with `MEDIA_SCOUT_DATA`.

### NVIDIA CUDA

In the [PyTorch installer selector](https://pytorch.org/get-started/locally/), select Windows, Pip, Python, and a CUDA version supported by your NVIDIA driver. Use the `--index-url` value it shows with setup. Run the following from the project folder, replacing the placeholder with that URL.

```powershell
.\Setup.cmd -TorchIndex '<CUDA index URL from PyTorch>'
```

The setup summary prints `CUDA available:`. In the app, **Auto** uses CUDA when available, and **CPU** lets you switch back if video clips exceed available VRAM. To use a particular Python installation, pass `-PythonExecutable 'C:\Path\To\python.exe'` to `Setup.cmd` when creating the environment.

## Update Media Scout

For one-click updates, get the app by cloning the repository once. Use **Code → Open with GitHub Desktop** on the repository page, then select **Clone**. Install [Git for Windows](https://git-scm.com/download/win) so the updater can use `git`. Sign in with an account that has access if the repository is private.

Select **Update Media Scout** in the app to check for a newer version and restart into it when ready. Media Scout prepares the new version separately and starts it before switching. If fetching, setup, or startup fails, the app shows the error and keeps the currently installed version available. Choose **Update Media Scout** again whenever you're ready to retry. Updates preserve the selected PyTorch download source and use the same model folder, media folder, and index.

If you originally extracted a ZIP, your model folder, media folder, and saved index can carry over to a GitHub checkout on the same PC. They are stored independently of the app folder. The `Launch.cmd`, `Setup.cmd`, and `Update.cmd` files are available for troubleshooting and manual setup.

## Using the index

- Scans include subfolders. Refreshing reuses entries for unchanged files and removes deleted files from the index. Cancel leaves completed files indexed. **View scan errors** shows which files could not be read or embedded.
- Video is indexed in 30-second clips using sampled frames. A result shows the highest-scoring segment, and **Open** launches the original video in its default player. Search uses visual content. Audio and OCR are outside this release. Animated GIFs use their first frame.
- Each media folder, adapter, and model revision has its own index. First scans and video refreshes take longer than queries against an existing index.

## Add a model

The adapter contract and registry are in [`media_scout/adapters.py`](media_scout/adapters.py). Implement `MediaEmbedder` and register the adapter by its unique `id`. Its `name` appears in the model list. The adapter validates a user-selected model folder, chooses a device, declares which media kinds it supports, and maps media and text into a common embedding space. Search normalizes the returned vectors and ranks them by cosine similarity. Bump the fingerprint when model weights or preprocessing change so incompatible vectors stay in separate indexes.

The desktop shell calls adapters through the registry. Models with different tasks, such as chat or generation, would need their own interface and task contract.
