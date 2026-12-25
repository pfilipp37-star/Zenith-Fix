$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path '.venv\Scripts\python.exe')) { python -m venv .venv }
$zenithPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $zenithPython -m pip install --no-cache-dir 'torch==2.8.0' --index-url https://download.pytorch.org/whl/cu128
if ($LASTEXITCODE -ne 0) { throw 'PyTorch installation failed' }
& $zenithPython -m pip install --no-cache-dir -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Scientific dependency installation failed' }
& $zenithPython -c "import torch; print(torch.__version__, torch.cuda.is_available()); assert torch.cuda.is_available()"
& $zenithPython -c "import site; from pathlib import Path; (Path(site.getsitepackages()[0])/'zenith_project.pth').write_text(str(Path.cwd())+'\n')"
