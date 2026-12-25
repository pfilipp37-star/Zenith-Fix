param([int]$Epochs=1,[int]$MaxSteps=0,[string]$Resume='',[string]$Output='runs\prototype')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$zenithArgs = @('-m','zenith.train','--epochs',"$Epochs",'--max-steps',"$MaxSteps",'--output',$Output)
if ($Resume) {$zenithArgs += @('--resume',$Resume)}
& '.\.venv\Scripts\python.exe' @zenithArgs
if ($LASTEXITCODE -ne 0) {throw 'Training interrupted or failed; inspect interrupted.pt and logs'}
