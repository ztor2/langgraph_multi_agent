-- ===================================================================
-- 광고 카피 피드백 테이블 생성 스크립트
--
-- 목적: 사용자 피드백 기반 광고 카피 품질 관리
-- 작성일: 2025-11-04
-- ===================================================================

-- ===================================================================
-- 1. ENUM 타입 정의
-- ===================================================================
-- 피드백 타입: like(좋은 카피), dislike(나쁜 카피), neutral(중립)
CREATE TYPE feedback_type_enum AS ENUM ('like', 'dislike', 'neutral');


-- ===================================================================
-- 2. adcopy_feedback 테이블 생성
-- ===================================================================
CREATE TABLE adcopy_feedback (
    -- Primary Key
    id SERIAL PRIMARY KEY,

    -- 프로젝트 및 카피 정보
    project VARCHAR(100) NOT NULL,           -- 프로젝트 키 (예: ssg, SAMSUNG_FIRE)
    adcopy TEXT NOT NULL,                    -- 광고 카피 원본 텍스트 (프론트엔드 표시용)
    adcopy_hash VARCHAR(64) NOT NULL,        -- 카피 텍스트의 MD5 해시값 (빠른 검색 및 중복 방지용)

    -- 피드백 정보
    feedback_type feedback_type_enum NOT NULL,  -- 피드백 타입 (like/dislike/neutral)
    reason TEXT,                             -- dislike인 경우 상세 사유 (왜 나쁜지 설명)

    -- 생성 컨텍스트 메타데이터
    provider VARCHAR(50),                    -- 카피 생성에 사용한 AI 모델 (openai, anthropic, google)
    prompt TEXT,                             -- 카피 생성 시 사용한 사용자 입력 프롬프트 (원본 요청사항)

    -- 타임스탬프
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),  -- 피드백 최초 생성 시각
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),  -- 마지막 수정 시각

    -- 제약 조건: 프로젝트 + 카피 해시 + 피드백 타입 조합은 유니크
    -- (같은 카피에 대해 like와 dislike 피드백을 각각 1개씩만 저장)
    CONSTRAINT unique_project_adcopy_feedback
        UNIQUE(project, adcopy_hash, feedback_type)
);


-- ===================================================================
-- 3. updated_at 자동 업데이트 함수 생성 (트리거용)
-- ===================================================================
-- 레코드 업데이트 시 자동으로 updated_at을 현재 시각으로 변경하는 함수
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;


-- ===================================================================
-- 4. 인덱스 생성 (조회 성능 최적화)
-- ===================================================================

-- 프로젝트별 like/dislike 리스트 조회 최적화 (가장 많이 사용하는 쿼리)
-- 용도: 프론트엔드에서 "ssg 프로젝트의 좋은 카피 리스트 보기" 등
CREATE INDEX idx_adcopy_feedback_project_type
    ON adcopy_feedback(project, feedback_type, created_at DESC);

-- 해시 기반 빠른 검색 (중복 체크 및 특정 카피 찾기)
CREATE INDEX idx_adcopy_feedback_hash
    ON adcopy_feedback(adcopy_hash);

-- 프로젝트별 전체 조회 (통계용)
CREATE INDEX idx_adcopy_feedback_project
    ON adcopy_feedback(project);

-- AI 모델별 성능 분석용 인덱스 (선택)
CREATE INDEX idx_adcopy_feedback_provider
    ON adcopy_feedback(provider)
    WHERE provider IS NOT NULL;


-- ===================================================================
-- 5. updated_at 자동 업데이트 트리거 생성
-- ===================================================================
-- 레코드 업데이트 시 자동으로 updated_at을 현재 시각으로 변경
CREATE TRIGGER trigger_update_adcopy_feedback_updated_at
    BEFORE UPDATE ON adcopy_feedback
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();


-- ===================================================================
-- 6. 테이블 및 컬럼 설명 (문서화)
-- ===================================================================
COMMENT ON TABLE adcopy_feedback IS
    '광고 카피 피드백 저장 테이블';

COMMENT ON COLUMN adcopy_feedback.id IS
    '개별 피드백 식별자 (프론트엔드에서 삭제 시 사용)';

COMMENT ON COLUMN adcopy_feedback.project IS
    '프로젝트 구분';

COMMENT ON COLUMN adcopy_feedback.adcopy IS
    '생성된 광고 카피 텍스트';

COMMENT ON COLUMN adcopy_feedback.adcopy_hash IS
    'MD5 해시값 - 중복 체크 및 빠른 검색용';

COMMENT ON COLUMN adcopy_feedback.feedback_type IS
    '피드백 타입 - like, dislike, neutral';

COMMENT ON COLUMN adcopy_feedback.reason IS
    '피드백 상세 사유';

COMMENT ON COLUMN adcopy_feedback.provider IS
    '카피 생성에 사용한 AI 모델 프로바이더';

COMMENT ON COLUMN adcopy_feedback.prompt IS
    '카피 생성 시 사용한 사용자 입력 프롬프트';

COMMENT ON COLUMN adcopy_feedback.created_at IS
    '피드백 생성 시각';

COMMENT ON COLUMN adcopy_feedback.updated_at IS
    '마지막 수정 시각';


-- ===================================================================
-- 7. 샘플 데이터 (테스트용)
-- ===================================================================
-- INSERT INTO adcopy_feedback
-- (project, adcopy, adcopy_hash, feedback_type, provider, prompt)
-- VALUES
-- ('ssg', '겨울 세일 최대 70% 할인!', MD5('겨울 세일 최대 70% 할인!'), 'like', 'openai', '겨울 세일 이벤트 홍보'),
-- ('ssg', '지금 당장 구매하세요!', MD5('지금 당장 구매하세요!'), 'dislike', 'anthropic', '긴급 구매 유도'),
-- ('ssg', '따뜻한 겨울나기 준비하세요', MD5('따뜻한 겨울나기 준비하세요'), 'like', 'google', '겨울 의류 프로모션');


-- ===================================================================
-- 8. 유용한 쿼리 예시
-- ===================================================================

-- 프로젝트별 Like 카피 리스트 (최신순)
-- SELECT id, adcopy, provider, prompt, created_at
-- FROM adcopy_feedback
-- WHERE project = 'ssg' AND feedback_type = 'like'
-- ORDER BY created_at DESC;

-- 프로젝트별 Dislike 카피 리스트 (사유 포함)
-- SELECT id, adcopy, reason, provider, created_at
-- FROM adcopy_feedback
-- WHERE project = 'ssg' AND feedback_type = 'dislike'
-- ORDER BY created_at DESC;

-- 프로젝트별 피드백 통계
-- SELECT
--     project,
--     feedback_type,
--     COUNT(*) as total,
--     MAX(created_at) as last_feedback
-- FROM adcopy_feedback
-- GROUP BY project, feedback_type;

-- AI 모델별 좋은 카피 생성 비율
-- SELECT
--     provider,
--     feedback_type,
--     COUNT(*) as count
-- FROM adcopy_feedback
-- WHERE provider IS NOT NULL
-- GROUP BY provider, feedback_type
-- ORDER BY provider, feedback_type;
