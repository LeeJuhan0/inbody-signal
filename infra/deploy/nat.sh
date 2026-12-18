#!/bin/bash
# nginx 서버가 프라이빗 서브넷의 나가는 길(NAT)을 겸한다: nat.sh <프라이빗 서브넷 대역>
# docker 가 FORWARD 를 막아 두므로 DOCKER-USER 에 허용 규칙을 넣는다. 재부팅 뒤에도 docker 다음에 다시 건다.
set -euo pipefail
CIDR=$1
cat > /usr/local/sbin/signal-nat <<SCRIPT
#!/bin/bash
set -eu
sysctl -qw net.ipv4.ip_forward=1
iptables -t nat -C POSTROUTING -s $CIDR ! -d 172.31.0.0/16 -j MASQUERADE 2> /dev/null || iptables -t nat -A POSTROUTING -s $CIDR ! -d 172.31.0.0/16 -j MASQUERADE
iptables -C DOCKER-USER -s $CIDR -j ACCEPT 2> /dev/null || iptables -I DOCKER-USER -s $CIDR -j ACCEPT
iptables -C DOCKER-USER -d $CIDR -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT 2> /dev/null || iptables -I DOCKER-USER -d $CIDR -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT
SCRIPT
chmod 755 /usr/local/sbin/signal-nat
cat > /etc/systemd/system/signal-nat.service <<UNIT
[Unit]
Description=signal NAT for the private subnet
After=docker.service
Requires=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/signal-nat

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable -q signal-nat
systemctl restart signal-nat
