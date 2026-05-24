# AIRU 외부 계정 로그인 설정

AIRU는 아래 외부 계정 로그인을 지원하도록 구현되어 있다.

- Google
- Microsoft
- GitHub

실제 사용 전에는 각 provider 콘솔에서 OAuth 앱을 만들고 client id / secret을 `.env.production` 또는 서버 환경변수에 넣어야 한다.

## 공통 준비

서버 환경변수:

```env
AIRU_PUBLIC_BASE_URL=https://airuchat.com
AIRU_GOOGLE_CLIENT_ID=
AIRU_GOOGLE_CLIENT_SECRET=
AIRU_MICROSOFT_CLIENT_ID=
AIRU_MICROSOFT_CLIENT_SECRET=
AIRU_MICROSOFT_TENANT=common
AIRU_GITHUB_CLIENT_ID=
AIRU_GITHUB_CLIENT_SECRET=
```

배포 후 callback 경로:

- Google: `https://airuchat.com/api/auth/oauth/google/callback`
- Microsoft: `https://airuchat.com/api/auth/oauth/microsoft/callback`
- GitHub: `https://airuchat.com/api/auth/oauth/github/callback`

## Google

- Google Cloud Console에서 OAuth client 생성
- Authorized redirect URI에 아래 추가
  - `https://airuchat.com/api/auth/oauth/google/callback`

## Microsoft

- Azure App Registration 생성
- Redirect URI에 아래 추가
  - `https://airuchat.com/api/auth/oauth/microsoft/callback`
- 일반 공개 계정까지 받으려면 `AIRU_MICROSOFT_TENANT=common`

## GitHub

- GitHub OAuth App 생성
- Authorization callback URL에 아래 추가
  - `https://airuchat.com/api/auth/oauth/github/callback`

## 반영 순서

1. 각 provider에서 client id / secret 발급
2. 서버 환경변수 반영
3. 웹 재배포
4. AIRU 로그인 모달에서 provider 버튼 노출 확인
