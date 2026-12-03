# Màn hình chờ cài đặt TMP Studio Colab (thay cửa sổ dòng lệnh đen).
# Chạy setup.ps1 ẩn ở dưới, hiện bước đang làm + nhật ký + thanh tiến độ,
# theo đúng kiểu màn hình chờ lúc mở app (tmp_studio/web/static/splash.html).
# Dùng bởi: bộ cài .exe ([Run] trong installer/TMP-Studio-Colab.iss)
# và "Cai dat TMP Studio Colab.cmd" (bản zip).
# Cần Windows PowerShell 5.1 trở lên (có sẵn trên Windows 10/11).
# Lưu ý: file này phải lưu dạng UTF-8 có BOM thì chữ tiếng Việt mới hiện đúng.

param([switch]$NoShortcut, [switch]$NoLaunch)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$setupPs1 = Join-Path $root "setup.ps1"
$iconPng = Join-Path $root "tmp_studio\web\static\icon.png"
$appCmd = Join-Path $root "TMP-Studio-Colab.cmd"
$logFile = Join-Path $env:TEMP "TMP-Studio-Colab-setup.log"
$wrapFile = Join-Path $env:TEMP "TMP-Studio-Colab-setup-run.ps1"

function Quote($s) { return "'" + ($s -replace "'", "''") + "'" }

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$bg = [System.Drawing.Color]::FromArgb(11, 10, 9)
$fg = [System.Drawing.Color]::FromArgb(186, 178, 166)
$fgBright = [System.Drawing.Color]::FromArgb(245, 241, 234)
$gold = [System.Drawing.Color]::FromArgb(255, 180, 50)
$red = [System.Drawing.Color]::FromArgb(255, 107, 107)
$green = [System.Drawing.Color]::FromArgb(120, 220, 130)
$panelBg = [System.Drawing.Color]::FromArgb(20, 18, 16)

$form = New-Object System.Windows.Forms.Form
$form.Text = "Cài đặt TMP Studio Colab"
$form.Size = New-Object System.Drawing.Size(540, 480)
$form.StartPosition = "CenterScreen"
$form.FormBorderStyle = "FixedDialog"
$form.MaximizeBox = $false
$form.MinimizeBox = $false
$form.BackColor = $bg
$form.ForeColor = $fg
$form.Font = New-Object System.Drawing.Font("Segoe UI", 9)

$pic = New-Object System.Windows.Forms.PictureBox
$pic.Size = New-Object System.Drawing.Size(64, 64)
$pic.Location = New-Object System.Drawing.Point(238, 16)
$pic.SizeMode = "StretchImage"
try { $pic.Image = [System.Drawing.Image]::FromFile($iconPng) } catch {}
$form.Controls.Add($pic)

$title = New-Object System.Windows.Forms.Label
$title.Text = "TMP Studio Colab"
$title.Font = New-Object System.Drawing.Font("Segoe UI", 18, [System.Drawing.FontStyle]::Bold)
$title.ForeColor = $fgBright
$title.Size = New-Object System.Drawing.Size(500, 32)
$title.Location = New-Object System.Drawing.Point(10, 88)
$title.TextAlign = "MiddleCenter"
$form.Controls.Add($title)

$sub = New-Object System.Windows.Forms.Label
$sub.Text = "Đang cài đặt lần đầu — cần mạng Internet, khoảng 5 đến 15 phút."
$sub.Size = New-Object System.Drawing.Size(500, 20)
$sub.Location = New-Object System.Drawing.Point(10, 122)
$sub.TextAlign = "MiddleCenter"
$form.Controls.Add($sub)

$bar = New-Object System.Windows.Forms.ProgressBar
$bar.Minimum = 0
$bar.Maximum = 100
$bar.Value = 0
$bar.Style = "Continuous"
$bar.Size = New-Object System.Drawing.Size(460, 14)
$bar.Location = New-Object System.Drawing.Point(40, 152)
$form.Controls.Add($bar)

$status = New-Object System.Windows.Forms.Label
$status.Text = "Đang chuẩn bị..."
$status.Size = New-Object System.Drawing.Size(460, 20)
$status.Location = New-Object System.Drawing.Point(40, 172)
$form.Controls.Add($status)

$logBox = New-Object System.Windows.Forms.TextBox
$logBox.Multiline = $true
$logBox.ReadOnly = $true
$logBox.ScrollBars = "Vertical"
$logBox.BackColor = $panelBg
$logBox.ForeColor = $fg
$logBox.Font = New-Object System.Drawing.Font("Consolas", 9)
$logBox.Size = New-Object System.Drawing.Size(500, 165)
$logBox.Location = New-Object System.Drawing.Point(20, 200)
$form.Controls.Add($logBox)

$btnOpen = New-Object System.Windows.Forms.Button
$btnOpen.Text = "Mở TMP Studio Colab"
$btnOpen.Size = New-Object System.Drawing.Size(130, 30)
$btnOpen.Location = New-Object System.Drawing.Point(130, 385)
$btnOpen.Enabled = $false
$form.Controls.Add($btnOpen)

$btnLog = New-Object System.Windows.Forms.Button
$btnLog.Text = "Mở nhật ký"
$btnLog.Size = New-Object System.Drawing.Size(110, 30)
$btnLog.Location = New-Object System.Drawing.Point(270, 385)
$btnLog.Enabled = $false
$form.Controls.Add($btnLog)

$btnClose = New-Object System.Windows.Forms.Button
$btnClose.Text = "Đóng"
$btnClose.Size = New-Object System.Drawing.Size(90, 30)
$btnClose.Location = New-Object System.Drawing.Point(390, 385)
$form.Controls.Add($btnClose)

$script:proc = $null
$script:lastLen = 0
$script:step = 0
$script:finished = $false
$script:stepPct = @(0, 15, 35, 60, 80, 95)

function Open-App {
    if (Test-Path -LiteralPath $appCmd) {
        try { Start-Process -FilePath $appCmd -WindowStyle Hidden | Out-Null } catch {}
    }
}

$closeTimer = New-Object System.Windows.Forms.Timer
$closeTimer.Interval = 2500
$closeTimer.Add_Tick({
    $closeTimer.Stop()
    $form.Close()
})

$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 400
$timer.Add_Tick({
    if ($script:finished) { return }
    $raw = $null
    $fs = $null
    $sr = $null
    try {
        $fs = New-Object System.IO.FileStream($logFile, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
        $sr = New-Object System.IO.StreamReader($fs)
        $raw = $sr.ReadToEnd()
    } catch {
        $raw = $null
    } finally {
        if ($sr) { $sr.Close() }
        if ($fs) { $fs.Close() }
    }
    if (($null -ne $raw) -and ($raw.Length -gt $script:lastLen)) {
        $delta = $raw.Substring($script:lastLen)
        $script:lastLen = $raw.Length
        $logBox.AppendText($delta)
        $matches = [regex]::Matches($delta, '\[(\d)/5\]\s*([^\r\n]*)')
        foreach ($m in $matches) {
            $n = [int]$m.Groups[1].Value
            if ($n -ge 0 -and $n -le 5) {
                $script:step = $n
                $status.Text = "Bước $n/5: " + $m.Groups[2].Value.Trim()
                $bar.Value = $script:stepPct[$n]
            }
        }
    }
    if (($null -ne $script:proc) -and $script:proc.HasExited) {
        $timer.Stop()
        $script:finished = $true
        if ($script:proc.ExitCode -eq 0) {
            $bar.Value = 100
            $status.Text = "Cài đặt xong! Đang mở TMP Studio Colab..."
            $status.ForeColor = $green
            $btnOpen.Enabled = $true
            Open-App
            $closeTimer.Start()
        } else {
            $status.Text = "Cài đặt chưa xong — xem lỗi ở nhật ký bên dưới."
            $status.ForeColor = $red
            $btnLog.Enabled = $true
        }
    }
})

$btnOpen.Add_Click({ Open-App; $form.Close() })
$btnLog.Add_Click({ try { Start-Process -FilePath "notepad.exe" -ArgumentList $logFile | Out-Null } catch {} })
$btnClose.Add_Click({
    if (($null -ne $script:proc) -and (-not $script:proc.HasExited)) {
        try { $script:proc.Kill() } catch {}
    }
    $form.Close()
})
$form.Add_FormClosing({
    if (($null -ne $script:proc) -and (-not $script:proc.HasExited)) {
        try { $script:proc.Kill() } catch {}
    }
})

if (-not (Test-Path -LiteralPath $setupPs1)) {
    $status.Text = "Không thấy setup.ps1 — hãy giải nén file zip ra một thư mục rồi chạy lại."
    $status.ForeColor = $red
    $btnLog.Enabled = $false
} else {
    if (Test-Path -LiteralPath $logFile) {
        try { Remove-Item -LiteralPath $logFile -Force } catch {}
    }
    $wrap = "$ErrorActionPreference = 'Continue'`r`n"
    $wrap += "`$env:TMP_STUDIO_COLAB_INSTALLER = '1'`r`n"
    $wrap += "Start-Transcript -Path " + (Quote $logFile) + " -Force | Out-Null`r`n"
    $flags = " -NoLaunch"
    if ($NoShortcut) { $flags += " -NoShortcut" }
    $wrap += "& " + (Quote $setupPs1) + $flags + "`r`n"
    $wrap += "`$code = `$LASTEXITCODE`r`n"
    $wrap += "try { Stop-Transcript | Out-Null } catch {}`r`n"
    $wrap += "exit `$code`r`n"
    # Ghi kèm BOM để PowerShell đọc đúng đường dẫn có dấu tiếng Việt
    [System.IO.File]::WriteAllText($wrapFile, $wrap, (New-Object System.Text.UTF8Encoding($true)))
    $script:proc = Start-Process -FilePath "powershell.exe" -ArgumentList @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $wrapFile) -WindowStyle Hidden -PassThru
    $timer.Start()
}

[System.Windows.Forms.Application]::Run($form)
