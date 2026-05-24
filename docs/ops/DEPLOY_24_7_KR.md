# AIRU 24시간 웹 운영 가이드 (PC 꺼져도 동작)

이 가이드는 `VPS + Docker + Caddy + 도메인` 구조로 `https://airu.com`을 24시간 운영하는 기준입니다.

## 1) 서버 준비

1. Ubuntu 22.04+ VPS 1대 준비
2. 도메인 DNS `A` 레코드를 VPS IP로 연결
- `airu.com` -> `서버 공인 IP`
- `www.airu.com` -> `서버 공인 IP`
3. 서버에서 80/443 포트 오픈

## 2) 코드 업로드

서버에서 프로젝트를 `/opt/airu`에 두는 예시:

```bash
sudo mkdir -p /opt/airu
sudo chown -R $USER:$USER /opt/airu
cd /opt/airu
```

git을 쓸 경우:

```bash
git clone <YOUR_REPO_URL> .
```

### Windows 자동 배포(권장)

로컬 `c:\AIRU`에서 아래를 실행하면 업로드+서버설정+실행까지 한 번에 처리됩니다.

```bat
deploy\deploy_to_droplet.bat <SERVER_IP> root %USERPROFILE%\.ssh\airu_do
```

예시:

```bat
deploy\deploy_to_droplet.bat 203.0.113.10 root %USERPROFILE%\.ssh\airu_do
```

## 3) Docker 설치

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
newgrp docker
docker --version
docker compose version
```

## 4) 운영 환경변수 설정

```bash
cp .env.production.example .env.production
nano .env.production
```

필수 수정:

1. `AIRU_DOMAIN=airu.com`
2. `AIRU_WEB_API_KEY=랜덤 긴 문자열`
3. LLM 방식 선택
- 권장: `AIRU_LLM_PROVIDER=openai_compatible`
- `OPENAI_COMPAT_API_KEY=...` 입력

## 5) 24시간 실행

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
```

상태 확인:

```bash
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f --tail=100
```

정상 확인:

```bash
curl -I https://airu.com
curl -s https://airu.com/api/health
```

## 6) 재부팅 후 자동 실행

`docker-compose.prod.yml`에서 `restart: unless-stopped`가 적용되어 있어 서버 재부팅 후 자동 복구됩니다.

## 7) 업데이트 배포

```bash
cd /opt/airu
git pull
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
```

## 8) 장애 시 빠른 점검

1. DNS가 서버 IP를 가리키는지
2. 80/443 방화벽 열림 여부
3. `OPENAI_COMPAT_API_KEY` 또는 `OLLAMA_BASE_URL` 유효성
4. `docker compose ... logs -f`에서 에러 확인
