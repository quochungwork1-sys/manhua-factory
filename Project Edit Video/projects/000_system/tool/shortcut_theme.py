"""Refresh only existing shortcuts whose target belongs to this installation."""
import ctypes,json,os,subprocess
from pathlib import Path

def refresh_existing(root):
    root=Path(root).resolve()
    marker=root/'.manhua-ui-mode.json'
    source_mode=marker.exists() and json.loads(marker.read_text(encoding='utf-8')).get('mode')=='source'
    # Pass paths as JSON over stdin, never compose user paths into shell code.
    script=r'''
$config = [Console]::In.ReadToEnd() | ConvertFrom-Json
$shell = New-Object -ComObject WScript.Shell
$roots = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('CommonDesktopDirectory'), (Join-Path ([Environment]::GetFolderPath('Programs')) 'Manhua Factory'))
$changed = 0
foreach ($folder in $roots) {
  if (!(Test-Path -LiteralPath $folder)) { continue }
  foreach ($file in (Get-ChildItem -LiteralPath $folder -Filter '*.lnk' -File)) {
    $link = $shell.CreateShortcut($file.FullName)
    $target = $link.TargetPath
    if ($config.locations.input -and $target.TrimEnd('\') -ieq $config.locations.input) { $link.IconLocation = (Join-Path $config.icons 'input.ico') + ',0'; $link.Save(); continue }
    if ($config.locations.output -and $target.TrimEnd('\') -ieq $config.locations.output) { $link.IconLocation = (Join-Path $config.icons 'output.ico') + ',0'; $link.Save(); continue }
    if (!$target.StartsWith($config.root + '\', [StringComparison]::OrdinalIgnoreCase)) { continue }
    $kind = 'app'
    if ($target.TrimEnd('\').EndsWith('\Project Edit Video\input', [StringComparison]::OrdinalIgnoreCase)) { $kind = 'input' }
    elseif ($target.TrimEnd('\').EndsWith('\Project Edit Video\output', [StringComparison]::OrdinalIgnoreCase)) { $kind = 'output' }
    elseif (![IO.Path]::GetFileName($target).Equals('ManhuaFactory.exe',[StringComparison]::OrdinalIgnoreCase) -and !($link.Arguments -like '*launch.py*')) { continue }
    $icon = Join-Path $config.icons ($kind + '.ico')
    if (!(Test-Path -LiteralPath $icon)) { throw 'Missing shortcut icon' }
    $link.IconLocation = $icon + ',0'
    if ($kind -eq 'app') {
      $link.TargetPath = Join-Path $config.root 'runtime\python\pythonw.exe'
      $link.Arguments = '"' + (Join-Path $config.root 'Project Edit Video\projects\000_system\tool\installed_launch.py') + '"'
      $link.WorkingDirectory = $config.root
    }
    $link.Save()
    $changed++
  }
}
Write-Output $changed
'''
    import base64
    encoded=base64.b64encode(script.encode('utf-16le')).decode()
    powershell=Path(os.environ.get('WINDIR','C:/Windows'))/'System32/WindowsPowerShell/v1.0/powershell.exe'
    result=subprocess.run([str(powershell),'-NoProfile','-NonInteractive','-EncodedCommand',encoded],
        input=json.dumps({'root':str(root),'icons':str(root/'Project Edit Video/projects/000_system/tool/assets'),'source':source_mode,'locations':{k:str((root/'Project Edit Video'/k).resolve()) for k in ('input','output')}}),text=True,capture_output=True,timeout=30,creationflags=0x08000000,check=True)
    ctypes.windll.shell32.SHChangeNotify(0x08000000,0,None,None)
    return int(result.stdout.strip())
