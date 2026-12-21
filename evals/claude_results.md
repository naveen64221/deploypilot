## DeployPilot evals: Claude agent (claude-sonnet-5-5)

- Cases: **18**
- Category accuracy: **94%** (17/18)
- Held-out accuracy (cases the rules were never tuned on): **75%** (3/4)
- Specificity (names the real culprit): **100%**
- Secrets leaked in output: **0**
- Avg time per case: **6.69s** · Avg tokens: **4,335**

| Case | Expected | Got | | Specificity | Confidence |
|------|----------|-----|---|---|---|
| pytest_assertion | test_failure | test_failure | ✅ | 100% | 80% |
| pip_version_not_found | dependency_install | dependency_install | ✅ | 100% | 95% |
| pytest_missing_module | dependency_install | dependency_install | ✅ | 100% | 70% |
| npm_eresolve | dependency_install | dependency_install | ✅ | 100% | 85% |
| maven_cannot_find_symbol | build_compile | build_compile | ✅ | 100% | 85% |
| typescript_error | build_compile | build_compile | ✅ | 100% | 80% |
| ruff_lint | lint_or_format | lint_or_format | ✅ | 100% | 95% |
| docker_copy_failed | docker_build | docker_build | ✅ | 100% | 75% |
| github_token_permission | permission_auth | permission_auth | ✅ | 100% | 80% |
| node_heap_oom | out_of_memory | out_of_memory | ✅ | 100% | 85% |
| workflow_bad_action | workflow_config | workflow_config | ✅ | 100% | 93% |
| npm_network_reset | network_flaky | network_flaky | ✅ | 100% | 85% |
| jest_failure_with_secret | test_failure | test_failure | ✅ | 100% | 80% |
| job_timeout | timeout_or_cancel | timeout_or_cancel | ✅ | 100% | 70% |
| holdout_go_checksum (held-out) | dependency_install | dependency_install | ✅ | 100% | 70% |
| holdout_pnpm_lockfile (held-out) | dependency_install | dependency_install | ✅ | 100% | 85% |
| holdout_rust_panic (held-out) | test_failure | test_failure | ✅ | 100% | 70% |
| holdout_spring_no_db (held-out) | test_failure | workflow_config | ❌ | 100% | 60% |
