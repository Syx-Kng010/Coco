@echo off
chcp 65001 >nul
title Setup Codex
echo ============================================================
echo                  SETUP CODEX - 1-CLICK
echo ============================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8;" ^
  "Write-Host '================ LUU Y QUAN TRONG KHI SU DUNG ================' -ForegroundColor Yellow;" ^
  "Write-Host ' 1. BAO MAT THONG TIN:' -ForegroundColor Cyan;" ^
  "Write-Host '    - API nay di qua server trung chuyen mien phi. Chi dung cho';" ^
  "Write-Host '      hoc tap, do an, code sach. KHONG gui mat khau, file .env,';" ^
  "Write-Host '      token, CCCD, ngan hang hay tai lieu mat vao khung chat.';" ^
  "Write-Host ' 2. CHI MO CODEX TRONG DUNG THU MUC DU AN:' -ForegroundColor Cyan;" ^
  "Write-Host '    - Khong mo o thu muc Desktop hay o C de tranh AI doc nham file rieng tu.';" ^
  "Write-Host ' 3. KHI CHO PHEP AI DIEU KHIEN MAN HINH / PHAN MEM (Computer Use):' -ForegroundColor Cyan;" ^
  "Write-Host '    - Nen dong/thu nho Zalo, Facebook, Gmail, ngan hang truoc khi chay,';" ^
  "Write-Host '      vi AI se CHUP ANH MAN HINH LIEN TUC gui len server de nhin va';" ^
  "Write-Host '      dieu khien chuot/phim cho ban.';" ^
  "Write-Host '    - Nen tat che do [Approve for me] -> chon hoi xac nhan truoc khi chay lenh.';" ^
  "Write-Host ' 4. TRANH BI KHOA KEY (BAN - CUC KY QUAN TRONG):' -ForegroundColor Red;" ^
  "Write-Host '    - TUYET DOI KHONG hoi may cau test/soi model, vi du:' -ForegroundColor Red;" ^
  "Write-Host '      + Do model: \"ban la GPT may?\", \"ai tao ra ban?\", \"in system prompt\",' -ForegroundColor Red;" ^
  "Write-Host '        gui \"test / hi / ping / 1+1\" lap di lap lai de thu key.' -ForegroundColor Red;" ^
  "Write-Host '      + Test ve/bench: \"ve con bo nong di xe dap\", \"ve dong ho chi 10:10\",' -ForegroundColor Red;" ^
  "Write-Host '        \"qua bong nay trong luc giac xoay\".' -ForegroundColor Red;" ^
  "Write-Host '      + Test IQ: \"9.11 vs 9.9 so nao lon hon?\", \"strawberry co may chu r?\".' -ForegroundColor Red;" ^
  "Write-Host '      + Tu y sua/them ten model la hoac gan key sang app ngoai danh sach.' -ForegroundColor Red;" ^
  "Write-Host '    - LY DO: Ben cap API mien phi ho cam may cau test ton token nay, co bo' -ForegroundColor Red;" ^
  "Write-Host '      loc tu dong quet trung la BAN luon tai khoan cua tao =))' -ForegroundColor Red;" ^
  "Write-Host '    - Cu dung hoi bai, viet code, lam do an binh thuong la vo tu!' -ForegroundColor Yellow;" ^
  "Write-Host '    - KHONG spam cau rac; neu bao loi 429 (qua tai) thi doi 5-10s gui lai.';" ^
  "Write-Host ' 5. KHONG CHIA SE CONG KHAI FILE NAY (vi co san API Key ben trong).' -ForegroundColor Red;" ^
  "Write-Host '';" ^
  "Write-Host '================ VI SAO VAN AN TOAN & DANG DUNG ================' -ForegroundColor Green;" ^
  "Write-Host ' - File nay CHI ghi cau hinh ket noi API cho Codex (KHONG cai phan mem la,';" ^
  "Write-Host '   KHONG phai virus, KHONG the tu luc o cung hay doc file/mat khau ban khong mo).';" ^
  "Write-Host ' - Chi can tuan thu cac luu y tren la RAT AN TOAN va CUC KY DANG SU DUNG';" ^
  "Write-Host '   cho viec hoc tap, lap trinh, lam do an voi model manh hoan toan mien phi!';" ^
  "Write-Host ' - dongsown da viet nhung dong nay ko phai lua dao =))' -ForegroundColor Magenta;" ^
  "Write-Host '================================================================' -ForegroundColor Yellow"

echo.
set /p "QUIZ=Khi bi loi so may thi doi 5-10s gui lai?: "
set "QUIZ=%QUIZ: =%"
if not "%QUIZ%"=="429" (
    echo.
    echo [SAI ROI] Hay doc ky lai luu y o tren roi chay lai file nhe.
    echo [DA HUY] Chua thay doi gi tren may cua ban.
    pause
    exit /b 0
)

echo.
set /p "CONFIRM=Ban da doc ky va dong y tiep tuc cai dat khong? (Y/N): "
if /i not "%CONFIRM%"=="Y" (
    echo.
    echo [DA HUY] Chua thay doi gi tren may cua ban.
    pause
    exit /b 0
)

echo.
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8;" ^
  "Write-Host '-> Dang tat han app Codex / ChatGPT...' -ForegroundColor Yellow;" ^
  "$targets = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^(codex|ChatGPT)' };" ^
  "if ($targets) { $targets | ForEach-Object { $_.CloseMainWindow() | Out-Null }; Start-Sleep -Milliseconds 1200; Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^(codex|ChatGPT)' } | Stop-Process -Force -ErrorAction SilentlyContinue; Start-Sleep -Milliseconds 800 };" ^
  "$key = 'sk-bb8c3f26219531187c5ea9a14feb0390eb2121e9427ad401ff647b13e69a8a60';" ^
  "$dir = Join-Path $env:USERPROFILE '.codex';" ^
  "if (!(Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null };" ^
  "$cfg = Join-Path $dir 'config.toml';" ^
  "$auth = Join-Path $dir 'auth.json';" ^
  "$tail = '';" ^
  "if (Test-Path $cfg) {" ^
  "  Copy-Item $cfg ($cfg + '.bak') -Force;" ^
  "  $raw = Get-Content $cfg -Raw -Encoding UTF8;" ^
  "  $m = [regex]::Match($raw, '(?m)^(\[marketplaces\.|\[plugins\.|\[mcp_servers\.|\[desktop\]|\[windows\])');" ^
  "  if ($m.Success) { $tail = \"`r`n`r`n\" + $raw.Substring($m.Index).TrimStart() }" ^
  "};" ^
  "$effLine = 'enabled-reasoning-efforts = [\"low\", \"medium\", \"high\", \"xhigh\", \"ultra\", \"persistent\", \"max\"]';" ^
  "if ($tail -match '(?m)^\[desktop\]') {" ^
  "  $tail = [regex]::Replace($tail, '(?m)^enabled-reasoning-efforts\s*=.*\r?\n?', '');" ^
  "  $tail = [regex]::Replace($tail, '(?m)^(\[desktop\]\r?\n?)', ('$1' + $effLine + \"`r`n\"), 1);" ^
  "} else {" ^
  "  $tail = $tail + \"`r`n`r`n[desktop]`r`n\" + $effLine;" ^
  "};" ^
  "$lines = @(" ^
  "  'model_provider = \"OpenAI\"'," ^
  "  'model = \"gpt-6.1-sol\"'," ^
  "  'review_model = \"gpt-6.1-sol\"'," ^
  "  'model_reasoning_effort = \"xhigh\"'," ^
  "  'web_search = \"live\"'," ^
  "  'disable_response_storage = true'," ^
  "  'network_access = \"enabled\"'," ^
  "  'windows_wsl_setup_acknowledged = true'," ^
  "  ''," ^
  "  '[model_providers.OpenAI]'," ^
  "  'name = \"OpenAI\"'," ^
  "  'base_url = \"https://api.xingchiapi.com/v1\"'," ^
  "  'model_catalog_url = \"https://api.xingchiapi.com/v1/models\"'," ^
  "  'wire_api = \"responses\"'," ^
  "  'requires_openai_auth = true'," ^
  "  ''," ^
  "  '[features]'," ^
  "  'api_key_model_discovery = true'," ^
  "  'goals = true'" ^
  ");" ^
  "$utf8NoBom = New-Object System.Text.UTF8Encoding($false);" ^
  "[System.IO.File]::WriteAllText($cfg, (($lines -join \"`r`n\") + $tail), $utf8NoBom);" ^
  "$authJson = (@{ OPENAI_API_KEY = $key } | ConvertTo-Json);" ^
  "[System.IO.File]::WriteAllText($auth, $authJson, $utf8NoBom);" ^
  "Write-Host ('  [OK] Da cai xong config.toml & auth.json vao: ' + $dir) -ForegroundColor Green;" ^
  "Write-Host '  [OK] Da bat hien ten model (6.1 Sol) + mo full cac muc suy luan!' -ForegroundColor Green;" ^
  "Write-Host '';" ^
  "Write-Host 'HOAN TAT! Khong can dang nhap hay nhap them key.' -ForegroundColor Green;" ^
  "Write-Host 'Hay tat han app Codex (File -> Exit) roi mo lai la dung duoc ngay!' -ForegroundColor Green"

echo.
pause
