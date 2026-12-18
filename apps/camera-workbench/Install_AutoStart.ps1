$startupDir = [Environment]::GetFolderPath("Startup")
$shortcutPath = Join-Path $startupDir "MiCamWorkbench.lnk"

$wsh = New-Object -ComObject WScript.Shell
$sc = $wsh.CreateShortcut($shortcutPath)
$sc.TargetPath = "C:\Halfwave platforms\mi-cam-workbench\.venv\Scripts\pythonw.exe"
$sc.Arguments = "`"C:\Halfwave platforms\mi-cam-workbench\launcher.py`""
$sc.WorkingDirectory = "C:\Halfwave platforms\mi-cam-workbench"
$sc.Description = "Auto-starts Mi Cam Workbench and opens portal when camera comes online"
$sc.Save()

Write-Output "Startup shortcut created at: $shortcutPath"
