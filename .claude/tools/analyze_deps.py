#!/usr/bin/env python3
"""
파일의 의존성을 자동으로 추적하는 스크립트

사용법:
    python .claude/tools/analyze_deps.py <파일경로>

기능:
    1. 지정된 파일이 import하는 파일들 찾기
    2. 지정된 파일을 import하는 파일들 찾기
    3. 실제 사용되는 함수/클래스와 사용 위치 추적
"""

import os
import re
import sys
from pathlib import Path
from typing import Dict, List


class DependencyAnalyzer:
    def __init__(self, project_root: str):
        self.project_root = Path(project_root).resolve()
        # Python 전용 프로젝트 (api/ 디렉토리가 메인)
        self.source_root = self.project_root

    def analyze(self, file_path: str) -> Dict[str, List[str]]:
        """파일의 모든 의존성 분석"""
        file_path = Path(file_path)

        # 상대 경로인 경우 프로젝트 루트 기준으로 절대 경로로 변환
        if not file_path.is_absolute():
            file_path = (self.project_root / file_path).resolve()

        if not file_path.exists():
            print(f"파일을 찾을 수 없습니다: {file_path}")
            sys.exit(1)

        result = {
            "main_file": str(file_path),
            "imports_from": [],  # 이 파일이 import하는 파일들 (with 사용 함수)
            "imported_by": [],  # 이 파일을 import하는 파일들
        }

        # 파일 내용 읽기 (여러 단계에서 사용)
        try:
            content = file_path.read_text(encoding="utf-8")
        except Exception as e:
            print(f"파일 읽기 실패: {e}")
            return result

        # 1. 이 파일이 import하는 로컬 파일들 (+ 사용하는 함수/클래스)
        result["imports_from"] = self._find_imports_from(file_path, content)

        # 2. 이 파일을 import하는 파일들
        result["imported_by"] = self._find_imported_by(file_path)

        return result

    def _find_imports_from(self, file_path: Path, content: str) -> List[Dict]:
        """이 파일이 import하는 로컬 파일들 + 사용하는 함수/클래스

        반환값의 used_items는 {함수명: [라인번호들]} 형태
        """
        imports = []

        # Python import 패턴만 처리
        if file_path.suffix == ".py":
            # from xxx import yyy 형태 (괄호 처리 포함)
            from_imports = []

            # 괄호 없는 import
            simple_imports = re.findall(r"^from\s+([\w\.]+)\s+import\s+([^\n\(]+)$", content, re.MULTILINE)
            from_imports.extend(simple_imports)

            # 괄호 있는 import (여러 줄)
            paren_imports = re.findall(r"from\s+([\w\.]+)\s+import\s+\(([^\)]+)\)", content, re.DOTALL)
            from_imports.extend(paren_imports)

            # import xxx as yyy 형태
            direct_imports = re.findall(r"^import\s+([\w\.]+)(?:\s+as\s+([\w]+))?", content, re.MULTILINE)

            # from 절 처리
            for module_path, imported_items in from_imports:
                # 로컬 import만 (api로 시작하는 것만)
                if module_path.startswith("api."):
                    # 모듈 경로 해석
                    resolved_path = self._resolve_python_import(module_path)

                    # import된 항목들 파싱
                    imported_names = self._parse_imported_items(imported_items)

                    # 파일에서 실제 사용되는 함수/클래스 찾기
                    used_items = self._find_used_symbols(content, imported_names)

                    # import되는 항목이 별도 모듈인지 먼저 확인
                    module_imports = {}
                    for item_name, item_alias in imported_names.items():
                        full_path = f"{module_path}.{item_name}"
                        resolved = self._resolve_python_import(full_path)
                        if resolved and resolved != resolved_path:
                            # 별도 모듈인 경우
                            module_usage = self._find_module_usage(content, item_alias)
                            module_imports[resolved] = {
                                "file": resolved,
                                "imported_items": {item_name: item_alias},
                                "used_items": module_usage,
                            }

                    # 별도 모듈이 있으면 추가
                    if module_imports:
                        imports.extend(module_imports.values())
                    else:
                        # 일반 import (클래스/함수 import)
                        if resolved_path:
                            import_info = {
                                "file": resolved_path,
                                "imported_items": imported_names,
                                "used_items": used_items,
                            }
                            imports.append(import_info)

            # direct import 처리
            for imp, alias in direct_imports:
                if imp.startswith("api."):
                    resolved = self._resolve_python_import(imp)
                    if resolved:
                        module_name = alias if alias else imp.split(".")[-1]
                        used_items = self._find_module_usage(content, module_name)
                        imports.append(
                            {
                                "file": resolved,
                                "imported_items": {imp: alias or imp},
                                "used_items": used_items,
                            }
                        )

        return imports

    def _find_imported_by(self, file_path: Path) -> List[Dict]:
        """이 파일을 import하는 파일들과 실제 사용 위치"""
        imported_by = []

        # Python 파일들에서만 검색
        if file_path.suffix == ".py":
            # api/ 디렉토리에서 검색
            search_root = self.source_root / "api"
            extensions = [".py"]

            # import 패턴 생성
            module_path = self._get_python_module_path(file_path)
            if not module_path:
                return imported_by

            patterns = [
                f"from {module_path} import",
                f"import {module_path}",
            ]

            # 제외할 디렉토리 패턴
            exclude_dirs = {"__pycache__", ".git", "_archived", ".pytest_cache", "node_modules"}

            # 파일들을 순회하며 검색
            for ext in extensions:
                for found_file in search_root.rglob(f"*{ext}"):
                    if found_file == file_path:
                        continue

                    # 제외 디렉토리 체크
                    if any(excluded in found_file.parts for excluded in exclude_dirs):
                        continue

                    try:
                        content = found_file.read_text(encoding="utf-8")
                        lines = content.split("\n")

                        # import 문에서 가져온 심볼들 찾기
                        imported_symbols = []
                        for line in lines:
                            for pattern in patterns:
                                if re.search(pattern, line):
                                    # import된 심볼들 추출
                                    imported_symbols = self._extract_imported_symbols(line)
                                    break
                            if imported_symbols:
                                break

                        if imported_symbols:
                            # 각 심볼이 실제로 사용되는 위치 찾기
                            symbol_usages = {}
                            for symbol in imported_symbols:
                                usages = self._find_symbol_usage_lines(lines, symbol)
                                if usages:
                                    symbol_usages[symbol] = usages

                            if symbol_usages:
                                imported_by.append({"file": str(found_file), "symbol_usages": symbol_usages})
                    except:
                        pass

        return imported_by

    def _extract_imported_symbols(self, import_line: str) -> List[str]:
        """import 문에서 심볼 추출 (Python만)"""
        symbols = []

        # Python: from xxx import yyy, zzz
        py_match = re.search(r"from\s+[\w\.]+\s+import\s+(.+)", import_line)
        if py_match:
            items = py_match.group(1)
            # 괄호 제거 및 파싱
            items = items.replace("(", "").replace(")", "").strip()
            for item in items.split(","):
                item = item.strip()
                if " as " in item:
                    _, alias = item.split(" as ")
                    symbols.append(alias.strip())
                else:
                    symbols.append(item)
            return symbols

        # import xxx (전체 모듈 import)
        match = re.search(r"import\s+([\w\.]+)(?:\s+as\s+([\w]+))?", import_line)
        if match:
            if match.group(2):  # as 별칭 있음
                symbols.append(match.group(2))
            else:
                symbols.append(match.group(1).split(".")[-1])

        return symbols

    def _find_symbol_usage_lines(self, lines: List[str], symbol: str) -> List[int]:
        """심볼이 사용되는 라인 번호들 찾기 (import 문 제외)"""
        usage_lines = []

        for line_no, line in enumerate(lines, 1):
            # import 문은 제외
            if line.strip().startswith(("import ", "from ")):
                continue

            # 심볼 사용 패턴 찾기
            if re.search(rf"\b{re.escape(symbol)}\b", line):
                usage_lines.append(line_no)

        return usage_lines

    def _parse_imported_items(self, imported_str: str) -> Dict[str, str]:
        """import된 항목들을 파싱 (원본명: 별칭)"""
        items = {}
        # 괄호 제거
        imported_str = imported_str.replace("(", "").replace(")", "").replace("\n", " ")

        for item in imported_str.split(","):
            item = item.strip()
            if not item:
                continue

            # "name as alias" 형태
            if " as " in item:
                name, alias = item.split(" as ")
                items[name.strip()] = alias.strip()
            else:
                items[item] = item

        return items

    def _find_used_symbols(self, content: str, imported_names: Dict[str, str]) -> Dict[str, List[int]]:
        """파일에서 실제 사용되는 심볼과 사용 위치 찾기"""
        used = {}
        lines = content.split("\n")

        for original_name, alias in imported_names.items():
            # 사용된 이름 (별칭이 있으면 별칭, 없으면 원본)
            search_name = alias

            # 사용되는 모든 라인 번호 수집
            usage_lines = []
            for line_no, line in enumerate(lines, 1):
                # import 문은 제외
                if line.strip().startswith(("import ", "from ")):
                    continue

                # 함수 호출이나 클래스 사용 패턴
                if re.search(rf"\b{re.escape(search_name)}\b", line):
                    usage_lines.append(line_no)

            if usage_lines:
                used[original_name] = usage_lines

        return used

    def _find_module_usage(self, content: str, module_name: str) -> Dict[str, List[int]]:
        """모듈명.함수() 형태의 사용 찾기 (예: module.function())"""
        used = {}
        lines = content.split("\n")

        # module_name.function_name() 패턴 찾기
        pattern = rf"{re.escape(module_name)}\.(\w+)"

        for line_no, line in enumerate(lines, 1):
            # import 문은 제외
            if line.strip().startswith(("import ", "from ")):
                continue

            matches = re.findall(pattern, line)
            for func_name in matches:
                if func_name not in used:
                    used[func_name] = []
                used[func_name].append(line_no)

        return used

    def _find_symbol_definitions(self, file_path: str, symbols: List[str]) -> Dict[str, int]:
        """파일에서 함수/클래스 정의 위치 찾기"""
        definitions = {}

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                lines = f.readlines()

            for i, line in enumerate(lines, 1):
                for symbol in symbols:
                    # 함수 정의: def function_name( 또는 async def function_name(
                    if re.match(rf"^\s*(async\s+)?def\s+{re.escape(symbol)}\s*\(", line):
                        definitions[symbol] = i
                    # 클래스 정의: class ClassName(
                    elif re.match(rf"^\s*class\s+{re.escape(symbol)}\s*[\(:]", line):
                        definitions[symbol] = i
                    # 변수/상수 정의: SYMBOL = 또는 symbol =
                    elif re.match(rf"^\s*{re.escape(symbol)}\s*=", line):
                        definitions[symbol] = i
        except:
            pass

        return definitions

    def _resolve_python_import(self, import_path: str) -> str:
        """Python import 경로를 실제 파일 경로로 변환"""
        parts = import_path.split(".")
        file_path = self.source_root.joinpath(*parts)

        # 파일로 존재하는지 확인
        if file_path.with_suffix(".py").exists():
            return str(file_path.with_suffix(".py"))

        # 디렉토리/__init__.py인지 확인
        if (file_path / "__init__.py").exists():
            return str(file_path / "__init__.py")

        return None

    def _get_python_module_path(self, file_path: Path) -> str:
        """파일 경로를 Python 모듈 경로로 변환"""
        try:
            rel_path = file_path.relative_to(self.source_root)
            parts = list(rel_path.parts[:-1]) + [rel_path.stem]
            return ".".join(parts)
        except:
            return None

    def _to_relative_path(self, file_path: str) -> str:
        """절대 경로를 프로젝트 루트 기준 상대 경로로 변환"""
        try:
            abs_path = Path(file_path)
            rel_path = abs_path.relative_to(self.project_root)
            return str(rel_path)
        except:
            # 상대 경로 변환 실패 시 원본 반환
            return file_path

    def format_result(self, result: Dict) -> str:
        """결과를 포맷팅하여 문자열로 반환"""
        output = []
        output.append("<DependencyInfo>")
        output.append(f"File: {self._to_relative_path(result['main_file'])}")
        output.append("")

        if result["imports_from"]:
            output.append(f"### Dependencies ({len(result['imports_from'])})")
            output.append("Files imported by this file:")
            for item in result["imports_from"]:
                if isinstance(item, dict):
                    # 사용하는 함수/클래스가 있는지 확인
                    has_details = item.get("used_items") and len(item["used_items"]) > 0

                    # 함수/클래스 정보가 있으면 줄바꿈, 없으면 붙여서 표시
                    if has_details:
                        output.append(f"- {self._to_relative_path(item['file'])}")

                        for symbol, usage_lines in item["used_items"].items():
                            # usage_lines가 None이 아닌 경우만 처리
                            if usage_lines:
                                # 최대 5개 위치만 표시
                                display_lines = usage_lines[:5]
                                lines_str = ", ".join(map(str, display_lines))
                                if len(usage_lines) > 5:
                                    lines_str += f", ... ({len(usage_lines)} total)"
                                output.append(f"  - {symbol} (line {lines_str})")
                            else:
                                output.append(f"  - {symbol}")
                    else:
                        # 사용되지 않거나 추적 실패 - 줄바꿈 없이 표시
                        output.append(f"- {self._to_relative_path(item['file'])}")
                        if item.get("imported_items"):
                            imported = ", ".join(item["imported_items"].keys())
                            output.append(f"  - import: {imported}")
                else:
                    # 기존 형식 (파일 경로만)
                    output.append(f"- {self._to_relative_path(item)}")

        if result["imported_by"]:
            output.append("")
            output.append(f"### Used By ({len(result['imported_by'])})")
            output.append("Files that import this file:")
            for item in result["imported_by"]:
                if isinstance(item, dict) and "symbol_usages" in item:
                    output.append(f"- {self._to_relative_path(item['file'])}")
                    for symbol, lines in item["symbol_usages"].items():
                        # 최대 5개 위치만 표시
                        display_lines = lines[:5]
                        lines_str = ", ".join(map(str, display_lines))
                        if len(lines) > 5:
                            lines_str += f", ... ({len(lines)} total)"
                        output.append(f"  - {symbol} (line {lines_str})")
                else:
                    # 하위 호환성 (이전 형식)
                    output.append(f"- {self._to_relative_path(item)}")

        output.append("")
        output.append("</DependencyInfo>")

        return "\n".join(output)


def main():
    if len(sys.argv) < 2:
        print("사용법: python .claude/tools/analyze_deps.py <파일경로>")
        print("예시: python .claude/tools/analyze_deps.py api/handler/web/adcopy_generation.py")
        sys.exit(1)

    file_path = sys.argv[1]

    # 프로젝트 루트 찾기 (.claude/tools의 2단계 상위)
    script_dir = Path(__file__).parent  # .claude/tools
    project_root = script_dir.parent.parent  # .claude -> 프로젝트 루트

    analyzer = DependencyAnalyzer(str(project_root))
    result = analyzer.analyze(file_path)

    # 결과 포맷팅
    formatted_output = analyzer.format_result(result)

    # 콘솔에 출력
    print(formatted_output)

    # 파일로 저장
    contexts_dir = project_root / ".claude" / "contexts"
    contexts_dir.mkdir(parents=True, exist_ok=True)

    # 파일명 생성
    target_file = Path(result["main_file"])
    try:
        rel_path = target_file.relative_to(project_root)
        path_without_ext = str(rel_path.with_suffix(""))
        output_filename = path_without_ext.replace("/", "_") + ".md"
    except ValueError:
        output_filename = f"{target_file.stem}.md"

    output_path = contexts_dir / output_filename

    # 파일 저장
    output_path.write_text(formatted_output, encoding="utf-8")

    print(f"\n✓ Saved to: {output_path.relative_to(project_root)}")


if __name__ == "__main__":
    main()
