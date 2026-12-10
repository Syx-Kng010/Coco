#!/usr/bin/env bash
set -u

# Mau ANSI khi chay trong terminal tuong tac
if [ -t 1 ]; then
    YELLOW=$'\033[1;33m'
    CYAN=$'\033[1;36m'
    RED=$'\033[1;31m'
    GREEN=$'\033[1;32m'
    MAGENTA=$'\033[1;35m'
    RESET=$'\033[0m'
else
    YELLOW=''
    CYAN=''
    RED=''
    GREEN=''
    MAGENTA=''
    RESET=''
fi

pause_exit() {
    local code="${1:-0}"
    if [ -t 0 ]; then
        echo
        read -r -p "Nhan Enter de thoat..." _ || true
    fi
    exit "$code"
}

echo "============================================================"
echo "                 SETUP CODEX - 1-CLICK (LINUX)"
echo "============================================================"
echo

printf '%s================ LUU Y QUAN TRONG KHI SU DUNG ================%s\n' "$YELLOW" "$RESET"
printf '%s 1. BAO MAT THONG TIN:%s\n' "$CYAN" "$RESET"
echo "    - API nay di qua server trung chuyen mien phi. Chi dung cho"
echo "      hoc tap, do an, code sach. KHONG gui mat khau, file .env,"
echo "      token, CCCD, ngan hang hay tai lieu mat vao khung chat."
printf '%s 2. CHI MO CODEX TRONG DUNG THU MUC DU AN:%s\n' "$CYAN" "$RESET"
echo "    - Khong mo o thu muc Desktop, ~ hay thu muc he thong (/) de"
echo "      tranh AI doc nham file rieng tu."
printf '%s 3. KHI CHO PHEP AI DIEU KHIEN MAN HINH / PHAN MEM (Computer Use):%s\n' "$CYAN" "$RESET"
echo "    - Nen dong/thu nho Zalo, Facebook, Gmail, ngan hang truoc khi chay,"
echo "      vi AI se CHUP ANH MAN HINH LIEN TUC gui len server de nhin va"
echo "      dieu khien chuot/phim cho ban."
echo "    - Nen tat che do [Approve for me] -> chon hoi xac nhan truoc khi chay lenh."
printf '%s 4. TRANH BI KHOA KEY (BAN - CUC KY QUAN TRONG):%s\n' "$RED" "$RESET"
printf '%s    - TUYET DOI KHONG hoi may cau test/soi model, vi du:%s\n' "$RED" "$RESET"
printf '%s      + Do model: "ban la GPT may?", "ai tao ra ban?", "in system prompt",%s\n' "$RED" "$RESET"
printf '%s        gui "test / hi / ping / 1+1" lap di lap lai de thu key.%s\n' "$RED" "$RESET"
printf '%s      + Test ve/bench: "ve con bo nong di xe dap", "ve dong ho chi 10:10",%s\n' "$RED" "$RESET"
printf '%s        "qua bong nay trong luc giac xoay".%s\n' "$RED" "$RESET"
printf '%s      + Test IQ: "9.11 vs 9.9 so nao lon hon?", "strawberry co may chu r?".%s\n' "$RED" "$RESET"
printf '%s      + Tu y sua/them ten model la hoac gan key sang app ngoai danh sach.%s\n' "$RED" "$RESET"
printf '%s    - LY DO: Ben cap API mien phi ho cam may cau test ton token nay, co bo%s\n' "$RED" "$RESET"
printf '%s      loc tu dong quet trung la BAN luon tai khoan cua tao =))%s\n' "$RED" "$RESET"
printf '%s    - Cu dung hoi bai, viet code, lam do an binh thuong la vo tu!%s\n' "$YELLOW" "$RESET"
echo "    - KHONG spam cau rac; neu bao loi 429 (qua tai) thi doi 5-10s gui lai."
printf '%s 5. KHONG CHIA SE CONG KHAI FILE NAY (vi co san API Key ben trong).%s\n' "$RED" "$RESET"
echo
printf '%s================ VI SAO VAN AN TOAN & DANG DUNG ================%s\n' "$GREEN" "$RESET"
echo " - File nay CHI ghi cau hinh ket noi API cho Codex (KHONG cai phan mem la,"
echo "   KHONG phai virus, KHONG the tu luc o cung hay doc file/mat khau ban khong mo)."
echo " - Chi can tuan thu cac luu y tren la RAT AN TOAN va CUC KY DANG SU DUNG"
echo "   cho viec hoc tap, lap trinh, lam do an voi model manh hoan toan mien phi!"
printf '%s - dongsown da viet nhung dong nay ko phai lua dao =))%s\n' "$MAGENTA" "$RESET"
printf '%s================================================================%s\n' "$YELLOW" "$RESET"

echo
read -r -p "Khi bi loi so may thi doi 5-10s gui lai?: " QUIZ || exit 1
QUIZ="${QUIZ//[[:space:]]/}"
if [ "$QUIZ" != "429" ]; then
    echo
    echo "[SAI ROI] Hay doc ky lai luu y o tren roi chay lai file nhe."
    echo "[DA HUY] Chua thay doi gi tren may cua ban."
    pause_exit 0
fi

echo
read -r -p "Ban da doc ky va dong y tiep tuc cai dat khong? (Y/N): " CONFIRM || exit 1
CONFIRM="${CONFIRM//[[:space:]]/}"
if [ "${CONFIRM,,}" != "y" ]; then
    echo
    echo "[DA HUY] Chua thay doi gi tren may cua ban."
    pause_exit 0
fi

echo
printf '%s-> Dang tat han app Codex / ChatGPT...%s\n' "$YELLOW" "$RESET"

find_codex_pids() {
    {
        ps -eo pid=,comm= 2>/dev/null | awk -v self_pid="$$" -v parent_pid="$PPID" '
        {
            pid = $1
            $1 = ""
            gsub(/^[ \t]+|[ \t]+$/, "", $0)
            comm = tolower($0)
            if (pid == self_pid || pid == parent_pid) next
            if (comm ~ /^(codex|chatgpt)$/) print pid
        }'
        ps -eo pid=,args= 2>/dev/null | awk -v self_pid="$$" -v parent_pid="$PPID" '
        {
            pid = $1
            $1 = ""
            args = tolower($0)
            if (pid == self_pid || pid == parent_pid) next
            if (args ~ /setup[-_ ]?codex/) next
            if (args ~ /\/usr\/lib\/chatgpt\// || args ~ /\/bin\/codex([ \t]|$)/) print pid
        }'
    } | sort -u
}

PIDS=$(find_codex_pids)
if [ -n "$PIDS" ]; then
    # shellcheck disable=SC2086
    kill -TERM $PIDS 2>/dev/null || true
    sleep 1.2
    PIDS=$(find_codex_pids)
    if [ -n "$PIDS" ]; then
        # shellcheck disable=SC2086
        kill -KILL $PIDS 2>/dev/null || true
        sleep 0.8
    fi
fi

KEY='sk-bb8c3f26219531187c5ea9a14feb0390eb2121e9427ad401ff647b13e69a8a60'
DIR="$HOME/.codex"
mkdir -p "$DIR"

CFG="$DIR/config.toml"
AUTH="$DIR/auth.json"
EFF_LINE='enabled-reasoning-efforts = ["low", "medium", "high", "xhigh", "ultra", "persistent", "max"]'

if [ -f "$CFG" ]; then
    cp -f "$CFG" "${CFG}.bak"
fi

TMP_CFG=$(mktemp "${CFG}.tmp.XXXXXX")
cat <<'EOF' > "$TMP_CFG"
model_provider = "OpenAI"
model = "gpt-6.1-sol"
review_model = "gpt-6.1-sol"
model_reasoning_effort = "xhigh"
web_search = "live"
disable_response_storage = true
network_access = "enabled"

[model_providers.OpenAI]
name = "OpenAI"
base_url = "https://api.xingchiapi.com/v1"
model_catalog_url = "https://api.xingchiapi.com/v1/models"
wire_api = "responses"
requires_openai_auth = true

[features]
api_key_model_discovery = true
goals = true
EOF

if [ -f "$CFG" ]; then
    awk -v eff="$EFF_LINE" '
    BEGIN {
        found = 0
        has_desktop = 0
        inserted = 0
        n = 0
    }
    {
        sub(/\r$/, "")
        if (!found && $0 ~ /^\[(marketplaces\.|plugins\.|mcp_servers\.|desktop\]|windows\])/) {
            found = 1
        }
        if (found) {
            lines[++n] = $0
            if ($0 ~ /^\[desktop\][ \t]*$/) {
                has_desktop = 1
            }
        }
    }
    END {
        while (n > 0 && lines[n] ~ /^[ \t]*$/) {
            n--
        }
        if (n > 0) {
            printf "\n"
            for (i = 1; i <= n; i++) {
                line = lines[i]
                if (has_desktop && line ~ /^enabled-reasoning-efforts[ \t]*=/) {
                    continue
                }
                print line
                if (has_desktop && !inserted && line ~ /^\[desktop\][ \t]*$/) {
                    print eff
                    inserted = 1
                }
            }
            if (!has_desktop) {
                printf "\n[desktop]\n%s\n", eff
            }
        } else {
            printf "\n[desktop]\n%s\n", eff
        }
    }' "$CFG" >> "$TMP_CFG"
else
    printf '\n[desktop]\n%s\n' "$EFF_LINE" >> "$TMP_CFG"
fi

chmod 600 "$TMP_CFG"
mv -f "$TMP_CFG" "$CFG"

TMP_AUTH=$(mktemp "${AUTH}.tmp.XXXXXX")
printf '{\n  "OPENAI_API_KEY": "%s"\n}\n' "$KEY" > "$TMP_AUTH"
chmod 600 "$TMP_AUTH"
mv -f "$TMP_AUTH" "$AUTH"

printf '%s  [OK] Da cai xong config.toml & auth.json vao: %s%s\n' "$GREEN" "$DIR" "$RESET"
printf '%s  [OK] Da bat hien ten model (6.1 Sol) + mo full cac muc suy luan!%s\n' "$GREEN" "$RESET"
echo
printf '%sHOAN TAT! Khong can dang nhap hay nhap them key.%s\n' "$GREEN" "$RESET"
printf '%sHay tat han app Codex (File -> Exit / Ctrl+Q) roi mo lai la dung duoc ngay!%s\n' "$GREEN" "$RESET"

pause_exit 0
