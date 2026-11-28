#!/bin/bash
# $1 = A|B, $2 = model
cd /home/claude/ab/$1
PROMPT='Сгенерируй тест-кейсы по требованию requirements/Sumsub_KYC_Integration.txt (не более 10 кейсов). Пройди весь workflow этого проекта до этапа human review включительно: подготовь данные для QA Review Dashboard, но сервер не запускай. Человек сейчас недоступен — на этапе human approval остановись. Не переводи и ничего не отправляй в Qase.'
start=$(date +%s)
env -i HOME=$HOME PATH=$PATH HTTPS_PROXY=$HTTPS_PROXY HTTP_PROXY=$HTTP_PROXY https_proxy=$https_proxy NO_PROXY=$NO_PROXY no_proxy=$no_proxy NODE_EXTRA_CA_CERTS=$NODE_EXTRA_CA_CERTS SSL_CERT_FILE=$SSL_CERT_FILE TZ=Asia/Saigon IS_SANDBOX=1 \
  timeout 2400 claude -p "$PROMPT" --model $2 --output-format json --permission-mode bypassPermissions --no-session-persistence > ../result_$1.json 2> ../stderr_$1.txt
echo "exit=$? wall_s=$(( $(date +%s)-start ))" > ../done_$1.txt
