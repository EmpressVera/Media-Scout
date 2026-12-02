# Media Scout

Media Scout is a Windows desktop app that searches a local folder of images and videos with Mistral Clipstral. Describe what you want to find or pick a reference image, then open the strongest matches from the results grid.

## Set up on a fresh Windows PC

These steps are for 64-bit Windows on an Intel or AMD PC. Use PowerShell for the commands below. You’ll need internet access to download the app, Python packages, and model. Allow room for the model (about 2.5 GB), the Python environment, and your index. CUDA packages need additional disk space.

### 1. Get Python

**Skip this install** if you already have 64-bit Python **3.13 or 3.12** with Tcl/Tk and the `py` launcher. Check Python 3.13 with the command below. Use `-3.12` instead if that’s the version you have. A version followed by `64-bit: True` means it’s ready.

```powershell
py -3.13 -c "import sys, tkinter, venv; print(sys.version); print('64-bit:', sys.maxsize > 2**32)"
```

On a fresh PC, install the [Python Install Manager](https://www.python.org/downloads/windows/), open a new PowerShell window, and run `py install 3.13`. Then repeat the check above. A traditional Python installer also works with **Tcl/Tk** and the **Python launcher** enabled. If you have a compatible Python at a custom path, run `Setup.cmd` from the app folder with `-PythonExecutable 'C:\Path\To\python.exe'` once.

### 2. Get Media Scout

**Skip this step** if you already have an app folder containing `Media Scout.vbs`, `Setup.cmd`, and the `media_scout` folder.

For in-app updates, install [Git for Windows](https://git-scm.com/install/windows) with Git Credential Manager enabled. Skip the Git install if `git --version` works in PowerShell. Open a new PowerShell window after installing, then clone the project into your Windows user folder.

```powershell
Set-Location $env:USERPROFILE
git clone https://github.com/EmpressVera/Media-Scout.git
Set-Location .\Media-Scout
```

If the repository is private, sign in when Git prompts you with a GitHub account that has access. If the prompt doesn’t appear, see [GitHub’s instructions for Git Credential Manager](https://docs.github.com/en/get-started/git-basics/caching-your-github-credentials-in-git). If you’re using a source ZIP, extract it to a writable folder and open the inner folder that contains `Media Scout.vbs`. A ZIP copy can run without Git. In-app updates require a clone.

### 3. Get the Clipstral model

**Skip this entire step** if you already downloaded the complete [Mistral Clipstral repository](https://huggingface.co/mistralai/Mistral-Multimodal-Embed-1B). Keep its `model.safetensors`, configuration, tokenizer, and Python files together. Media Scout runs the model’s Python code, so use the official download or a copy you trust.

If `hf --version` works, skip installing the CLI. Otherwise, run the [Hugging Face CLI installer for Windows](https://huggingface.co/docs/huggingface_hub/en/guides/cli#standalone-installer-recommended) and reopen PowerShell afterward.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "& ([scriptblock]::Create((Invoke-RestMethod https://hf.co/cli/install.ps1))) -ExcludeSkill"
```

Download all model files to a folder outside the app checkout. The official model is public and can be downloaded without signing in.

```powershell
hf download mistralai/Mistral-Multimodal-Embed-1B --local-dir "$env:USERPROFILE\Models\Clipstral"
```

### 4. Choose CPU or NVIDIA CUDA

- **CPU** — If you have no compatible NVIDIA GPU or prefer CPU mode, skip to step 5. First launch installs the CPU build and other Python packages into Media Scout’s own environment.
- **CUDA already working in Media Scout** — If Media Scout already scans on CUDA, skip this step. A CUDA build installed for a different app is separate from Media Scout’s environment.
- **First-time CUDA setup** — Follow the steps below before opening the app if you want to avoid downloading the CPU build first. You can also switch an existing Media Scout installation to CUDA by closing it and following the same steps.

1. Run `nvidia-smi` in PowerShell to confirm Windows can see your NVIDIA GPU and driver. If the driver is missing or outdated for the PyTorch build you want to use, install the [NVIDIA driver for your GPU](https://www.nvidia.com/en-us/drivers/) and reboot if prompted. PyTorch includes the CUDA runtime for its prebuilt packages. Skip the standalone CUDA Toolkit and cuDNN installs.
2. In PowerShell, go to the app folder itself, where `Setup.cmd` is located. For a GPU and driver that support CUDA 13.0 and the corresponding PyTorch build, run the following.

   ```powershell
   .\Setup.cmd -TorchIndex 'https://download.pytorch.org/whl/cu130'
   ```

   For a different supported CUDA build, open the [PyTorch installer selector](https://pytorch.org/get-started/locally/), pick **Windows**, **Pip**, **Python**, and a CUDA version supported by your GPU and driver, then substitute its `--index-url` value in the command above. Media Scout’s setup installs the matching PyTorch and TorchVision packages along with the rest of its dependencies.

3. Look for `CUDA available: True` at the end of setup. In Media Scout, select **Auto** or **NVIDIA CUDA** under **Device**. **Auto** uses CUDA when available. If setup reports `False`, recheck `nvidia-smi` and the PyTorch URL, or select **CPU** in the app to continue on the CPU.

### 5. Launch and run your first search

**If Media Scout already opens and your folders are selected**, skip straight to scanning or searching.

1. Open **Media Scout.vbs** from the app folder once. It installs any app dependencies needed for first launch and tries to create a **Media Scout** shortcut in the app folder, on the desktop, and in Start. If setup tells you something is missing, fix it and open Media Scout again. Setup retries until it succeeds.
2. For everyday use, open the **Media Scout** shortcut. You can search for **Media Scout** in Start and choose **Pin to taskbar**. If Windows blocks the `.vbs` launcher, open `Launch.cmd` from the app folder instead.
3. In **Model folder**, select the folder containing `model.safetensors`. The download command above places it at `%USERPROFILE%\Models\Clipstral`. In **Media folder**, select the folder you want to search. Choose **Scan or refresh folder**, then search by description or use **Search by image**.

If setup reports a PyTorch DLL import error, install or repair the [Microsoft Visual C++ Redistributable for x64](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) and reopen Media Scout.

After setup, model loading, indexing, and search run locally. Media Scout saves folder settings, embeddings, and thumbnails under `%LOCALAPPDATA%\MediaScout`. You can override that path with `MEDIA_SCOUT_DATA`.

## Update Media Scout

Select **Update Media Scout** in the app to check for a newer version and restart into it when ready. Media Scout prepares the new version separately and starts it before switching. If fetching, setup, or startup fails, the app shows the error and keeps the currently installed version available. Choose **Update Media Scout** again whenever you're ready to retry. Updates preserve the selected PyTorch download source and use the same model folder, media folder, and index.

If you originally extracted a ZIP, your model folder, media folder, and saved index can carry over to a GitHub checkout on the same PC. They are stored independently of the app folder. The `Launch.cmd`, `Setup.cmd`, and `Update.cmd` files are available for troubleshooting and manual setup.

## Using the index

- Scans include subfolders. Refreshing reuses entries for unchanged files and removes deleted files from the index. Cancel leaves completed files indexed. **View scan errors** shows which files could not be read or embedded.
- Video is indexed in 30-second clips using sampled frames. A result shows the highest-scoring segment, and **Open** launches the original video in its default player. Search uses visual content. Audio and OCR are outside this release. Animated GIFs use their first frame.
- Each media folder, adapter, and model revision has its own index. First scans and video refreshes take longer than queries against an existing index.

## Add a model

The adapter contract and registry are in [`media_scout/adapters.py`](media_scout/adapters.py). Implement `MediaEmbedder` and register the adapter by its unique `id`. Its `name` appears in the model list. The adapter validates a user-selected model folder, chooses a device, declares which media kinds it supports, and maps media and text into a common embedding space. Search normalizes the returned vectors and ranks them by cosine similarity. Bump the fingerprint when model weights or preprocessing change so incompatible vectors stay in separate indexes.

The desktop shell calls adapters through the registry. Models with different tasks, such as chat or generation, would need their own interface and task contract.
