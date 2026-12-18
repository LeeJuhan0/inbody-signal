# /etc/cron.d/signal 로 설치된다. 시각은 한국 시간. 뉴스 수집과 적재는 EventBridge 와 람다가 한다.
CRON_TZ=Asia/Seoul
SHELL=/bin/bash
RUN="cd /opt/signal && docker compose exec -T api python -m"
LOG=/var/log/signal-cron.log

# 통계 집계: 한 시간마다
5 * * * *    root eval "$RUN scripts.aggregate_stats" >> $LOG 2>&1
# 참고 사례 품질 평가: 새벽 3시
0 3 * * *    root eval "$RUN scripts.evaluate_similarity" >> $LOG 2>&1
# 입찰공고 수집과 조달 대조: 새벽 4시
0 4 * * *    root eval "$RUN scripts.collect_bids" >> $LOG 2>&1
# DB 백업: 새벽 4시 30분
30 4 * * *   root cd /opt/signal && . ./.env && docker compose exec -T postgres pg_dump -U signal -Fc signal | aws s3 cp - "s3://$BACKUP_BUCKET/backup/$(date +\%F).dump" >> $LOG 2>&1
