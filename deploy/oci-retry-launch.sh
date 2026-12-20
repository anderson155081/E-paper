#!/usr/bin/env bash
# 一直嘗試建立 Oracle 免費 ARM 主機，直到成功（遇到「Out of host capacity」就等一下再試）。
# 前提：~/.oci/config 已設定好（教學 07b），並已用精靈建好 elec-paper-vcn（教學 07 第 0 步）。
# 用法（在 Mac 上，建議讓 Mac 不要睡）：  caffeinate -is deploy/oci-retry-launch.sh
# 可調整：OCPUS=4 MEMORY_GB=24 BOOT_GB=100 INTERVAL=300 deploy/oci-retry-launch.sh
set -uo pipefail

NAME="${NAME:-elec-paper}"
OCPUS="${OCPUS:-4}"
MEMORY_GB="${MEMORY_GB:-24}"
BOOT_GB="${BOOT_GB:-100}"
INTERVAL="${INTERVAL:-300}"
KEY="${KEY:-$HOME/.ssh/oracle-elec-paper.key}"
LOG="${LOG:-$HOME/oci-retry-launch.log}"
SHAPE=VM.Standard.A1.Flex

log() { printf '%s %s\n' "$(date '+%m-%d %H:%M:%S')" "$*" | tee -a "$LOG"; }
notify() { osascript -e "display notification \"$1\" with title \"Oracle 主機\" sound name \"Glass\"" 2>/dev/null || true; }
die() { log "❌ $*"; notify "$*"; exit 1; }

command -v oci > /dev/null || die "找不到 oci 指令：請先執行 uv tool install oci-cli"
[ -f "$HOME/.oci/config" ] || die "找不到 ~/.oci/config，請先照教學 07b 建立 API 金鑰"

TENANCY="$(awk -F= '/^tenancy/ {gsub(/ /,"",$2); print $2; exit}' "$HOME/.oci/config")"
[ -n "$TENANCY" ] || die "$HOME/.oci/config 裡找不到 tenancy"
oci iam region list > /dev/null 2>&1 || die "OCI 驗證失敗：請檢查 ~/.oci/config 和 API 私鑰"

# SSH key：沿用 ~/.ssh/oracle-elec-paper.key，沒有就產生一把
if [ ! -f "$KEY" ]; then
  mkdir -p "$HOME/.ssh"
  ssh-keygen -q -t ed25519 -N "" -f "$KEY" -C "elec-paper"
  log "已產生 SSH 金鑰：$KEY"
fi
[ -f "$KEY.pub" ] || ssh-keygen -y -f "$KEY" > "$KEY.pub"
chmod 600 "$KEY"

existing="$(oci compute instance list --compartment-id "$TENANCY" --display-name "$NAME" --all \
  --query "data[?\"lifecycle-state\"!='TERMINATED' && \"lifecycle-state\"!='TERMINATING'].id | [0]" --raw-output 2>/dev/null)"
[ -z "$existing" ] || [ "$existing" = "null" ] || die "已經有名為 $NAME 的主機了，不再建立（$existing）"

ADS=()
while IFS= read -r ad; do ADS+=("$ad"); done < <(oci iam availability-domain list --compartment-id "$TENANCY" \
  --query 'data[].name' --raw-output | tr -d '[]", ' | grep .)
[ "${#ADS[@]}" -gt 0 ] || die "找不到 Availability Domain"

# shellcheck disable=SC2016  # backticks are a JMESPath literal, not shell
IMAGE="$(oci compute image list --compartment-id "$TENANCY" --operating-system "Canonical Ubuntu" \
  --operating-system-version "24.04" --shape "$SHAPE" --sort-by TIMECREATED --sort-order DESC \
  --query 'data[?!contains("display-name", `Minimal`)] | [0].id' --raw-output)"
[ -n "$IMAGE" ] && [ "$IMAGE" != "null" ] || die "找不到 Ubuntu 24.04 ARM 映像檔"

SUBNET="$(oci network subnet list --compartment-id "$TENANCY" --all \
  --query "data[?contains(\"display-name\", 'public') && \"lifecycle-state\"=='AVAILABLE'] | [0].id" --raw-output)"
[ -n "$SUBNET" ] && [ "$SUBNET" != "null" ] || die "找不到公開子網路：請先照教學 07 第 0 步用精靈建立 elec-paper-vcn"

log "開始嘗試：${OCPUS} OCPU / ${MEMORY_GB}GB / 磁碟 ${BOOT_GB}GB，AD：${ADS[*]}，每 ${INTERVAL} 秒一輪。紀錄：$LOG"
attempt=0
while true; do
  for ad in "${ADS[@]}"; do
    attempt=$((attempt + 1))
    out="$(oci compute instance launch \
      --compartment-id "$TENANCY" --availability-domain "$ad" --display-name "$NAME" \
      --shape "$SHAPE" --shape-config "{\"ocpus\": $OCPUS, \"memoryInGBs\": $MEMORY_GB}" \
      --image-id "$IMAGE" --subnet-id "$SUBNET" --assign-public-ip true \
      --boot-volume-size-in-gbs "$BOOT_GB" --ssh-authorized-keys-file "$KEY.pub" \
      --wait-for-state RUNNING --max-wait-seconds 600 2>&1)"
    if grep -q '"lifecycle-state": "RUNNING"' <<< "$out"; then
      id="$(printf '%s' "$out" | grep -m1 '"id": "ocid1.instance' | cut -d'"' -f4)"
      ip="$(oci compute instance list-vnics --instance-id "$id" --query 'data[0]."public-ip"' --raw-output)"
      log "✅ 成功！第 $attempt 次嘗試。公開 IP：$ip"
      log "   連線：ssh -i $KEY ubuntu@$ip"
      log "   下一步：教學 07 第 3 節開放 80/443，再做教學 08（DuckDNS）"
      notify "建立成功！公開 IP：$ip"
      exit 0
    elif grep -qiE 'Out of host capacity|OutOfCapacity|out of capacity' <<< "$out"; then
      log "第 $attempt 次（$ad）：額滿"
    elif grep -qiE 'TooManyRequests|429' <<< "$out"; then
      log "第 $attempt 次（$ad）：被限流，多等 10 分鐘"
      sleep 600
    elif grep -qiE 'LimitExceeded|QuotaExceeded' <<< "$out"; then
      die "超過免費額度（可能已經有其他 ARM 主機）。請到主控台確認，或用 OCPUS=2 MEMORY_GB=12 重跑"
    elif grep -qiE 'NotAuthenticated|NotAuthorized' <<< "$out"; then
      die "驗證失敗：請檢查 ~/.oci/config"
    else
      log "第 $attempt 次（$ad）：其他錯誤，稍後重試：$(printf '%s' "$out" | grep -m1 -iE 'message|error' | cut -c1-200)"
    fi
  done
  sleep $((INTERVAL + RANDOM % 60))
done
