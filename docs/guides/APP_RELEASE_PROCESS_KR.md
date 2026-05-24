# AIRU 앱 출시 절차 (처음 출시용)

## 0) 사전 준비

1. 도메인/HTTPS 확보
2. AIRU 웹 서버 배포 완료 (`/api/health` 정상)
3. 개인정보처리방침 URL 준비
4. 문의 이메일 준비
5. 앱 아이콘/스크린샷 준비

## 1) 모바일 래퍼 구성

1. `mobile/configure_mobile.bat` 실행
2. `mobile/setup_mobile.bat` 실행
3. Android: `npx cap open android`
4. iOS(macOS): `npx cap open ios`

## 2) Android 출시(Play Console)

1. Google Play Console 개발자 등록
2. Android Studio에서 `AAB` 빌드
3. 앱 서명키(keystore) 보관
4. Play Console에 앱 생성
5. 앱 정보 입력
- 앱 이름/설명/카테고리
- 개인정보처리방침 URL
- 데이터 보안 양식(Data safety)
- 콘텐츠 등급
6. 내부 테스트 트랙 배포
7. 이슈 없으면 프로덕션 출시

## 3) iOS 출시(App Store Connect)

1. Apple Developer Program 등록
2. Xcode에서 Archive 생성
3. App Store Connect에 앱 생성
4. 앱 정보 입력
- 앱 설명/키워드/카테고리
- 개인정보처리방침 URL
- 스크린샷(아이폰/아이패드 규격)
- 연령 등급
5. TestFlight 내부/외부 테스트
6. 심사 제출 및 출시

## 4) 운영 체크리스트

1. 서버 URL 변경 여부 확인 (`mobile/capacitor.config.json`)
2. `appId` 변경 금지 (출시 후 변경 시 다른 앱 취급)
3. API 키/도메인 CORS 운영값 확인
4. 장애 모니터링(헬스체크, 로그, 응답지연)
5. 앱 업데이트 시:
- 웹 변경: 서버 배포만으로 즉시 반영 가능
- 네이티브 기능 변경: 스토어 재심사 필요
6. 웹 배포 모드:
- 가장 단순한 웹 배포: `deploy\deploy_web_quick.bat 206.189.95.236 root`
- 일반 웹 UI/API 수정: `deploy\deploy_to_droplet.bat 206.189.95.236 root` (`quick` 기본)
- Docker/배포 구조 대수정: `deploy\deploy_to_droplet.bat 206.189.95.236 root %USERPROFILE%\.ssh\airu_do full`

## 5) 예상 일정(처음 출시)

1. 준비/빌드: 1~3일
2. 내부 테스트: 2~5일
3. 스토어 심사:
- Play: 보통 수시간~수일
- App Store: 보통 1~7일
