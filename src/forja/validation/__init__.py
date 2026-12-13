"""Subpacote de validação estática, parsing e compilação/execução Kotlin."""

from forja.validation.kotlin_runner import (
    check_kotlin_toolchain,
    compile_and_run,
    compile_kotlin,
    format_validation_report,
)
from forja.validation.parser import (
    add_line_numbers,
    compare_output,
    extract_block,
    extract_code,
    extract_readme_tests,
    normalize_output,
    parse_test_cases,
    strip_markdown_fences,
)
from forja.validation.readme_lint import lint_readme
from forja.validation.skeleton import (
    MAIN_FUN_RE,
    analyze_class_methods,
    check_skeleton_compliance,
    has_domain_println,
    preserve_shell_main,
    split_domain_and_main,
)

__all__ = [
    "MAIN_FUN_RE",
    "add_line_numbers",
    "analyze_class_methods",
    "check_kotlin_toolchain",
    "check_skeleton_compliance",
    "compare_output",
    "compile_and_run",
    "compile_kotlin",
    "extract_block",
    "extract_code",
    "extract_readme_tests",
    "format_validation_report",
    "has_domain_println",
    "lint_readme",
    "normalize_output",
    "parse_test_cases",
    "preserve_shell_main",
    "split_domain_and_main",
    "strip_markdown_fences",
]
