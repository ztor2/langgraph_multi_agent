-- ===================================================================
-- 광고 카피 프리셋 테이블 생성 스크립트
--
-- 목적: 프로젝트별 카피 생성 가이드 프리셋 관리
-- 작성일: 2025-11-05
-- ===================================================================

-- ===================================================================
-- 1. adcopy_preset 테이블 생성
-- ===================================================================
CREATE TABLE adcopy_preset (
    -- Primary Key
    id SERIAL PRIMARY KEY,

    -- 프로젝트 및 프리셋 정보
    project VARCHAR(100) NOT NULL,           -- 프로젝트 키 (예: 신세계쇼핑)
    name VARCHAR(100) NOT NULL,              -- 프리셋 이름 (사용자 지정, 최대 100자)
    content TEXT NOT NULL,                   -- 프리셋 내용 (카피 생성 가이드 텍스트)

    -- 타임스탬프
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),  -- 프리셋 생성 시각
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),  -- 마지막 수정 시각
 
    -- 제약 조건: 프로젝트 + 프리셋 이름 조합은 유니크
    CONSTRAINT unique_project_name
        UNIQUE(project, name)
);


-- ===================================================================
-- 2. updated_at 자동 업데이트 트리거 생성
-- ===================================================================
-- 레코드 업데이트 시 자동으로 updated_at을 현재 시각으로 변경
CREATE TRIGGER trigger_update_adcopy_preset_updated_at
    BEFORE UPDATE ON adcopy_preset
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();


-- ===================================================================
-- 3. 인덱스 생성 (조회 성능 최적화)
-- ===================================================================

-- 프로젝트별 프리셋 목록 조회 최적화 (가장 많이 사용하는 쿼리)
CREATE INDEX idx_adcopy_preset_project
    ON adcopy_preset(project, created_at DESC);


-- ===================================================================
-- 4. 프로젝트당 최대 3개 프리셋 제약 조건 (트리거)
-- ===================================================================
-- 프로젝트당 최대 3개의 프리셋만 허용하는 함수
CREATE OR REPLACE FUNCTION check_preset_limit()
RETURNS TRIGGER AS $$
DECLARE
    preset_count INT;
BEGIN
    -- 현재 프로젝트의 프리셋 개수 확인
    SELECT COUNT(*) INTO preset_count
    FROM adcopy_preset
    WHERE project = NEW.project;

    -- 3개 초과 시 에러
    IF preset_count >= 3 THEN
        RAISE EXCEPTION '프로젝트당 최대 3개의 프리셋만 생성할 수 있습니다.';
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- 프리셋 생성 시 개수 제한 트리거
CREATE TRIGGER trigger_check_preset_limit
    BEFORE INSERT ON adcopy_preset
    FOR EACH ROW
    EXECUTE FUNCTION check_preset_limit();


-- ===================================================================
-- 5. 테이블 및 컬럼 설명 (문서화)
-- ===================================================================
COMMENT ON TABLE adcopy_preset IS
    '광고 카피 생성 프리셋 저장 테이블 (프로젝트당 최대 3개)';

COMMENT ON COLUMN adcopy_preset.id IS
    '프리셋 식별자';

COMMENT ON COLUMN adcopy_preset.project IS
    '프로젝트 구분';

COMMENT ON COLUMN adcopy_preset.name IS
    '프리셋 이름 (최대 100자)';

COMMENT ON COLUMN adcopy_preset.content IS
    '프리셋 내용';

COMMENT ON COLUMN adcopy_preset.created_at IS
    '프리셋 생성 시각';

COMMENT ON COLUMN adcopy_preset.updated_at IS
    '마지막 수정 시각';


-- ===================================================================
-- 6. 유용한 쿼리 예시
-- ===================================================================

-- 프로젝트별 프리셋 리스트 (최신순)
-- SELECT id, name, content, created_at, updated_at
-- FROM adcopy_preset
-- WHERE project = '신세계쇼핑'
-- ORDER BY created_at DESC;

-- 특정 프리셋 조회 (카피 생성 시 사용)
-- SELECT content
-- FROM adcopy_preset
-- WHERE id = 1;

-- 프로젝트별 프리셋 개수 확인
-- SELECT project, COUNT(*) as preset_count
-- FROM adcopy_preset
-- GROUP BY project;

-- 프리셋 생성
-- INSERT INTO adcopy_preset (project, name, content)
-- VALUES ('신세계쇼핑', '겨울 세일용', '겨울 시즌 특가 세일을 강조하고, 할인율을 명시하며, 긴박감을 조성하는 카피를 작성해줘.');

-- 프리셋 수정
-- UPDATE adcopy_preset
-- SET name = '겨울 대세일용', content = '...'
-- WHERE id = 1;

-- 프리셋 삭제
-- DELETE FROM adcopy_preset WHERE id = 1;
